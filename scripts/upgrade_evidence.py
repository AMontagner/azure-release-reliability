#!/usr/bin/env python3
"""Upgrade legacy deployment evidence to the current schema version."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import DEFAULT_SCHEMA_VERSION, normalize_evidence  # noqa: E402


def main(input_path: str, output_path: str) -> int:
    try:
        payload = json.loads(Path(input_path).read_text(encoding="utf-8"))
        normalized = normalize_evidence(payload)
        Path(output_path).write_text(
            json.dumps(normalized, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"normalized": False, "error": str(exc)}))
        return 1

    print(
        json.dumps(
            {
                "normalized": True,
                "schema_version": normalized["schema_version"],
                "output": output_path,
            }
        )
    )
    return 0


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_path", help="legacy or current evidence JSON file")
    parser.add_argument("output_path", help="normalized evidence JSON destination")
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args(sys.argv[1:])
    raise SystemExit(main(args.input_path, args.output_path))
