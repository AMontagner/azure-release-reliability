#!/usr/bin/env python3
"""Render deployment evidence as an incident handoff JSON document."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import (  # noqa: E402
    IncidentContext,
    ProbeResult,
    build_provenance,
    evaluate_deployment,
    render_incident_handoff,
)


def main(evidence_path: str, context_path: str) -> int:
    try:
        evidence = json.loads(Path(evidence_path).read_text(encoding="utf-8"))
        context = IncidentContext(
            **json.loads(Path(context_path).read_text(encoding="utf-8"))
        )
        probes = [ProbeResult(**item) for item in evidence["probes"]]
        policy = evidence.get("policy", {})
        verdict = evaluate_deployment(
            probes,
            min_success_rate=policy.get("min_success_rate", 1.0),
            max_latency_ms=policy.get("max_latency_ms"),
        )
        provenance = build_provenance(evidence, "render-handoff")
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"healthy": False, "error": str(exc)}))
        return 2

    print(render_incident_handoff(context, verdict, provenance), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]) if len(sys.argv) == 3 else 2)
