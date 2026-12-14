"""Deterministic deployment health and rollback policy evaluation."""

from dataclasses import dataclass
import math
from typing import Iterable


_HEALTHY_STATUSES = frozenset({"pass", "passed", "ok", "healthy", "success"})


def _is_finite_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except (OverflowError, ValueError):
        return False


@dataclass(frozen=True)
class ProbeResult:
    """One observed deployment check."""

    name: str
    status: str
    latency_ms: float
    threshold_ms: float
    detail: str = ""

    def is_healthy(self) -> bool:
        """Return whether status and latency satisfy this probe's budget."""
        status = self.status.strip().lower() if isinstance(self.status, str) else ""
        return (
            status in _HEALTHY_STATUSES
            and _is_finite_number(self.latency_ms)
            and _is_finite_number(self.threshold_ms)
            and self.latency_ms >= 0
            and self.latency_ms <= self.threshold_ms
        )


@dataclass(frozen=True)
class DeploymentVerdict:
    """The release-gate decision and the evidence behind it."""

    healthy: bool
    success_rate: float
    max_latency_ms: float
    reasons: tuple[str, ...]
    probe_names: tuple[str, ...] = ()


def evaluate_deployment(
    probes: Iterable[ProbeResult],
    *,
    min_success_rate: float = 1.0,
    max_latency_ms: float | None = None,
) -> DeploymentVerdict:
    """Evaluate probe evidence using an explicit, deterministic policy."""
    if not _is_finite_number(min_success_rate) or not 0 <= min_success_rate <= 1:
        raise ValueError("min_success_rate must be a finite number between 0 and 1")
    if (
        max_latency_ms is not None
        and (
            isinstance(max_latency_ms, bool)
            or not isinstance(max_latency_ms, (int, float))
            or not _is_finite_number(max_latency_ms)
            or max_latency_ms < 0
        )
    ):
        raise ValueError("max_latency_ms must be a finite non-negative number")

    probe_list = list(probes)
    if not probe_list:
        raise ValueError("at least one probe is required")
    if any(not isinstance(probe, ProbeResult) for probe in probe_list):
        raise ValueError("probes must contain ProbeResult instances")
    if any(
        isinstance(value, bool) or not isinstance(value, (int, float))
        for probe in probe_list
        for value in (probe.latency_ms, probe.threshold_ms)
    ):
        raise ValueError("probe latency and threshold values must be numeric")

    probe_names = tuple(
        probe.name.strip() if isinstance(probe.name, str) else probe.name
        for probe in probe_list
    )
    if any(not isinstance(name, str) or not name for name in probe_names):
        raise ValueError("probe names must be non-empty")
    if any(
        not isinstance(probe.status, str) or not probe.status.strip()
        for probe in probe_list
    ):
        raise ValueError("probe statuses must be non-empty")
    if len(set(probe_names)) != len(probe_names):
        raise ValueError("probe names must be unique")

    healthy_count = sum(probe.is_healthy() for probe in probe_list)
    success_rate = healthy_count / len(probe_list)
    observed_max_latency = max(probe.latency_ms for probe in probe_list)

    reasons: list[str] = []
    for probe, probe_name in zip(probe_list, probe_names):
        if not probe.is_healthy():
            reasons.append(
                f"{probe_name}: status={probe.status!r}, "
                f"latency_ms={probe.latency_ms}, threshold_ms={probe.threshold_ms}"
            )

    if success_rate < min_success_rate:
        reasons.append(
            f"success_rate={success_rate:.3f} below minimum={min_success_rate:.3f}"
        )

    if max_latency_ms is not None and observed_max_latency > max_latency_ms:
        reasons.append(
            f"max_latency_ms={observed_max_latency:g} exceeds budget={max_latency_ms:g}"
        )

    return DeploymentVerdict(
        healthy=not reasons,
        success_rate=success_rate,
        max_latency_ms=observed_max_latency,
        reasons=tuple(reasons),
        probe_names=probe_names,
    )
