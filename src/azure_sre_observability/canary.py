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
    """Require a healthy candidate with comparable probe coverage and no SLO regression."""
    reasons: list[str] = []

    if stable.probe_names and candidate.probe_names:
        stable_names = set(stable.probe_names)
        candidate_names = set(candidate.probe_names)
        if stable_names != candidate_names:
            details: list[str] = []
            missing = sorted(stable_names - candidate_names)
            unexpected = sorted(candidate_names - stable_names)
            if missing:
                details.append("missing=" + ",".join(missing))
            if unexpected:
                details.append("unexpected=" + ",".join(unexpected))
            reasons.append("probe coverage changed: " + "; ".join(details))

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
