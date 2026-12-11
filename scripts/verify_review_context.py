#!/usr/bin/env python3
"""Verify that the release-review context matches its evidence index."""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability.review_identity import (  # noqa: E402
    CONTEXT_FIELDS,
    MAX_CONTEXT_FIELD_BYTES,
    build_review_key,
)

MAX_RETENTION_DAYS = 90
MAX_REVIEW_INDEX_BYTES = 1_048_576
MAX_REVIEW_CONTEXT_BYTES = 1_048_576
MAX_REVIEW_FILENAME_BYTES = 255
MAX_REVIEW_FILES = 128


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"review JSON contains duplicate key: {key}")
        result[key] = value
    return result


def _reject_symlinked_parent(target: Path, label: str) -> None:
    parent = target.parent
    while parent != parent.parent:
        if parent.is_symlink():
            raise ValueError(f"{label} parent must not be symlink")
        parent = parent.parent


def _read_bounded_json(path: str | Path, label: str, max_bytes: int) -> object:
    target = Path(path)
    if target.is_symlink():
        raise ValueError(f"{label} must not be a symlink")
    _reject_symlinked_parent(target, label)
    if not stat.S_ISREG(os.lstat(target).st_mode):
        raise ValueError(f"{label} must be a regular file")
    flags = os.O_RDONLY
    # Keep special-file races non-blocking while the descriptor is validated.
    if hasattr(os, "O_NONBLOCK"):
        flags |= os.O_NONBLOCK
    if hasattr(os, "O_CLOEXEC"):
        flags |= os.O_CLOEXEC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(target, flags)
    try:
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError(f"{label} must be a regular file")
        if metadata.st_size > max_bytes:
            raise ValueError(f"{label} exceeds {max_bytes} bytes")
        with os.fdopen(descriptor, "rb") as stream:
            descriptor = -1
            raw = stream.read(max_bytes + 1)
        if len(raw) > max_bytes:
            raise ValueError(f"{label} exceeds {max_bytes} bytes")
        return json.loads(raw, object_pairs_hook=_reject_duplicate_keys)
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def verify_context(
    index_path: str | Path,
    context_path: str | Path,
    expected_workflow: str | None = None,
    expected_run_id: str | None = None,
    expected_run_attempt: str | None = None,
    expected_repository: str | None = None,
    expected_commit: str | None = None,
    expected_ref: str | None = None,
    expected_event: str | None = None,
    expected_retention_days: str | None = None,
) -> dict[str, object]:
    errors: list[str] = []
    try:
        index = _read_bounded_json(index_path, "review index", MAX_REVIEW_INDEX_BYTES)
        context = _read_bounded_json(context_path, "review context", MAX_REVIEW_CONTEXT_BYTES)
        if not isinstance(index, dict):
            raise ValueError("review index must be an object")
        allowed_index_fields = set(CONTEXT_FIELDS) | {"files", "review_key"}
        unexpected_index_fields = sorted(set(index) - allowed_index_fields)
        if unexpected_index_fields:
            raise ValueError(
                "review index contains unexpected fields: "
                + ", ".join(unexpected_index_fields)
            )
        if not isinstance(context, dict):
            raise ValueError("review context must be an object")
        expected = {}
        for field in CONTEXT_FIELDS:
            value = index.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"review index {field} metadata is required")
            if value != value.strip():
                raise ValueError(
                    f"review index {field} metadata must not be padded"
                )
            if field == "retention_days" and (not value.isdigit() or not 1 <= int(value) <= MAX_RETENTION_DAYS):
                raise ValueError(f"review index retention_days must be between 1 and {MAX_RETENTION_DAYS}")
            if field == "run_attempt" and (not value.isdigit() or int(value) < 1):
                raise ValueError("review index run_attempt must be a positive integer")
            if field == "run_id" and (not value.isdigit() or int(value) < 1):
                raise ValueError("review index run_id must be a positive integer")
            expected[field] = value
        declared_key = index.get("review_key")
        if not isinstance(declared_key, str) or not declared_key.strip():
            raise ValueError("review index review_key metadata is required")
        if declared_key != build_review_key(expected):
            raise ValueError("review index review_key does not match metadata")
        expected["review_key"] = declared_key
        listed_files = index.get("files")
        if not isinstance(listed_files, list) or not all(
            isinstance(item, str) for item in listed_files
        ):
            errors.append("review index files must be a list of names")
        else:
            if "review-context.json" not in listed_files:
                errors.append("review index files must include review-context.json")
            if len(listed_files) > MAX_REVIEW_FILES:
                errors.append(
                    f"review index contains more than {MAX_REVIEW_FILES} files"
                )
            if listed_files != sorted(listed_files):
                errors.append("review index files must be sorted")
            if len(set(listed_files)) != len(listed_files):
                errors.append("review index files must not contain duplicates")
            if any(
                not item
                or item != item.strip()
                or any(char.isspace() for char in item)
                for item in listed_files
            ):
                errors.append(
                    "review index files must be non-empty and whitespace-free"
                )
            if any(
                any(ord(char) < 32 or ord(char) == 127 for char in item)
                for item in listed_files
            ):
                errors.append(
                    "review index files must not contain control characters"
                )
            if any(Path(item).name != item for item in listed_files):
                errors.append("review index files must not contain paths")
            if any("\\" in item for item in listed_files):
                errors.append("review index files must not contain path separators")
            if any(
                any(unicodedata.category(char) == "Cf" for char in item)
                for item in listed_files
            ):
                errors.append(
                    "review index files must not contain Unicode format characters"
                )
            if any(
                len(item.encode("utf-8")) > MAX_REVIEW_FILENAME_BYTES
                for item in listed_files
            ):
                errors.append(
                    "review index files must not exceed "
                    f"{MAX_REVIEW_FILENAME_BYTES} UTF-8 bytes"
                )
            folded_names: dict[str, str] = {}
            for item in listed_files:
                folded = item.casefold()
                previous = folded_names.get(folded)
                if previous is not None and previous != item:
                    errors.append(
                        "review index files must not collide ignoring case: "
                        f"{previous}, {item}"
                    )
                folded_names.setdefault(folded, item)
        missing_context_fields = sorted(set(expected) - set(context))
        unexpected_context_fields = sorted(set(context) - set(expected))
        if missing_context_fields:
            errors.append(
                "review context missing fields: " + ", ".join(missing_context_fields)
            )
        if unexpected_context_fields:
            errors.append(
                "review context contains unexpected fields: "
                + ", ".join(unexpected_context_fields)
            )
        for field in sorted(set(expected) & set(context)):
            value = context[field]
            if not isinstance(value, str) or not value.strip():
                errors.append(f"review context {field} metadata is required")
            elif value != value.strip():
                errors.append(
                    f"review context {field} metadata must not be padded"
                )
            elif any(ord(char) < 32 or ord(char) == 127 for char in value):
                errors.append(
                    f"review context {field} metadata must not contain control characters"
                )
            elif len(value.encode("utf-8")) > MAX_CONTEXT_FIELD_BYTES:
                errors.append(
                    f"review context {field} metadata must not exceed "
                    f"{MAX_CONTEXT_FIELD_BYTES} UTF-8 bytes"
                )
        if context != expected:
            errors.append("review context does not match review index")
        expected_metadata = (
            ("workflow", expected_workflow, "workflow"),
            ("run_id", expected_run_id, "run ID"),
            ("run_attempt", expected_run_attempt, "run attempt"),
            ("repository", expected_repository, "repository"),
            ("commit", expected_commit, "commit"),
            ("ref", expected_ref, "ref"),
            ("event", expected_event, "event"),
            ("retention_days", expected_retention_days, "retention days"),
        )
        for field, value, label in expected_metadata:
            if value is not None and expected[field] != value:
                errors.append(
                    f"review context {field} does not match expected {label}"
                )
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
        return {"fields": [], "valid": False, "errors": [str(exc)]}

    return {
        "fields": list(CONTEXT_FIELDS),
        "valid": not errors,
        "errors": errors,
    }


def main(
    index_path: str,
    context_path: str,
    expected_workflow: str | None = None,
    expected_run_id: str | None = None,
    expected_run_attempt: str | None = None,
    expected_repository: str | None = None,
    expected_commit: str | None = None,
    expected_ref: str | None = None,
    expected_event: str | None = None,
    expected_retention_days: str | None = None,
) -> int:
    result = verify_context(
        index_path,
        context_path,
        expected_workflow,
        expected_run_id,
        expected_run_attempt,
        expected_repository,
        expected_commit,
        expected_ref,
        expected_event,
        expected_retention_days,
    )
    print(json.dumps(result, sort_keys=True))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index_path")
    parser.add_argument("context_path")
    parser.add_argument(
        "--expected-workflow",
        help="require the context workflow to match this workflow name",
    )
    parser.add_argument(
        "--expected-run-id",
        help="require the context run ID to match this workflow run",
    )
    parser.add_argument(
        "--expected-run-attempt",
        help="require the context run attempt to match this workflow attempt",
    )
    parser.add_argument(
        "--expected-repository",
        help="require the context repository to match this owner/name",
    )
    parser.add_argument(
        "--expected-commit",
        help="require the context commit to match this SHA",
    )
    parser.add_argument(
        "--expected-ref",
        help="require the context ref to match this Git ref",
    )
    parser.add_argument(
        "--expected-event",
        help="require the context event to match this trigger",
    )
    parser.add_argument(
        "--expected-retention-days",
        help="require the context retention window to match this policy",
    )
    args = parser.parse_args()
    raise SystemExit(
        main(
            args.index_path,
            args.context_path,
            args.expected_workflow,
            args.expected_run_id,
            args.expected_run_attempt,
            args.expected_repository,
            args.expected_commit,
            args.expected_ref,
            args.expected_event,
            args.expected_retention_days,
        )
    )




