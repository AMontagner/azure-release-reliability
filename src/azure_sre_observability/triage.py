"""Classify deployment incidents into deterministic responder actions."""

from __future__ import annotations

from dataclasses import dataclass

from .health import DeploymentVerdict
from .rollback import RollbackVerification


@dataclass(frozen=True)
class IncidentAssessment:
    """The severity and next action derived from deployment evidence."""

    severity: str
    action: str
    recovered: bool
    candidate_healthy: bool
    rollback_verified: bool | None
    reasons: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        """Return a JSON-serializable incident assessment."""
        return {
            "severity": self.severity,
            "action": self.action,
            "recovered": self.recovered,
            "candidate_healthy": self.candidate_healthy,
            "rollback_verified": self.rollback_verified,
            "reasons": list(self.reasons),
        }


def assess_incident(
    candidate: DeploymentVerdict,
    rollback: RollbackVerification | None = None,
) -> IncidentAssessment:
    """Turn candidate and rollback verdicts into a responder-ready decision.

    A healthy candidate has no incident. An unhealthy candidate is a warning
    only after the rollback target is verified; otherwise traffic stays stopped
    and the incident remains critical.
    """
    if candidate.healthy:
        return IncidentAssessment(
            severity="none",
            action="continue serving traffic",
            recovered=True,
            candidate_healthy=True,
            rollback_verified=rollback.verified if rollback else None,
            reasons=(),
        )

    reasons = list(candidate.reasons) or ["candidate deployment is unhealthy"]
    if rollback is None:
        return IncidentAssessment(
            severity="critical",
            action="keep traffic stopped and execute rollback",
            recovered=False,
            candidate_healthy=False,
            rollback_verified=None,
            reasons=tuple(reasons),
        )

    if rollback.verified:
        reasons.append("rollback target verified healthy")
        return IncidentAssessment(
            severity="warning",
            action="monitor rollback and complete incident review",
            recovered=True,
            candidate_healthy=False,
            rollback_verified=True,
            reasons=tuple(reasons),
        )

    reasons.extend(rollback.reasons or ("rollback verification failed",))
    return IncidentAssessment(
        severity="critical",
        action="keep traffic stopped and investigate rollback target",
        recovered=False,
        candidate_healthy=False,
        rollback_verified=False,
        reasons=tuple(reasons),
    )
