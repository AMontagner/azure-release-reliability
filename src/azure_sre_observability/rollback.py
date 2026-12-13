"""Verify that a rollback target restores healthy deployment evidence."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass

from .health import DeploymentVerdict


_PROMETHEUS_LABEL_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")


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


def _validate_label_name(name: str) -> None:
    if not _PROMETHEUS_LABEL_NAME.fullmatch(name):
        raise ValueError(f"invalid Prometheus label name: {name!r}")


def _escape_label(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
    )


def render_rollback_metrics(
    result: RollbackVerification,
    *,
    labels: Mapping[str, str] | None = None,
    policy_profile: str | None = None,
) -> str:
    """Render deterministic rollback verification gauges for dashboards."""
    label_values: dict[str, str] = {}
    for key, value in (labels or {}).items():
        name = str(key)
        _validate_label_name(name)
        if name in label_values:
            raise ValueError(f"duplicate Prometheus label after string conversion: {name!r}")
        label_values[name] = str(value)
    if policy_profile is not None:
        existing_profile = label_values.get("policy_profile")
        if existing_profile is not None and existing_profile != policy_profile:
            raise ValueError("policy_profile label conflicts with the selected profile")
        label_values["policy_profile"] = policy_profile
    label_text = ""
    if label_values:
        rendered = ", ".join(
            f'{key}="{_escape_label(label_values[key])}"'
            for key in sorted(label_values)
        )
        label_text = "{" + rendered + "}"

    def sample(name: str, value: bool | int) -> str:
        return f"{name}{label_text} {int(value)}"

    lines = [
        "# HELP azure_rollback_verified 1 when the stable and rollback revisions are healthy.",
        "# TYPE azure_rollback_verified gauge",
        sample("azure_rollback_verified", result.verified),
        "# HELP azure_rollback_stable_healthy 1 when stable revision evidence is healthy.",
        "# TYPE azure_rollback_stable_healthy gauge",
        sample("azure_rollback_stable_healthy", result.stable_healthy),
        "# HELP azure_rollback_target_healthy 1 when rollback target evidence is healthy.",
        "# TYPE azure_rollback_target_healthy gauge",
        sample("azure_rollback_target_healthy", result.rollback_healthy),
        "# HELP azure_rollback_follow_up_required 1 when responders need follow-up after rollback.",
        "# TYPE azure_rollback_follow_up_required gauge",
        sample("azure_rollback_follow_up_required", not result.verified),
        "# HELP azure_rollback_reason_count Number of failed rollback verification checks.",
        "# TYPE azure_rollback_reason_count gauge",
        sample("azure_rollback_reason_count", len(result.reasons)),
    ]
    return "\n".join(lines) + "\n"


def verify_rollback(
    stable: DeploymentVerdict,
    rollback: DeploymentVerdict,
) -> RollbackVerification:
    """Require healthy evidence with comparable probe coverage."""
    reasons: list[str] = []
    if stable.probe_names or rollback.probe_names:
        stable_names = Counter(stable.probe_names)
        rollback_names = Counter(rollback.probe_names)
        if stable_names != rollback_names:
            details: list[str] = []
            missing = sorted((stable_names - rollback_names).elements())
            unexpected = sorted((rollback_names - stable_names).elements())
            if missing:
                details.append("missing=" + ",".join(missing))
            if unexpected:
                details.append("unexpected=" + ",".join(unexpected))
            reasons.append("rollback probe coverage changed: " + "; ".join(details))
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
