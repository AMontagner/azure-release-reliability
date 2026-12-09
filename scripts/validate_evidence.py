#!/usr/bin/env python3
"""Validate deployment evidence against the release-gate schema."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import (  # noqa: E402
    DEFAULT_SCHEMA_VERSION,
    SUPPORTED_SCHEMA_VERSIONS,
    validate_evidence,
)
from azure_sre_observability.safe_io import read_json  # noqa: E402


def main(path: str, expected_version: str = DEFAULT_SCHEMA_VERSION) -> int:
    try:
        payload = read_json(path)
        schema_version = validate_evidence(
            payload,
            expected_version=expected_version,
        )
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "error": str(exc)}))
        return 1

    print(
        json.dumps(
            {
                "valid": True,
                "schema_version": schema_version,
                "probe_count": len(payload["probes"]),
            }
        )
    )
    return 0


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", help="deployment evidence JSON file")
    parser.add_argument(
        "--expected-version",
        choices=SUPPORTED_SCHEMA_VERSIONS,
        default=DEFAULT_SCHEMA_VERSION,
        help="schema version accepted by this pipeline",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args(sys.argv[1:])
    raise SystemExit(main(args.path, args.expected_version))

