#!/usr/bin/env python3
"""Evaluate deployment evidence and emit Azure DevOps logging commands."""

from __future__ import annotations

import json
import math
import os
import re
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import (  # noqa: E402
    CORRELATION_KEY_SCHEME,
    HANDOFF_SCHEMA_VERSION,
    ProbeResult,
    assess_burn_rate,
    available_profiles,
    build_provenance,
    check_policy_drift,
    evaluate_deployment,
    get_policy_profile,
    pipeline_commands,
    validate_evidence,
    assess_incident,
)


def incident_summary(
    verdict,
    provenance,
    policy_profile: str | None,
    slo_target_success_rate: float,
    correlation_key: str | None = None,
) -> dict[str, object]:
    """Return stable JSON for release records and incident automation."""
    slo_assessment = assess_burn_rate(
        verdict,
        target_success_rate=slo_target_success_rate,
    )
    return {
        "deployment_health": "healthy" if verdict.healthy else "unhealthy",
        "deployment_decision": "continue" if verdict.healthy else "rollback",
        "rollback_recommended": not verdict.healthy,
        "incident": assess_incident(verdict).as_dict(),
        "evidence_sha256": provenance.evidence_sha256,
        "evidence_producer": provenance.producer,
        "incident_correlation_key": correlation_key,
        "incident_correlation_key_scheme": CORRELATION_KEY_SCHEME if correlation_key else None,
        "incident_handoff_schema_version": HANDOFF_SCHEMA_VERSION,
        "evidence_provenance": provenance.as_dict(),
        "policy_profile": policy_profile,
        "success_rate": verdict.success_rate,
        "max_latency_ms": verdict.max_latency_ms,
        "probe_names": list(verdict.probe_names),
        "slo_target_success_rate": slo_target_success_rate,
        "slo_error_budget_remaining_fraction": slo_assessment.error_budget_remaining_fraction,
        "slo_burn_severity": slo_assessment.severity,
        "slo_burn_reason": slo_assessment.reason,
        "slo_gate_decision": "hold" if slo_assessment.severity == "critical" else "allow",
        "slo_burn_rate": (
            slo_assessment.burn_rate
            if math.isfinite(slo_assessment.burn_rate)
            else None
        ),
    }

def _reject_symlinked_parent(target: Path) -> None:
    """Reject symlinked parent directories before writing a gate artifact."""
    parent = target.parent
    while parent != parent.parent:
        if parent.is_symlink():
            raise ValueError("summary output parent must not be symlink")
        parent = parent.parent


def _write_summary(path: str | Path, content: str) -> None:
    """Write a summary only through a regular, non-symlinked output path."""
    target = Path(path)
    if target.is_symlink():
        raise ValueError("summary output must not be a symlink")
    _reject_symlinked_parent(target)
    if target.exists() and not target.is_file():
        raise ValueError("summary output must be a regular file")
    target.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(target, flags, 0o644)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        stream.write(content)


def main(
    path: str,
    profile: str | None = None,
    producer: str = "azure-devops-gate",
    output_format: str = "commands",
    summary_path: str | None = None,
    correlation_key: str | None = None,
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
        slo_target_success_rate = policy.get(
            "min_success_rate",
            profile_policy.min_success_rate if profile_policy else 1.0,
        )
        verdict = evaluate_deployment(
            probes,
            min_success_rate=slo_target_success_rate,
            max_latency_ms=policy.get(
                "max_latency_ms",
                profile_policy.max_latency_ms if profile_policy else None,
            ),
        )
        provenance = build_provenance(payload, producer)
        if correlation_key is not None and not re.fullmatch(r"[0-9a-f]{64}", correlation_key):
            raise ValueError("correlation_key must be a lowercase SHA-256 digest")
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"##vso[task.complete result=Failed;]invalid deployment evidence: {exc}")
        return 2

    if output_format == "json":
        summary = json.dumps(
            incident_summary(
                verdict,
                provenance,
                selected_profile,
                slo_target_success_rate,
                correlation_key,
            ),
            sort_keys=True,
        ) + "\n"
        if summary_path:
            try:
                _write_summary(summary_path, summary)
            except (OSError, ValueError) as exc:
                print(
                    f"##vso[task.complete result=Failed;]cannot write incident summary: {exc}"
                )
                return 2
        print(summary, end="")
    else:
        for command in pipeline_commands(
            verdict,
            provenance.evidence_sha256,
            provenance.producer,
            selected_profile,
            slo_target_success_rate,
            provenance.schema_version,
            provenance.algorithm,
            correlation_key,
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
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=("commands", "json"),
        default="commands",
        help="output Azure DevOps commands or a machine-readable incident summary",
    )
    parser.add_argument(
        "--correlation-key",
        help="optional lowercase SHA-256 incident context key for downstream correlation",
    )
    parser.add_argument(
        "--summary-file",
        dest="summary_path",
        help="write JSON incident summaries to this file when --format json is selected",
    )
    args = parser.parse_args()
    raise SystemExit(main(args.path, args.profile, args.producer, args.output_format, args.summary_path, args.correlation_key))

