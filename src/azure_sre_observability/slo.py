"""Calculate SLO error-budget burn rate and Prometheus metrics."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass

from .health import DeploymentVerdict
from .policy_profiles import get_policy_profile


_PROMETHEUS_LABEL_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")


def _validate_label_name(name: str) -> None:
    if not _PROMETHEUS_LABEL_NAME.fullmatch(name):
        raise ValueError(
            "metric label names must match Prometheus identifier syntax"
        )


@dataclass(frozen=True)
class BurnRateAssessment:
    """The observed error-budget consumption for one measurement window."""

    target_success_rate: float
    observed_success_rate: float
    error_budget_fraction: float
    burn_rate: float
    severity: str
    reason: str
    probe_names: tuple[str, ...] = ()

    @property
    def error_budget_remaining_fraction(self) -> float:
        """Return the fraction of the allowed error budget still available."""
        if self.error_budget_fraction == 0:
            return 1.0 if self.observed_success_rate >= self.target_success_rate else 0.0
        return max(0.0, min(1.0, 1.0 - self.burn_rate))

    def as_dict(self) -> dict[str, object]:
        """Return a JSON-serializable burn-rate assessment."""
        return {
            "target_success_rate": self.target_success_rate,
            "observed_success_rate": self.observed_success_rate,
            "error_budget_fraction": self.error_budget_fraction,
            "error_budget_remaining_fraction": self.error_budget_remaining_fraction,
            "burn_rate": self.burn_rate,
            "severity": self.severity,
            "reason": self.reason,
            "probe_names": list(self.probe_names),
        }


def assess_burn_rate(
    verdict: DeploymentVerdict,
    *,
    target_success_rate: float,
    warning_burn_rate: float = 2.0,
    critical_burn_rate: float = 14.0,
) -> BurnRateAssessment:
    """Classify how quickly a verdict consumes its allowed error budget."""
    try:
        target_is_finite = math.isfinite(target_success_rate)
    except (OverflowError, TypeError, ValueError):
        target_is_finite = False
    if not target_is_finite or not 0 < target_success_rate <= 1:
        raise ValueError(
            "target_success_rate must be a finite number greater than 0 and at most 1"
        )
    try:
        warning_is_finite = math.isfinite(warning_burn_rate)
        critical_is_finite = math.isfinite(critical_burn_rate)
    except (OverflowError, TypeError, ValueError):
        warning_is_finite = critical_is_finite = False
    if not warning_is_finite or warning_burn_rate <= 0:
        raise ValueError("warning_burn_rate must be finite and positive")
    if not critical_is_finite or critical_burn_rate < warning_burn_rate:
        raise ValueError(
            "critical_burn_rate must be finite and at least warning_burn_rate"
        )

    error_budget_fraction = 1.0 - target_success_rate
    observed_error_fraction = max(0.0, 1.0 - verdict.success_rate)
    if error_budget_fraction == 0:
        burn_rate = 0.0 if observed_error_fraction == 0 else math.inf
    else:
        burn_rate = observed_error_fraction / error_budget_fraction

    if burn_rate >= critical_burn_rate:
        severity = "critical"
        reason = "error budget is burning at the critical rate"
    elif burn_rate >= warning_burn_rate:
        severity = "warning"
        reason = "error budget is burning faster than the warning rate"
    else:
        severity = "healthy"
        reason = "error budget burn is within the expected rate"

    return BurnRateAssessment(
        target_success_rate=target_success_rate,
        observed_success_rate=verdict.success_rate,
        error_budget_fraction=error_budget_fraction,
        burn_rate=burn_rate,
        severity=severity,
        reason=reason,
        probe_names=verdict.probe_names,
    )


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r")


def render_slo_metrics(
    assessment: BurnRateAssessment,
    *,
    labels: Mapping[str, str] | None = None,
    policy_profile: str | None = None,
) -> str:
    """Render deterministic SLO burn-rate gauges in Prometheus format."""
    label_values: dict[str, str] = {}
    for key, value in (labels or {}).items():
        name = str(key)
        _validate_label_name(name)
        if name in label_values:
            raise ValueError(
                f"duplicate SLO metric label after string conversion: {name!r}"
            )
        label_values[name] = str(value)
    if policy_profile is not None:
        selected_profile = get_policy_profile(policy_profile).name
        existing_profile = label_values.get("policy_profile")
        if existing_profile is not None and existing_profile != selected_profile:
            raise ValueError("policy_profile label conflicts with the selected profile")
        label_values["policy_profile"] = selected_profile
    label_text = ""
    if label_values:
        rendered = ", ".join(
            f'{key}="{_escape_label(label_values[key])}"'
            for key in sorted(label_values)
        )
        label_text = "{" + rendered + "}"

    def sample(name: str, value: float | int) -> str:
        if isinstance(value, float) and math.isinf(value):
            rendered_value = "+Inf" if value > 0 else "-Inf"
        elif isinstance(value, float) and math.isnan(value):
            rendered_value = "NaN"
        else:
            rendered_value = f"{value:.6g}" if isinstance(value, float) else str(value)
        return f"{name}{label_text} {rendered_value}"

    severity_value = {"healthy": 0, "warning": 1, "critical": 2}[assessment.severity]
    lines = [
        "# HELP azure_slo_burn_rate Error-budget consumption rate for the observed window.",
        "# TYPE azure_slo_burn_rate gauge",
        sample("azure_slo_burn_rate", assessment.burn_rate),
        "# HELP azure_slo_error_budget_fraction Allowed error fraction for the SLO.",
        "# TYPE azure_slo_error_budget_fraction gauge",
        sample("azure_slo_error_budget_fraction", assessment.error_budget_fraction),
        "# HELP azure_slo_error_budget_remaining_fraction Fraction of the allowed error budget still available.",
        "# TYPE azure_slo_error_budget_remaining_fraction gauge",
        sample("azure_slo_error_budget_remaining_fraction", assessment.error_budget_remaining_fraction),
        "# HELP azure_slo_observed_success_rate Observed healthy probe ratio for the window.",
        "# TYPE azure_slo_observed_success_rate gauge",
        sample("azure_slo_observed_success_rate", assessment.observed_success_rate),
        "# HELP azure_slo_probe_count Number of probes represented by the SLO window.",
        "# TYPE azure_slo_probe_count gauge",
        sample("azure_slo_probe_count", len(assessment.probe_names)),
        "# HELP azure_slo_target_success_rate Configured minimum healthy probe ratio.",
        "# TYPE azure_slo_target_success_rate gauge",
        sample("azure_slo_target_success_rate", assessment.target_success_rate),
        "# HELP azure_slo_burn_severity Numeric severity: 0 healthy, 1 warning, 2 critical.",
        "# TYPE azure_slo_burn_severity gauge",
        sample("azure_slo_burn_severity", severity_value),
        "# HELP azure_slo_gate_hold Whether the SLO gate should hold promotion: 1 critical, 0 otherwise.",
        "# TYPE azure_slo_gate_hold gauge",
        sample("azure_slo_gate_hold", int(assessment.severity == "critical")),
    ]
    return "\n".join(lines) + "\n"

