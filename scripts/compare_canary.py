#!/usr/bin/env python3
"""Compare stable and candidate deployment evidence."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import (  # noqa: E402
    ProbeResult,
    compare_canary,
    evaluate_deployment,
)
from azure_sre_observability.safe_io import read_json  # noqa: E402


def load_verdict(path: str):
    payload = read_json(path)
    probes = [ProbeResult(**item) for item in payload["probes"]]
    policy = payload.get("policy", {})
    return evaluate_deployment(
        probes,
        min_success_rate=policy.get("min_success_rate", 1.0),
        max_latency_ms=policy.get("max_latency_ms"),
    )


def main(
    stable_path: str,
    candidate_path: str,
    latency_regression_tolerance_ms: float = 0.0,
) -> int:
    try:
        decision = compare_canary(
            load_verdict(stable_path),
            load_verdict(candidate_path),
            latency_regression_tolerance_ms=latency_regression_tolerance_ms,
        )
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"promote": False, "error": str(exc)}))
        return 2

    print(
        json.dumps(
            {"promote": decision.promote, "reasons": list(decision.reasons)},
            indent=2,
        )
    )
    return 0 if decision.promote else 1


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stable_path")
    parser.add_argument("candidate_path")
    parser.add_argument(
        "--latency-regression-tolerance-ms",
        type=float,
        default=0.0,
        help="allow this much candidate latency regression before holding promotion",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args(sys.argv[1:])
    raise SystemExit(
        main(
            args.stable_path,
            args.candidate_path,
            args.latency_regression_tolerance_ms,
        )
    )
