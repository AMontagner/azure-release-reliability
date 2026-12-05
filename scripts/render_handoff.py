#!/usr/bin/env python3
"""Render deployment evidence as an incident handoff JSON document."""

from __future__ import annotations

import json
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import (  # noqa: E402
    IncidentContext,
    ProbeResult,
    available_profiles,
    build_provenance,
    check_policy_drift,
    evaluate_deployment,
    get_policy_profile,
    render_incident_handoff,
)


def main(
    evidence_path: str,
    context_path: str,
    profile: str | None = None,
    producer: str = "render-handoff",
) -> int:
    try:
        evidence = json.loads(Path(evidence_path).read_text(encoding="utf-8"))
        context = IncidentContext(
            **json.loads(Path(context_path).read_text(encoding="utf-8"))
        )
        probes = [ProbeResult(**item) for item in evidence["probes"]]
        policy = evidence.get("policy", {})
        selected_profile = profile or policy.get("profile")
        profile_policy = (
            get_policy_profile(selected_profile) if selected_profile else None
        )
        if selected_profile:
            drift = check_policy_drift(evidence, selected_profile)
            if not drift.safe:
                raise ValueError("policy drift: " + "; ".join(drift.reasons))
        verdict = evaluate_deployment(
            probes,
            min_success_rate=policy.get(
                "min_success_rate",
                profile_policy.min_success_rate if profile_policy else 1.0,
            ),
            max_latency_ms=policy.get(
                "max_latency_ms",
                profile_policy.max_latency_ms if profile_policy else None,
            ),
        )
        provenance = build_provenance(evidence, producer)
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"healthy": False, "error": str(exc)}))
        return 2

    print(
        render_incident_handoff(
            context,
            verdict,
            provenance,
            selected_profile,
        ),
        end="",
    )
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_path", help="deployment evidence JSON file")
    parser.add_argument("context_path", help="incident context JSON file")
    parser.add_argument(
        "--profile",
        choices=available_profiles(),
        help="override the evidence policy profile",
    )
    parser.add_argument(
        "--producer",
        default="render-handoff",
        help="evidence producer identifier for provenance output",
    )
    args = parser.parse_args()
    raise SystemExit(main(args.evidence_path, args.context_path, args.profile, args.producer))
