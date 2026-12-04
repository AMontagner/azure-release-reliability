"""Named SLO policies for environment-aware release gates."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PolicyProfile:
    """Default release-gate thresholds for an environment."""

    name: str
    min_success_rate: float
    max_latency_ms: float

    def as_policy(self) -> dict[str, float]:
        """Return thresholds suitable for merging with evidence policy."""
        return {
            "min_success_rate": self.min_success_rate,
            "max_latency_ms": self.max_latency_ms,
        }


_PROFILES = {
    "staging": PolicyProfile(
        name="staging",
        min_success_rate=0.95,
        max_latency_ms=750,
    ),
    "production": PolicyProfile(
        name="production",
        min_success_rate=1.0,
        max_latency_ms=500,
    ),
}


def available_profiles() -> tuple[str, ...]:
    """Return supported profile names in stable order."""
    return tuple(_PROFILES)


def get_policy_profile(name: str) -> PolicyProfile:
    """Return a named profile or explain the supported choices."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("policy profile must be a non-empty string")
    key = name.strip().lower()
    try:
        return _PROFILES[key]
    except KeyError as exc:
        choices = ", ".join(available_profiles())
        raise ValueError(f"unknown policy profile {name!r}; choose one of: {choices}") from exc
