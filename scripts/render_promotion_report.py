#!/usr/bin/env python3
"""Render a JSON promotion report from stable and candidate evidence."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import (  # noqa: E402
    ProbeResult,
    build_promotion_report,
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
    metadata_path: str,
    latency_regression_tolerance_ms: float | None = None,
) -> int:
    try:
        metadata = read_json(metadata_path)
        tolerance = (
            metadata.get("latency_regression_tolerance_ms", 0.0)
            if latency_regression_tolerance_ms is None
            else latency_regression_tolerance_ms
        )
        report = build_promotion_report(
            deployment_id=metadata["deployment_id"],
            environment=metadata["environment"],
            candidate_revision=metadata["candidate_revision"],
            commit_sha=metadata["commit_sha"],
            stable=load_verdict(stable_path),
            candidate=load_verdict(candidate_path),
            latency_regression_tolerance_ms=tolerance,
        )
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"promote": False, "error": str(exc)}))
        return 2

    print(json.dumps(report.as_dict(), indent=2))
    return 0 if report.promote else 1


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stable_path")
    parser.add_argument("candidate_path")
    parser.add_argument("metadata_path")
    parser.add_argument(
        "--latency-regression-tolerance-ms",
        type=float,
        default=None,
        help="override metadata tolerance for this run",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args(sys.argv[1:])
    raise SystemExit(
        main(
            args.stable_path,
            args.candidate_path,
            args.metadata_path,
            args.latency_regression_tolerance_ms,
        )
    )
