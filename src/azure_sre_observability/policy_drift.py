"""Detect deployment evidence thresholds weaker than a named SLO profile."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .policy_profiles import PolicyProfile, get_policy_profile


@dataclass(frozen=True)
class PolicyDriftReport:
    """Comparison between explicit evidence thresholds and profile defaults."""

    profile: str
    expected_min_success_rate: float
    actual_min_success_rate: float
    expected_max_latency_ms: float
    actual_max_latency_ms: float
    safe: bool
    reasons: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        """Return a JSON-serializable policy drift report."""
        return {
            "profile": self.profile,
            "expected_min_success_rate": self.expected_min_success_rate,
            "actual_min_success_rate": self.actual_min_success_rate,
            "expected_max_latency_ms": self.expected_max_latency_ms,
            "actual_max_latency_ms": self.actual_max_latency_ms,
            "safe": self.safe,
            "reasons": list(self.reasons),
        }


def check_policy_drift(
    payload: Mapping[str, Any],
    profile: str | PolicyProfile,
) -> PolicyDriftReport:
    """Reject explicit thresholds that relax the selected environment profile."""
    selected = get_policy_profile(profile) if isinstance(profile, str) else profile
    if not isinstance(payload, Mapping):
        raise ValueError("evidence must be a JSON object")

    policy = payload.get("policy", {})
    if not isinstance(policy, Mapping):
        raise ValueError("policy must be an object")

    expected_min = selected.min_success_rate
    expected_max = selected.max_latency_ms
    actual_min = policy.get("min_success_rate", expected_min)
    actual_max = policy.get("max_latency_ms", expected_max)
    if not isinstance(actual_min, (int, float)) or isinstance(actual_min, bool):
        raise ValueError("policy.min_success_rate must be numeric")
    if not isinstance(actual_max, (int, float)) or isinstance(actual_max, bool):
        raise ValueError("policy.max_latency_ms must be numeric")

    reasons: list[str] = []
    if actual_min < expected_min:
        reasons.append(
            f"min_success_rate={actual_min:g} is weaker than "
            f"{selected.name} profile={expected_min:g}"
        )
    if actual_max > expected_max:
        reasons.append(
            f"max_latency_ms={actual_max:g} is weaker than "
            f"{selected.name} profile={expected_max:g}"
        )

    return PolicyDriftReport(
        profile=selected.name,
        expected_min_success_rate=expected_min,
        actual_min_success_rate=float(actual_min),
        expected_max_latency_ms=expected_max,
        actual_max_latency_ms=float(actual_max),
        safe=not reasons,
        reasons=tuple(reasons),
    )
