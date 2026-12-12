"""Quantify SLO movement between two deployment verdicts."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from .health import DeploymentVerdict


@dataclass(frozen=True)
class SloDiff:
    """Comparable SLO deltas and explicit regression reasons."""

    baseline_success_rate: float
    candidate_success_rate: float
    success_rate_delta: float
    baseline_max_latency_ms: float
    candidate_max_latency_ms: float
    max_latency_delta_ms: float
    regressed: bool
    reasons: tuple[str, ...]
    baseline_probe_names: tuple[str, ...] = ()
    candidate_probe_names: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["reasons"] = list(self.reasons)
        payload["baseline_probe_names"] = list(self.baseline_probe_names)
        payload["candidate_probe_names"] = list(self.candidate_probe_names)
        return payload


def diff_verdicts(
    baseline: DeploymentVerdict, candidate: DeploymentVerdict
) -> SloDiff:
    """Calculate SLO deltas and identify candidate regressions."""
    success_delta = candidate.success_rate - baseline.success_rate
    latency_delta = candidate.max_latency_ms - baseline.max_latency_ms
    reasons: list[str] = []

    if baseline.probe_names or candidate.probe_names:
        baseline_names = set(baseline.probe_names)
        candidate_names = set(candidate.probe_names)
        if baseline_names != candidate_names:
            details: list[str] = []
            missing = sorted(baseline_names - candidate_names)
            unexpected = sorted(candidate_names - baseline_names)
            if missing:
                details.append("missing=" + ",".join(missing))
            if unexpected:
                details.append("unexpected=" + ",".join(unexpected))
            reasons.append("probe coverage changed: " + "; ".join(details))

    if not candidate.healthy:
        reasons.append("candidate is unhealthy")
    if success_delta < 0:
        reasons.append(
            f"success_rate_delta={success_delta:.3f} indicates a regression"
        )
    if latency_delta > 0:
        reasons.append(
            f"max_latency_delta_ms={latency_delta:g} indicates a regression"
        )

    return SloDiff(
        baseline_success_rate=baseline.success_rate,
        candidate_success_rate=candidate.success_rate,
        success_rate_delta=success_delta,
        baseline_max_latency_ms=baseline.max_latency_ms,
        candidate_max_latency_ms=candidate.max_latency_ms,
        max_latency_delta_ms=latency_delta,
        regressed=bool(reasons),
        reasons=tuple(reasons),
        baseline_probe_names=baseline.probe_names,
        candidate_probe_names=candidate.probe_names,
    )
