#!/usr/bin/env python3
"""Verify GitHub Actions references use immutable commit SHAs."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

_SHA_RE = re.compile(r"[0-9a-f]{40}")
_USES_RE = re.compile(
    r"^\s*(?:-\s+)?uses:\s*([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)@([^\s#]+)"
)


def verify_workflow_pins(path: str | Path) -> list[str]:
    """Return action names after rejecting mutable or malformed references."""
    workflow = Path(path).read_text(encoding="utf-8")
    actions: list[str] = []
    errors: list[str] = []
    for line_number, line in enumerate(workflow.splitlines(), start=1):
        if "uses:" not in line:
            continue
        match = _USES_RE.match(line)
        if match is None:
            errors.append(f"line {line_number} has a malformed uses reference")
            continue
        action, revision = match.groups()
        if _SHA_RE.fullmatch(revision) is None:
            errors.append(
                f"line {line_number} must pin {action} to a 40-character commit SHA"
            )
        actions.append(action)
    if not actions:
        errors.append("workflow must declare at least one action")
    if errors:
        raise ValueError("; ".join(errors))
    return actions


def main(path: str) -> int:
    try:
        actions = verify_workflow_pins(path)
    except (OSError, UnicodeError, ValueError) as exc:
        print(json.dumps({"error": str(exc), "valid": False}, sort_keys=True))
        return 2
    print(json.dumps({"actions": actions, "valid": True}, sort_keys=True))
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workflow_path")
    args = parser.parse_args()
    raise SystemExit(main(args.workflow_path))
