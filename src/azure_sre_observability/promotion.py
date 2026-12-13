"""Build a reviewable promotion report from stable and candidate evidence."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .canary import compare_canary
from .health import DeploymentVerdict


def _verdict_dict(verdict: DeploymentVerdict) -> dict[str, Any]:
    return {
        "healthy": verdict.healthy,
        "probe_names": list(verdict.probe_names),
        "success_rate": round(verdict.success_rate, 3),
        "max_latency_ms": verdict.max_latency_ms,
        "reasons": list(verdict.reasons),
    }


@dataclass(frozen=True)
class PromotionReport:
    """Release evidence that can be attached to a deployment record."""

    deployment_id: str
    environment: str
    candidate_revision: str
    commit_sha: str
    stable: DeploymentVerdict
    candidate: DeploymentVerdict
    promote: bool
    rollback_recommended: bool
    reasons: tuple[str, ...]
    latency_regression_tolerance_ms: float

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable report with a stable schema."""
        return {
            "deployment": {
                "id": self.deployment_id,
                "environment": self.environment,
                "candidate_revision": self.candidate_revision,
                "commit_sha": self.commit_sha,
            },
            "stable": _verdict_dict(self.stable),
            "candidate": _verdict_dict(self.candidate),
            "decision": {
                "promote": self.promote,
                "rollback_recommended": self.rollback_recommended,
                "latency_regression_tolerance_ms": self.latency_regression_tolerance_ms,
                "reasons": list(self.reasons),
            },
        }


def build_promotion_report(
    deployment_id: str,
    environment: str,
    candidate_revision: str,
    commit_sha: str,
    stable: DeploymentVerdict,
    candidate: DeploymentVerdict,
    *,
    latency_regression_tolerance_ms: float = 0.0,
) -> PromotionReport:
    """Compare revisions and retain the evidence behind the decision."""
    metadata = {
        "deployment_id": deployment_id,
        "environment": environment,
        "candidate_revision": candidate_revision,
        "commit_sha": commit_sha,
    }
    invalid_fields = [
        field
        for field, value in metadata.items()
        if (
            not isinstance(value, str)
            or not value.strip()
            or value != value.strip()
            or any(ord(char) < 32 or ord(char) == 127 for char in value)
        )
    ]
    if invalid_fields:
        raise ValueError(
            "deployment metadata fields must be non-empty, unpadded, and control-free: "
            + ", ".join(invalid_fields)
        )

    decision = compare_canary(
        stable,
        candidate,
        latency_regression_tolerance_ms=latency_regression_tolerance_ms,
    )
    return PromotionReport(
        deployment_id=deployment_id,
        environment=environment,
        candidate_revision=candidate_revision,
        commit_sha=commit_sha,
        stable=stable,
        candidate=candidate,
        promote=decision.promote,
        rollback_recommended=not decision.promote,
        reasons=decision.reasons,
        latency_regression_tolerance_ms=latency_regression_tolerance_ms,
    )
