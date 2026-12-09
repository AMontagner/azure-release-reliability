#!/usr/bin/env python3
"""Create or verify deterministic provenance for deployment evidence."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import (  # noqa: E402
    EvidenceProvenance,
    build_provenance,
    verify_provenance,
)
from azure_sre_observability.safe_io import read_json  # noqa: E402


def main(path: str, producer: str, expected_sha256: str | None = None) -> int:
    try:
        payload = read_json(path)
        provenance = build_provenance(payload, producer)
        matches = True
        if expected_sha256 is not None:
            supplied = EvidenceProvenance(
                schema_version=provenance.schema_version,
                producer=provenance.producer,
                evidence_sha256=expected_sha256,
            )
            matches = verify_provenance(payload, supplied)
        result = provenance.as_dict()
        result["matches_expected"] = matches
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"provenance": False, "error": str(exc)}))
        return 2

    print(json.dumps(result, indent=2))
    return 0 if matches else 1


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", help="deployment evidence JSON file")
    parser.add_argument("--producer", required=True, help="evidence producer name")
    parser.add_argument(
        "--expected-sha256",
        help="optional digest to verify against the evidence",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args(sys.argv[1:])
    raise SystemExit(main(args.path, args.producer, args.expected_sha256))

