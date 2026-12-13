"""Compare stable and candidate deployment verdicts before promotion."""

from collections import Counter
from dataclasses import dataclass
import math

from .health import DeploymentVerdict


@dataclass(frozen=True)
class CanaryDecision:
    """Promotion decision with explicit reasons for the release record."""

    promote: bool
    reasons: tuple[str, ...]


def compare_canary(
    stable: DeploymentVerdict,
    candidate: DeploymentVerdict,
    *,
    latency_regression_tolerance_ms: float = 0.0,
) -> CanaryDecision:
    """Require healthy, comparable candidate evidence without excess latency regression."""
    if (
        isinstance(latency_regression_tolerance_ms, bool)
        or not isinstance(latency_regression_tolerance_ms, (int, float))
        or not math.isfinite(latency_regression_tolerance_ms)
    ):
        raise ValueError("latency regression tolerance must be a finite number")
    if latency_regression_tolerance_ms < 0:
        raise ValueError("latency regression tolerance must be non-negative")

    reasons: list[str] = []

    if stable.probe_names or candidate.probe_names:
        stable_names = Counter(stable.probe_names)
        candidate_names = Counter(candidate.probe_names)
        if stable_names != candidate_names:
            details: list[str] = []
            missing = sorted((stable_names - candidate_names).elements())
            unexpected = sorted((candidate_names - stable_names).elements())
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
    allowed_latency = stable.max_latency_ms + latency_regression_tolerance_ms
    if candidate.max_latency_ms > allowed_latency:
        reason = (
            f"candidate max_latency_ms={candidate.max_latency_ms:g} "
            f"exceeds stable={stable.max_latency_ms:g}"
        )
        if latency_regression_tolerance_ms:
            reason += f" with tolerance={latency_regression_tolerance_ms:g}"
        reasons.append(reason)

    return CanaryDecision(promote=not reasons, reasons=tuple(reasons))
