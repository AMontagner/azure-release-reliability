#!/usr/bin/env python3
"""Evaluate a deployment evidence JSON file and return a release-gate exit code."""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Allow running this script directly from a clean checkout without installation.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import (  # noqa: E402
    ProbeResult,
    evaluate_deployment,
    validate_evidence,
)


def main(path: str) -> int:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        validate_evidence(payload)
        probes = [ProbeResult(**item) for item in payload["probes"]]
        policy = payload.get("policy", {})
        verdict = evaluate_deployment(
            probes,
            min_success_rate=policy.get("min_success_rate", 1.0),
            max_latency_ms=policy.get("max_latency_ms"),
        )
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"healthy": False, "error": str(exc)}))
        return 2

    print(
        json.dumps(
            {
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
