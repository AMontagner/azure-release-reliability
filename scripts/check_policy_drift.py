#!/usr/bin/env python3
"""Check deployment thresholds against a named SLO policy profile."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import (  # noqa: E402
    available_profiles,
    check_policy_drift,
    validate_evidence,
)


def main(path: str, profile: str) -> int:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        validate_evidence(payload)
        result = check_policy_drift(payload, profile)
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"safe": False, "error": str(exc)}))
        return 2

    print(json.dumps(result.as_dict(), indent=2))
    return 0 if result.safe else 1


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", help="deployment evidence JSON file")
    parser.add_argument(
        "--profile",
        choices=available_profiles(),
        required=True,
        help="environment policy profile to enforce",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args(sys.argv[1:])
    raise SystemExit(main(args.path, args.profile))
