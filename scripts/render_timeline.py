#!/usr/bin/env python3
"""Render deployment evidence and event records as an incident timeline."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import (  # noqa: E402
    IncidentContext,
    ProbeResult,
    events_from_records,
    evaluate_deployment,
    render_incident_timeline,
)


def main(evidence_path: str, context_path: str, events_path: str) -> int:
    try:
        evidence = json.loads(Path(evidence_path).read_text(encoding="utf-8"))
        context = IncidentContext(
            **json.loads(Path(context_path).read_text(encoding="utf-8"))
        )
        records = json.loads(Path(events_path).read_text(encoding="utf-8"))
        probes = [ProbeResult(**item) for item in evidence["probes"]]
        policy = evidence.get("policy", {})
        verdict = evaluate_deployment(
            probes,
            min_success_rate=policy.get("min_success_rate", 1.0),
            max_latency_ms=policy.get("max_latency_ms"),
        )
        events = events_from_records(records)
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"healthy": False, "error": str(exc)}))
        return 2

    print(render_incident_timeline(context, verdict, events), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]) if len(sys.argv) == 4 else 2)
