#!/usr/bin/env python3
"""Verify the content digest recorded in a retention manifest."""

from __future__ import annotations

import json
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import (  # noqa: E402
    RetentionManifest,
    is_retention_active,
    verify_retention_manifest,
)


def main(manifest_path: str, as_of: str | None = None) -> int:
    try:
        data = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
        manifest = RetentionManifest(**data)
        valid = verify_retention_manifest(manifest)
        active = None if as_of is None else is_retention_active(manifest, as_of)
        valid = valid and (active is None or active)
    except (TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "error": str(exc)}))
        return 2

    print(
        json.dumps(
            {
                "active": active,
                "evidence_sha256": manifest.evidence_sha256,
                "valid": valid,
            },
            sort_keys=True,
        )
    )
    return 0 if valid else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest_path")
    parser.add_argument("--as-of", help="ISO-8601 instant used for expiry evaluation")
    args = parser.parse_args()
    raise SystemExit(main(args.manifest_path, args.as_of))
