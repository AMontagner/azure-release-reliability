"""Render deployment verdicts as Prometheus text exposition."""

from __future__ import annotations

import re
from collections.abc import Mapping

from .health import DeploymentVerdict
from .policy_profiles import get_policy_profile


_PROMETHEUS_LABEL_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")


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


def render_prometheus_metrics(
    verdict: DeploymentVerdict,
    *,
    labels: Mapping[str, str] | None = None,
    policy_profile: str | None = None,
    policy_min_success_rate: float | None = None,
    policy_max_latency_ms: float | None = None,
) -> str:
    """Return deterministic health-gate metrics for a scrape endpoint."""
    label_values: dict[str, str] = {}
    for key, value in (labels or {}).items():
        name = str(key)
        _validate_label_name(name)
        if name in label_values:
            raise ValueError(f"duplicate Prometheus label after string conversion: {name!r}")
        label_values[name] = str(value)
    if policy_profile is not None:
        selected = get_policy_profile(policy_profile)
        selected_profile = selected.name
        existing_profile = label_values.get("policy_profile")
        if existing_profile is not None and existing_profile != selected_profile:
            raise ValueError("policy_profile label conflicts with the selected profile")
        label_values["policy_profile"] = selected_profile
        if policy_min_success_rate is None:
            policy_min_success_rate = selected.min_success_rate
        if policy_max_latency_ms is None:
            policy_max_latency_ms = selected.max_latency_ms
    label_text = ""
    if label_values:
        rendered = ", ".join(
            f'{key}="{_escape_label(label_values[key])}"'
            for key in sorted(label_values)
        )
        label_text = "{" + rendered + "}"

    def sample(name: str, value: float | int) -> str:
        rendered_value = f"{value:.6g}" if isinstance(value, float) else str(value)
        return f"{name}{label_text} {rendered_value}"

    lines = [
        "# HELP azure_deployment_health 1 when deployment evidence meets its policy.",
        "# TYPE azure_deployment_health gauge",
        sample("azure_deployment_health", int(verdict.healthy)),
        "# HELP azure_deployment_success_rate Observed healthy probe ratio.",
        "# TYPE azure_deployment_success_rate gauge",
        sample("azure_deployment_success_rate", verdict.success_rate),
        "# HELP azure_deployment_probe_count Number of probes represented by deployment evidence.",
        "# TYPE azure_deployment_probe_count gauge",
        sample("azure_deployment_probe_count", len(verdict.probe_names)),
        "# HELP azure_deployment_max_latency_ms Maximum observed probe latency.",
        "# TYPE azure_deployment_max_latency_ms gauge",
        sample("azure_deployment_max_latency_ms", verdict.max_latency_ms),
    ]
    if policy_min_success_rate is not None:
        lines.extend(
            (
                "# HELP azure_deployment_policy_success_rate Configured minimum healthy probe ratio.",
                "# TYPE azure_deployment_policy_success_rate gauge",
                sample("azure_deployment_policy_success_rate", policy_min_success_rate),
            )
        )
    if policy_max_latency_ms is not None:
        lines.extend(
            (
                "# HELP azure_deployment_policy_max_latency_ms Configured maximum latency.",
                "# TYPE azure_deployment_policy_max_latency_ms gauge",
                sample("azure_deployment_policy_max_latency_ms", policy_max_latency_ms),
            )
        )
    lines.extend(
        (
            "# HELP azure_deployment_rollback_recommended 1 when the release gate recommends rollback.",
            "# TYPE azure_deployment_rollback_recommended gauge",
            sample("azure_deployment_rollback_recommended", int(not verdict.healthy)),
        )
    )
    return "\n".join(lines) + "\n"
