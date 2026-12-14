"""Render Azure DevOps logging commands for a deployment gate."""

from __future__ import annotations

import math
import re

from .handoff import CORRELATION_KEY_SCHEME, HANDOFF_SCHEMA_VERSION
from .health import DeploymentVerdict
from .slo import assess_burn_rate
from .triage import assess_incident


def _safe_message(value: str) -> str:
    """Keep evidence text on one logging-command line."""
    return re.sub(r"[\r\n\]]+", " ", value).strip()[:500]


def pipeline_commands(
    verdict: DeploymentVerdict,
    evidence_sha256: str | None = None,
    evidence_producer: str | None = None,
    policy_profile: str | None = None,
    slo_target_success_rate: float | None = None,
    evidence_schema_version: str | None = None,
    evidence_hash_algorithm: str | None = None,
    correlation_key: str | None = None,
) -> tuple[str, ...]:
    """Convert a health verdict into Azure DevOps variables and task status.

    SLO-aware runs also expose remaining budget and burn rate for downstream gates.
    """
    if evidence_sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}", evidence_sha256):
        raise ValueError("evidence_sha256 must be a lowercase SHA-256 digest")
    if evidence_producer is not None and not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", evidence_producer
    ):
        raise ValueError("evidence_producer must contain only safe identifier characters")
    if policy_profile is not None and not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", policy_profile
    ):
        raise ValueError("policy_profile must contain only safe identifier characters")
    if evidence_schema_version is not None and not re.fullmatch(
        r"[0-9]+(?:\.[0-9]+){1,2}", evidence_schema_version
    ):
        raise ValueError("evidence_schema_version must be a dotted numeric version")
    if correlation_key is not None and not re.fullmatch(r"[0-9a-f]{64}", correlation_key):
        raise ValueError("correlation_key must be a lowercase SHA-256 digest")
    if evidence_hash_algorithm is not None and not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._-]{0,31}", evidence_hash_algorithm
    ):
        raise ValueError("evidence_hash_algorithm must contain only safe identifier characters")
    assessment = assess_incident(verdict)
    slo_assessment = (
        assess_burn_rate(verdict, target_success_rate=slo_target_success_rate)
        if slo_target_success_rate is not None
        else None
    )
    if verdict.healthy:
        decision = "continue"
        rollback = "false"
        result = "Succeeded"
        message = "deployment health gate passed"
    else:
        decision = "rollback"
        rollback = "true"
        result = "Failed"
        detail = "; ".join(verdict.reasons) or "deployment health policy failed"
        message = f"rollback recommended: {_safe_message(detail)}"

    commands = [
        f"##vso[task.setvariable variable=deploymentHealth;isOutput=true]{decision}",
        f"##vso[task.setvariable variable=rollbackRecommended;isOutput=true]{rollback}",
    ]
    if evidence_sha256 is not None:
        commands.append(
            "##vso[task.setvariable variable=evidenceSha256;isOutput=true]"
            + evidence_sha256
        )
    if evidence_producer is not None:
        commands.append(
            "##vso[task.setvariable variable=evidenceProducer;isOutput=true]"
            + evidence_producer
        )
    if evidence_schema_version is not None:
        commands.append(
            "##vso[task.setvariable variable=evidenceSchemaVersion;isOutput=true]"
            + evidence_schema_version
        )
    if evidence_hash_algorithm is not None:
        commands.append(
            "##vso[task.setvariable variable=evidenceHashAlgorithm;isOutput=true]"
            + evidence_hash_algorithm
        )
    if correlation_key is not None:
        commands.append(
            "##vso[task.setvariable variable=incidentCorrelationKey;isOutput=true]"
            + correlation_key
        )
        commands.append(
            "##vso[task.setvariable variable=incidentCorrelationKeyScheme;isOutput=true]"
            + CORRELATION_KEY_SCHEME
        )
        commands.append(
            "##vso[task.setvariable variable=incidentHandoffSchemaVersion;isOutput=true]"
            + HANDOFF_SCHEMA_VERSION
        )
    if policy_profile is not None:
        commands.append(
            "##vso[task.setvariable variable=deploymentPolicyProfile;isOutput=true]"
            + policy_profile
        )
    commands.extend(
        (
            "##vso[task.setvariable variable=incidentSeverity;isOutput=true]"
            + assessment.severity,
            "##vso[task.setvariable variable=incidentRecovered;isOutput=true]"
            + str(assessment.recovered).lower(),
            "##vso[task.setvariable variable=incidentAction;isOutput=true]"
            + _safe_message(assessment.action),
            "##vso[task.setvariable variable=incidentReason;isOutput=true]"
            + _safe_message("; ".join(assessment.reasons) if assessment.reasons else "none"),
        )
    )
    commands.extend(
        (
            "##vso[task.setvariable variable=deploymentSuccessRate;isOutput=true]"
            f"{verdict.success_rate:.3f}",
            "##vso[task.setvariable variable=deploymentMaxLatencyMs;isOutput=true]"
            f"{verdict.max_latency_ms:g}",
        )
    )
    if slo_assessment is not None:
        burn_rate = (
            f"{slo_assessment.burn_rate:.6f}"
            if math.isfinite(slo_assessment.burn_rate)
            else "infinite"
        )
        slo_gate_decision = "hold" if slo_assessment.severity == "critical" else "allow"
        commands.extend(
            (
                "##vso[task.setvariable variable=sloErrorBudgetRemainingFraction;isOutput=true]"
                f"{slo_assessment.error_budget_remaining_fraction:.6f}",
                "##vso[task.setvariable variable=sloBurnRate;isOutput=true]"
                + burn_rate,
                "##vso[task.setvariable variable=sloBurnSeverity;isOutput=true]"
                + slo_assessment.severity,
                "##vso[task.setvariable variable=sloBurnReason;isOutput=true]"
                + _safe_message(slo_assessment.reason),
                "##vso[task.setvariable variable=sloGateDecision;isOutput=true]"
                + slo_gate_decision,
            )
        )
    commands.append(f"##vso[task.complete result={result};]{message}")
    return tuple(commands)
