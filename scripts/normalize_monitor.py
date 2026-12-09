#!/usr/bin/env python3
"""Normalize Azure Monitor-style results and evaluate their health."""

from __future__ import annotations

from dataclasses import asdict
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import (  # noqa: E402
    evaluate_deployment,
    probes_from_monitor,
)
from azure_sre_observability.safe_io import read_json  # noqa: E402


def main(path: str) -> int:
    try:
        payload = read_json(path)
        probes = probes_from_monitor(
            payload["results"],
            threshold_ms=payload.get("threshold_ms", 500),
        )
        verdict = evaluate_deployment(
            probes,
            min_success_rate=payload.get("min_success_rate", 1.0),
            max_latency_ms=payload.get("max_latency_ms"),
        )
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"healthy": False, "error": str(exc)}))
        return 2

    print(
        json.dumps(
            {
                "probes": [asdict(probe) for probe in probes],
                "healthy": verdict.healthy,
                "success_rate": round(verdict.success_rate, 3),
                "max_latency_ms": verdict.max_latency_ms,
                "reasons": list(verdict.reasons),
            },
            indent=2,
        )
    )
    return 0 if verdict.healthy else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]) if len(sys.argv) == 2 else 2)

