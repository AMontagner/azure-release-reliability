#!/usr/bin/env python3
"""Render quantitative SLO changes between stable and candidate evidence."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import (  # noqa: E402
    ProbeResult,
    diff_verdicts,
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


def main(baseline_path: str, candidate_path: str) -> int:
    try:
        diff = diff_verdicts(
            load_verdict(baseline_path),
            load_verdict(candidate_path),
        )
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"regressed": True, "error": str(exc)}))
        return 2

    print(json.dumps(diff.as_dict(), indent=2, sort_keys=True))
    return 1 if diff.regressed else 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]) if len(sys.argv) == 3 else 2)

