#!/usr/bin/env python3
"""Verify the content digest recorded in a retention manifest."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import RetentionManifest, verify_retention_manifest  # noqa: E402


def main(manifest_path: str) -> int:
    try:
        data = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
        manifest = RetentionManifest(**data)
        valid = verify_retention_manifest(manifest)
    except (TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "error": str(exc)}))
        return 2

    print(
        json.dumps(
            {"valid": valid, "evidence_sha256": manifest.evidence_sha256},
            sort_keys=True,
        )
    )
    return 0 if valid else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]) if len(sys.argv) == 2 else 2)
