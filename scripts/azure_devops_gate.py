#!/usr/bin/env python3
"""Evaluate deployment evidence and emit Azure DevOps logging commands."""

from __future__ import annotations

import json
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import (  # noqa: E402
    ProbeResult,
    available_profiles,
    build_provenance,
    check_policy_drift,
    evaluate_deployment,
    get_policy_profile,
    pipeline_commands,
    validate_evidence,
)


def main(
    path: str,
    profile: str | None = None,
    producer: str = "azure-devops-gate",
) -> int:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        validate_evidence(payload)
        probes = [ProbeResult(**item) for item in payload["probes"]]
        policy = payload.get("policy", {})
        selected_profile = profile or policy.get("profile")
        profile_policy = (
            get_policy_profile(selected_profile) if selected_profile else None
        )
        if selected_profile:
            drift = check_policy_drift(payload, selected_profile)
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
        provenance = build_provenance(payload, producer)
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"##vso[task.complete result=Failed;]invalid deployment evidence: {exc}")
        return 2

    for command in pipeline_commands(
        verdict,
        provenance.evidence_sha256,
        provenance.producer,
        selected_profile,
    ):
        print(command)
    return 0 if verdict.healthy else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", help="deployment evidence JSON file")
    parser.add_argument(
        "--profile",
        choices=available_profiles(),
        help="override the evidence policy profile",
    )
    parser.add_argument(
        "--producer",
        default="azure-devops-gate",
        help="evidence producer identifier for provenance output",
    )
    args = parser.parse_args()
    raise SystemExit(main(args.path, args.profile, args.producer))
