"""Verify that a rollback target restores healthy deployment evidence."""

from __future__ import annotations

from dataclasses import dataclass

from .health import DeploymentVerdict


@dataclass(frozen=True)
class RollbackVerification:
    """The result of checking a rollback target after traffic is restored."""

    verified: bool
    stable_healthy: bool
    rollback_healthy: bool
    reasons: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        """Return a JSON-serializable verification result."""
        return {
            "verified": self.verified,
            "stable_healthy": self.stable_healthy,
            "rollback_healthy": self.rollback_healthy,
            "reasons": list(self.reasons),
        }


def verify_rollback(
    stable: DeploymentVerdict,
    rollback: DeploymentVerdict,
) -> RollbackVerification:
    """Require both the known-good baseline and rollback target to be healthy."""
    reasons: list[str] = []
    if not stable.healthy:
        reasons.append("stable revision evidence is unhealthy")
    if not rollback.healthy:
        reasons.append("rollback target evidence is unhealthy")

    return RollbackVerification(
        verified=not reasons,
        stable_healthy=stable.healthy,
        rollback_healthy=rollback.healthy,
        reasons=tuple(reasons),
    )
