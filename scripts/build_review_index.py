#!/usr/bin/env python3
"""Generate a machine-readable release-review artifact index."""

from __future__ import annotations

import argparse
import json
import os
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability.review_identity import CONTEXT_FIELDS, build_review_key  # noqa: E402
from azure_sre_observability.safe_io import write_json  # noqa: E402

MAX_REVIEW_FILENAME_BYTES = 255
MAX_REVIEW_FILES = 128


def _reject_symlinked_parent(target: Path) -> None:
    parent = target.parent
    while parent != parent.parent:
        if parent.is_symlink():
            raise ValueError("review index output parent must not be symlink")
        parent = parent.parent


def _validate_output_target(target: Path) -> None:
    """Preserve the CLI's stable diagnostics before delegating to safe_io."""
    if target.is_symlink():
        raise ValueError("review index output must not be symlink")
    _reject_symlinked_parent(target)
    if target.exists() and not target.is_file():
        raise ValueError("review index output must be a regular file")


def build_review_index(
    review_dir: str | Path,
    *,
    commit: str | None = None,
    run_id: str | None = None,
    workflow: str | None = None,
    event: str | None = None,
    ref: str | None = None,
    repository: str | None = None,
    retention_days: str | None = None,
    run_attempt: str | None = None,
) -> dict[str, object]:
    root = Path(review_dir)
    if root.is_symlink():
        raise ValueError("review index directory must not be symlink")
    if not root.is_dir():
        raise ValueError("review index directory must be a directory")
    files = []
    for path in root.iterdir():
        if path.name in {"index.json", "SHA256SUMS"}:
            continue
        if path.is_symlink():
            raise ValueError(f"review index cannot include symlink: {path.name}")
        if path.is_dir():
            raise ValueError(f"review index cannot include directory: {path.name}")
        if not path.is_file():
            raise ValueError(f"review index cannot include non-regular entry: {path.name}")
        if any(ord(char) < 32 or ord(char) == 127 for char in path.name):
            raise ValueError(
                "review index file names must not contain control characters"
            )
        if "\\" in path.name:
            raise ValueError(
                "review index file names must not contain path separators"
            )
        if any(unicodedata.category(char) == "Cf" for char in path.name):
            raise ValueError(
                "review index file names must not contain Unicode format characters"
            )
        if len(path.name.encode("utf-8")) > MAX_REVIEW_FILENAME_BYTES:
            raise ValueError(
                "review index file names must not exceed "
                f"{MAX_REVIEW_FILENAME_BYTES} UTF-8 bytes"
            )
        if (
            not path.name
            or path.name != path.name.strip()
            or any(char.isspace() for char in path.name)
        ):
            raise ValueError(
                "review index file names must be non-empty and whitespace-free"
            )
        files.append(path.name)
    files.sort()
    if len(files) > MAX_REVIEW_FILES:
        raise ValueError(
            f"review index contains more than {MAX_REVIEW_FILES} files"
        )
    folded_names = {}
    for name in files:
        folded = name.casefold()
        if folded in folded_names:
            raise ValueError(
                "review index file names must not collide ignoring case: "
                f"{folded_names[folded]}, {name}"
            )
        folded_names[folded] = name
    payload = {
        "artifact": "release-review-evidence",
        "checksum_manifest": "SHA256SUMS",
        "commit": commit if commit is not None else os.environ.get("GITHUB_SHA"),
        "event": event if event is not None else os.environ.get("GITHUB_EVENT_NAME"),
        "files": files,
        "ref": ref if ref is not None else os.environ.get("GITHUB_REF"),
        "repository": repository if repository is not None else os.environ.get("GITHUB_REPOSITORY"),
        "retention_days": retention_days if retention_days is not None else os.environ.get("REVIEW_RETENTION_DAYS"),
        "run_attempt": run_attempt if run_attempt is not None else os.environ.get("GITHUB_RUN_ATTEMPT"),
        "run_id": run_id if run_id is not None else os.environ.get("GITHUB_RUN_ID"),
        "workflow": workflow if workflow is not None else os.environ.get("GITHUB_WORKFLOW"),
    }
    payload["review_key"] = build_review_key(payload)
    return payload


def main(
    review_dir: str,
    output_path: str | None = None,
    commit: str | None = None,
    run_id: str | None = None,
    workflow: str | None = None,
    event: str | None = None,
    ref: str | None = None,
    repository: str | None = None,
    retention_days: str | None = None,
    run_attempt: str | None = None,
) -> int:
    try:
        payload = build_review_index(
            review_dir,
            commit=commit,
            run_id=run_id,
            workflow=workflow,
            event=event,
            ref=ref,
            repository=repository,
            retention_days=retention_days,
            run_attempt=run_attempt,
        )
        target = Path(output_path) if output_path else Path(review_dir) / "index.json"
        _validate_output_target(target)
        write_json(target, payload)
    except (OSError, TypeError, ValueError) as exc:
        print(json.dumps({"error": str(exc), "valid": False}, sort_keys=True))
        return 2

    print(json.dumps(payload, sort_keys=True))
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review_dir")
    parser.add_argument("--output", dest="output_path")
    parser.add_argument("--commit")
    parser.add_argument("--run-id")
    parser.add_argument("--workflow")
    parser.add_argument("--event")
    parser.add_argument("--ref")
    parser.add_argument("--repository")
    parser.add_argument("--retention-days")
    parser.add_argument("--run-attempt")
    args = parser.parse_args()
    raise SystemExit(
        main(
            args.review_dir,
            args.output_path,
            args.commit,
            args.run_id,
            args.workflow,
            args.event,
            args.ref,
            args.repository,
            args.retention_days,
            args.run_attempt,
        )
    )




