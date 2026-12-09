#!/usr/bin/env python3
"""Redact deployment evidence and emit a retention manifest."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import build_retention_manifest  # noqa: E402
from azure_sre_observability.safe_io import read_json  # noqa: E402


def main(evidence_path: str, policy_path: str) -> int:
    try:
        evidence = read_json(evidence_path)
        policy = read_json(policy_path)
        manifest = build_retention_manifest(
            artifact_name=policy["artifact_name"],
            classification=policy["classification"],
            created_at=policy["created_at"],
            retention_days=policy["retention_days"],
            payload=evidence,
        )
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2

    print(json.dumps(manifest.as_dict(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]) if len(sys.argv) == 3 else 2)

