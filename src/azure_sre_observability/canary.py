"""Compare stable and candidate deployment verdicts before promotion."""

from dataclasses import dataclass

from .health import DeploymentVerdict


@dataclass(frozen=True)
class CanaryDecision:
    """Promotion decision with explicit reasons for the release record."""

    promote: bool
    reasons: tuple[str, ...]


def compare_canary(
    stable: DeploymentVerdict, candidate: DeploymentVerdict
) -> CanaryDecision:
    """Require a healthy candidate with no SLO regression versus stable."""
    reasons: list[str] = []

    if not candidate.healthy:
        reasons.append("candidate is unhealthy")
    if candidate.success_rate < stable.success_rate:
        reasons.append(
            f"candidate success_rate={candidate.success_rate:.3f} "
            f"is below stable={stable.success_rate:.3f}"
        )
    if candidate.max_latency_ms > stable.max_latency_ms:
        reasons.append(
            f"candidate max_latency_ms={candidate.max_latency_ms:g} "
            f"exceeds stable={stable.max_latency_ms:g}"
        )

    return CanaryDecision(promote=not reasons, reasons=tuple(reasons))
