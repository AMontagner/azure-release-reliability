#!/usr/bin/env python3
"""Build a machine-readable GitHub Actions context for a release review."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Mapping

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability.review_identity import CONTEXT_FIELDS, build_review_key  # noqa: E402
from azure_sre_observability.safe_io import write_json  # noqa: E402

MAX_RETENTION_DAYS = 90



def _reject_symlinked_parent(target: Path) -> None:
    parent = target.parent
    while parent != parent.parent:
        if parent.is_symlink():
            raise ValueError("review context output parent must not be symlink")
        parent = parent.parent


def _validate_output_target(target: Path) -> None:
    """Preserve the CLI's stable diagnostics before delegating to safe_io."""
    if target.is_symlink():
        raise ValueError("review context output must not be symlink")
    _reject_symlinked_parent(target)
    if target.exists() and not target.is_file():
        raise ValueError("review context output must be a regular file")


def build_review_context(environ: Mapping[str, str] | None = None) -> dict[str, str]:
    env = os.environ if environ is None else environ
    context = {
        "artifact": "release-review-evidence",
        "checksum_manifest": "SHA256SUMS",
        "commit": env.get("GITHUB_SHA", ""),
        "event": env.get("GITHUB_EVENT_NAME", ""),
        "ref": env.get("GITHUB_REF", ""),
        "repository": env.get("GITHUB_REPOSITORY", ""),
        "retention_days": env.get("REVIEW_RETENTION_DAYS", ""),
        "run_attempt": env.get("GITHUB_RUN_ATTEMPT", ""),
        "run_id": env.get("GITHUB_RUN_ID", ""),
        "workflow": env.get("GITHUB_WORKFLOW", ""),
    }
    invalid_types = [
        field for field in CONTEXT_FIELDS if not isinstance(context[field], str)
    ]
    if invalid_types:
        raise ValueError(
            "GitHub context values must be strings: " + ", ".join(invalid_types)
        )
    padded = [
        field for field in CONTEXT_FIELDS if context[field] != context[field].strip()
    ]
    if padded:
        raise ValueError(
            "GitHub context values must not be padded: " + ", ".join(padded)
        )
    missing = [field for field in CONTEXT_FIELDS if not context[field].strip()]
    if missing:
        raise ValueError("missing GitHub context: " + ", ".join(missing))
    if not context["retention_days"].isdigit() or not 1 <= int(context["retention_days"]) <= MAX_RETENTION_DAYS:
        raise ValueError(f"retention_days must be between 1 and {MAX_RETENTION_DAYS}")
    if not context["run_attempt"].isdigit() or int(context["run_attempt"]) < 1:
        raise ValueError("run_attempt must be a positive integer")
    if not context["run_id"].isdigit() or int(context["run_id"]) < 1:
        raise ValueError("run_id must be a positive integer")
    context["review_key"] = build_review_key(context)
    return context


def main(output_path: str) -> int:
    try:
        context = build_review_context()
        target = Path(output_path)
        _validate_output_target(target)
        write_json(target, context)
    except (OSError, TypeError, ValueError) as exc:
        print(json.dumps({"error": str(exc), "valid": False}, sort_keys=True))
        return 2

    print(json.dumps(context, sort_keys=True))
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_path")
    args = parser.parse_args()
    raise SystemExit(main(args.output_path))





