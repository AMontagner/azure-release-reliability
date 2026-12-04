"""Normalize Azure Monitor-style availability results."""

from typing import Any, Iterable

from .health import ProbeResult


_SUCCESS_STATUSES = frozenset({"succeeded", "available", "pass", "passed", "ok", "healthy"})
_FAILURE_STATUSES = frozenset({"failed", "unavailable", "fail", "error", "unhealthy"})


def probe_from_monitor(
    record: dict[str, Any], *, threshold_ms: float = 500
) -> ProbeResult:
    """Map one provider record to the portable probe contract."""
    name = record.get("name") or record.get("testName")
    if not name:
        raise ValueError("monitor record requires name or testName")

    raw_status = str(
        record.get("availabilityResult") or record.get("status") or "unknown"
    ).strip()
    normalized_status = raw_status.lower()
    if normalized_status in _SUCCESS_STATUSES:
        status = "pass"
    elif normalized_status in _FAILURE_STATUSES:
        status = "fail"
    else:
        status = normalized_status

    raw_latency = record.get("durationMs", record.get("latencyMs"))
    if raw_latency is None:
        raise ValueError(f"monitor record {name!r} requires durationMs or latencyMs")
    try:
        latency_ms = float(raw_latency)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"monitor record {name!r} has invalid latency") from exc

    detail = str(record.get("message") or record.get("detail") or "")
    return ProbeResult(
        name=str(name),
        status=status,
        latency_ms=latency_ms,
        threshold_ms=threshold_ms,
        detail=detail,
    )


def probes_from_monitor(
    records: Iterable[dict[str, Any]], *, threshold_ms: float = 500
) -> list[ProbeResult]:
    """Normalize a collection while preserving provider order."""
    return [probe_from_monitor(record, threshold_ms=threshold_ms) for record in records]
