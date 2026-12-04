"""Render deployment verdicts as Prometheus text exposition."""

from __future__ import annotations

from collections.abc import Mapping

from .health import DeploymentVerdict


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", "\\n")


def render_prometheus_metrics(
    verdict: DeploymentVerdict,
    *,
    labels: Mapping[str, str] | None = None,
) -> str:
    """Return deterministic health-gate metrics for a scrape endpoint."""
    label_values = {str(key): str(value) for key, value in (labels or {}).items()}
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
        "# HELP azure_deployment_max_latency_ms Maximum observed probe latency.",
        "# TYPE azure_deployment_max_latency_ms gauge",
        sample("azure_deployment_max_latency_ms", verdict.max_latency_ms),
        "# HELP azure_deployment_rollback_recommended 1 when the release gate recommends rollback.",
        "# TYPE azure_deployment_rollback_recommended gauge",
        sample("azure_deployment_rollback_recommended", int(not verdict.healthy)),
    ]
    return "\n".join(lines) + "\n"
