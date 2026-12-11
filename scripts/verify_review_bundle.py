#!/usr/bin/env python3
"""Verify a release-review index and its SHA-256 manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import unicodedata
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability.review_identity import CONTEXT_FIELDS, build_review_key  # noqa: E402

MAX_REVIEW_FILE_BYTES = 1_048_576
MAX_REVIEW_FILENAME_BYTES = 255
MAX_REVIEW_INDEX_BYTES = 1_048_576
MAX_REVIEW_MANIFEST_BYTES = 1_048_576
MAX_REVIEW_FILES = 128

REQUIRED_REVIEW_FILES = frozenset(
    {"promotion-report.json", "slo-diff.json", "review-context.json"}
)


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


def _read_bounded_bytes(path: str | Path, label: str, max_bytes: int) -> bytes:
    target = Path(path)
    if target.is_symlink():
        raise ValueError(f"{label} must not be a symlink")
    _reject_symlinked_parent(target, label)
    if not stat.S_ISREG(os.lstat(target).st_mode):
        raise ValueError(f"{label} must be a regular file")
    flags = os.O_RDONLY
    # Open special files in non-blocking mode so a FIFO cannot stall the gate
    # during a time-of-check/time-of-use race.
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
        return raw
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def _validate_file_name(name: str, label: str) -> None:
    """Reject ambiguous or unsafe bundle filenames before path handling."""
    if not name or name != name.strip() or any(char.isspace() for char in name):
        raise ValueError(
            f"{label} must be non-empty and whitespace-free"
        )
    if any(ord(char) < 32 or ord(char) == 127 for char in name):
        raise ValueError(f"{label} must not contain control characters")
    if "\\" in name:
        raise ValueError(f"{label} must not contain path separators")
    if any(unicodedata.category(char) == "Cf" for char in name):
        raise ValueError(f"{label} must not contain Unicode format characters")
    if len(name.encode("utf-8")) > MAX_REVIEW_FILENAME_BYTES:
        raise ValueError(
            f"{label} must not exceed {MAX_REVIEW_FILENAME_BYTES} UTF-8 bytes"
        )


def _manifest_entries(path: Path) -> dict[str, str]:
    entries: dict[str, str] = {}
    manifest = _read_bounded_bytes(path, "checksum manifest", MAX_REVIEW_MANIFEST_BYTES)
    for line in manifest.decode("utf-8").splitlines():
        digest, separator, name = line.partition("  ")
        if not separator or not digest:
            raise ValueError("checksum manifest lines must use SHA-256 format")
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("checksum manifest digests must be lowercase SHA-256")
        _validate_file_name(name, "checksum manifest file names")
        raw_path = Path(name)
        if raw_path.is_absolute():
            raise ValueError(
                "checksum manifest entries must not contain paths"
            )
        if raw_path.name != name:
            try:
                normalized = raw_path.relative_to(path.parent)
            except ValueError as exc:
                raise ValueError(
                    "checksum manifest entries must not contain paths"
                ) from exc
            if len(normalized.parts) != 1:
                raise ValueError(
                    "checksum manifest entries must be direct bundle files"
                )
            name = normalized.name
        if name in entries:
            raise ValueError("checksum manifest contains duplicate entries")
        if len(entries) >= MAX_REVIEW_FILES:
            raise ValueError(
                f"checksum manifest contains more than {MAX_REVIEW_FILES} files"
            )
        entries[name] = digest
    if list(entries) != sorted(entries):
        raise ValueError("checksum manifest entries must be sorted")
    return entries


def verify_bundle(
    review_dir: str | Path,
    expected_repository: str | None = None,
    expected_commit: str | None = None,
    expected_ref: str | None = None,
    expected_event: str | None = None,
    expected_workflow: str | None = None,
    expected_run_id: str | None = None,
    expected_run_attempt: str | None = None,
) -> dict[str, object]:
    root = Path(review_dir)
    errors: list[str] = []
    try:
        if root.is_symlink():
            raise ValueError("review bundle directory must not be a symlink")
        if not root.is_dir():
            raise ValueError("review bundle directory must be a directory")
        index_path = root / "index.json"
        manifest_path = root / "SHA256SUMS"
        if index_path.is_symlink():
            raise ValueError("review index must not be a symlink")
        if not index_path.is_file():
            raise ValueError("review index must be a regular file")
        if index_path.stat().st_size > MAX_REVIEW_INDEX_BYTES:
            raise ValueError(
                f"review index exceeds {MAX_REVIEW_INDEX_BYTES} bytes"
            )
        if manifest_path.is_symlink():
            raise ValueError("checksum manifest must not be a symlink")
        if not manifest_path.is_file():
            raise ValueError("checksum manifest must be a regular file")
        if manifest_path.stat().st_size > MAX_REVIEW_MANIFEST_BYTES:
            raise ValueError(
                f"checksum manifest exceeds {MAX_REVIEW_MANIFEST_BYTES} bytes"
            )
        index = json.loads(
            _read_bounded_bytes(index_path, "review index", MAX_REVIEW_INDEX_BYTES),
            object_pairs_hook=_reject_duplicate_keys,
        )
        if not isinstance(index, dict):
            raise ValueError("review index must be an object")
        allowed_fields = set(CONTEXT_FIELDS) | {"files", "review_key"}
        unexpected_fields = sorted(set(index) - allowed_fields)
        if unexpected_fields:
            raise ValueError(
                "review index contains unexpected fields: "
                + ", ".join(unexpected_fields)
            )
        if index.get("artifact") != "release-review-evidence":
            raise ValueError("review index artifact name is invalid")
        if index.get("checksum_manifest") != "SHA256SUMS":
            raise ValueError("review index checksum manifest is invalid")
        for field in (
            "commit",
            "event",
            "ref",
            "repository",
            "retention_days",
            "run_attempt",
            "run_id",
            "workflow",
        ):
            value = index.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"review index {field} metadata is required")
        if not index["run_attempt"].isdigit() or int(index["run_attempt"]) < 1:
            raise ValueError("review index run_attempt must be a positive integer")
        if not index["run_id"].isdigit() or int(index["run_id"]) < 1:
            raise ValueError("review index run_id must be a positive integer")
        if (
            not index["retention_days"].isdigit()
            or not 1 <= int(index["retention_days"]) <= 90
        ):
            raise ValueError("review index retention_days must be between 1 and 90")
        if not re.fullmatch(
            r"(?![-_.])[A-Za-z0-9][A-Za-z0-9_.-]{0,38}(?<![-_.])"
            r"/(?![-_.])[A-Za-z0-9][A-Za-z0-9_.-]{0,99}(?<![-_.])",
            index["repository"],
        ):
            raise ValueError(
                "review index repository must use owner/name format"
            )
        declared_key = index.get("review_key")
        if not isinstance(declared_key, str) or not declared_key.strip():
            raise ValueError("review index review_key metadata is required")
        provenance = {field: index.get(field) for field in CONTEXT_FIELDS}
        try:
            expected_key = build_review_key(provenance)
        except ValueError as exc:
            raise ValueError(f"review index provenance is invalid: {exc}") from exc
        if declared_key != expected_key:
            raise ValueError("review index review_key does not match metadata")
        if (
            expected_repository is not None
            and index["repository"] != expected_repository
        ):
            raise ValueError(
                "review index repository does not match expected repository"
            )
        if expected_commit is not None and index["commit"] != expected_commit:
            raise ValueError(
                "review index commit does not match expected commit"
            )
        if expected_ref is not None and index["ref"] != expected_ref:
            raise ValueError(
                "review index ref does not match expected ref"
            )
        if expected_event is not None and index["event"] != expected_event:
            raise ValueError(
                "review index event does not match expected event"
            )
        expected_metadata = (
            ("workflow", expected_workflow, "workflow"),
            ("run_id", expected_run_id, "run ID"),
            ("run_attempt", expected_run_attempt, "run attempt"),
        )
        for field, expected, label in expected_metadata:
            if expected is not None and index[field] != expected:
                raise ValueError(
                    f"review index {field} does not match expected {label}"
                )
        listed = index["files"]
        if not isinstance(listed, list) or not all(isinstance(item, str) for item in listed):
            raise ValueError("index files must be a list of names")
        for item in listed:
            _validate_file_name(item, "index files")
        if any(Path(item).name != item for item in listed):
            raise ValueError("index files must not contain paths")
        if len(set(listed)) != len(listed):
            raise ValueError("index files must not contain duplicates")
        folded = [item.casefold() for item in listed]
        if len(set(folded)) != len(folded):
            raise ValueError("index files must not collide ignoring case")
        if len(listed) > MAX_REVIEW_FILES:
            raise ValueError(
                f"review index contains more than {MAX_REVIEW_FILES} files"
            )
        if listed != sorted(listed):
            raise ValueError("review index files must be sorted")
        missing = sorted(REQUIRED_REVIEW_FILES - set(listed))
        if missing:
            raise ValueError("review index missing required files: " + ", ".join(missing))
        entries = _manifest_entries(manifest_path)
    except (KeyError, TypeError, ValueError, OSError, UnicodeError, json.JSONDecodeError) as exc:
        return {"files": [], "valid": False, "errors": [str(exc)]}

    expected = set(listed) | {"index.json"}
    if set(entries) != expected:
        errors.append("checksum manifest does not match index files")
    actual = {path.name for path in root.iterdir() if path.name != "SHA256SUMS"}
    unexpected = sorted(actual - expected)
    if unexpected:
        errors.append("review bundle contains unindexed files: " + ", ".join(unexpected))

    for name in sorted(expected):
        path = root / name
        try:
            raw = _read_bounded_bytes(
                path,
                f"review file {name}",
                MAX_REVIEW_FILE_BYTES,
            )
        except FileNotFoundError:
            errors.append(f"missing review file: {name}")
            continue
        except ValueError as exc:
            message = str(exc)
            if "symlink" in message:
                errors.append(f"symlink review file: {name}")
            elif "exceeds" in message:
                errors.append(f"review file exceeds {MAX_REVIEW_FILE_BYTES} bytes: {name}")
            elif "regular file" in message:
                errors.append(f"missing review file: {name}")
            else:
                errors.append(f"unable to read review file: {name}")
            continue
        except OSError:
            errors.append(f"unable to read review file: {name}")
            continue
        digest = hashlib.sha256(raw).hexdigest()
        if entries.get(name) != digest:
            errors.append(f"checksum mismatch: {name}")

    return {"files": sorted(expected), "valid": not errors, "errors": errors}


def main(
    review_dir: str,
    expected_repository: str | None = None,
    expected_commit: str | None = None,
    expected_ref: str | None = None,
    expected_event: str | None = None,
    expected_workflow: str | None = None,
    expected_run_id: str | None = None,
    expected_run_attempt: str | None = None,
) -> int:
    result = verify_bundle(
        review_dir,
        expected_repository,
        expected_commit,
        expected_ref,
        expected_event,
        expected_workflow,
        expected_run_id,
        expected_run_attempt,
    )
    print(json.dumps(result, sort_keys=True))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review_dir")
    parser.add_argument(
        "--expected-repository",
        help="require the index repository to match this owner/name",
    )
    parser.add_argument(
        "--expected-commit",
        help="require the index commit to match this SHA",
    )
    parser.add_argument(
        "--expected-ref",
        help="require the index ref to match this Git ref",
    )
    parser.add_argument(
        "--expected-event",
        help="require the index event to match this trigger",
    )
    parser.add_argument(
        "--expected-workflow",
        help="require the index workflow to match this workflow name",
    )
    parser.add_argument(
        "--expected-run-id",
        help="require the index run ID to match this workflow run",
    )
    parser.add_argument(
        "--expected-run-attempt",
        help="require the index run attempt to match this workflow attempt",
    )
    args = parser.parse_args()
    raise SystemExit(
        main(
            args.review_dir,
            args.expected_repository,
            args.expected_commit,
            args.expected_ref,
            args.expected_event,
            args.expected_workflow,
            args.expected_run_id,
            args.expected_run_attempt,
        )
    )


