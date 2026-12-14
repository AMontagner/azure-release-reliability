"""Render a deterministic incident timeline from deployment evidence."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import re
from collections.abc import Mapping
from typing import Any, Iterable

from .handoff import IncidentContext
from .health import DeploymentVerdict


_PROMETHEUS_LABEL_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")


@dataclass(frozen=True)
class TimelineEvent:
    """One ordered deployment or incident event."""

    occurred_at: str
    phase: str
    status: str
    message: str

    def __post_init__(self) -> None:
        values = (self.occurred_at, self.phase, self.status, self.message)
        if any(not isinstance(value, str) or not value.strip() for value in values):
            raise ValueError(
                "timeline events require non-empty occurred_at, phase, status, and message"
            )
        object.__setattr__(
            self, "occurred_at", _normalise_event_timestamp(self.occurred_at.strip())
        )
        object.__setattr__(self, "phase", self.phase.strip())
        object.__setattr__(self, "status", self.status.strip())
        object.__setattr__(self, "message", self.message.strip())

    def as_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass(frozen=True)
class TimelineSummary:
    """Structured incident state shared by JSON and metrics consumers."""

    event_count: int
    failed_event_count: int
    rollback_started: bool
    rollback_completed: bool
    rollback_failed: bool
    follow_up_required: bool

    def as_dict(self) -> dict[str, bool | int]:
        return asdict(self)


def summarize_timeline(
    verdict: DeploymentVerdict,
    events: Iterable[TimelineEvent],
) -> TimelineSummary:
    """Summarize ordered events into deterministic recovery state."""
    ordered_events = sorted(events, key=lambda event: event.occurred_at)
    failed_events = sum(
        event.status.lower() in {"failed", "error", "timed_out", "timeout"}
        for event in ordered_events
    )
    rollback_events = [
        event for event in ordered_events if event.phase.lower() == "rollback"
    ]
    rollback_started = bool(rollback_events)
    rollback_completed = any(
        event.status.lower() in {"completed", "succeeded", "passed", "finished"}
        for event in rollback_events
    )
    rollback_failed = any(
        event.status.lower() in {"failed", "error", "timed_out", "timeout"}
        for event in rollback_events
    )
    return TimelineSummary(
        event_count=len(ordered_events),
        failed_event_count=failed_events,
        rollback_started=rollback_started,
        rollback_completed=rollback_completed,
        rollback_failed=rollback_failed,
        follow_up_required=(
            not verdict.healthy
            or failed_events > 0
            or (rollback_started and not rollback_completed)
        ),
    )


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def render_incident_timeline_metrics(
    context: IncidentContext,
    verdict: DeploymentVerdict,
    events: Iterable[TimelineEvent],
    *,
    labels: Mapping[str, str] | None = None,
    policy_profile: str | None = None,
) -> str:
    """Render deterministic gauges that summarize an incident timeline."""
    ordered_events = sorted(events, key=lambda event: event.occurred_at)
    provided_labels: dict[str, str] = {}
    for key, value in (labels or {}).items():
        name = str(key)
        if not _PROMETHEUS_LABEL_NAME.fullmatch(name):
            raise ValueError(f"invalid Prometheus label name: {name!r}")
        if name in provided_labels:
            raise ValueError(
                f"duplicate Prometheus label after string conversion: {name!r}"
            )
        provided_labels[name] = str(value)
    for key in ("environment", "service"):
        if key in provided_labels and provided_labels[key] != getattr(context, key):
            raise ValueError(f"{key} label conflicts with incident context")
    if policy_profile is not None:
        existing_profile = provided_labels.get("policy_profile")
        if existing_profile is not None and existing_profile != policy_profile:
            raise ValueError("policy_profile label conflicts with selected profile")
        provided_labels["policy_profile"] = policy_profile
    label_values = {
        "environment": context.environment,
        "service": context.service,
        **provided_labels,
    }
    label_text = "{" + ", ".join(
        f'{key}="{_escape_label(label_values[key])}"'
        for key in sorted(label_values)
    ) + "}"
    summary = summarize_timeline(verdict, ordered_events)

    def sample(name: str, value: bool | int) -> str:
        return f"{name}{label_text} {int(value)}"

    lines = [
        "# HELP azure_incident_timeline_healthy 1 when the deployment verdict is healthy.",
        "# TYPE azure_incident_timeline_healthy gauge",
        sample("azure_incident_timeline_healthy", verdict.healthy),
        "# HELP azure_incident_timeline_probe_count Number of probes represented by deployment evidence.",
        "# TYPE azure_incident_timeline_probe_count gauge",
        sample("azure_incident_timeline_probe_count", len(verdict.probe_names)),
        "# HELP azure_incident_timeline_event_count Number of ordered incident timeline events.",
        "# TYPE azure_incident_timeline_event_count gauge",
        sample("azure_incident_timeline_event_count", summary.event_count),
        "# HELP azure_incident_timeline_failed_event_count Number of failed or timed out timeline events.",
        "# TYPE azure_incident_timeline_failed_event_count gauge",
        sample("azure_incident_timeline_failed_event_count", summary.failed_event_count),
        "# HELP azure_incident_timeline_rollback_started 1 when a rollback phase is present.",
        "# TYPE azure_incident_timeline_rollback_started gauge",
        sample("azure_incident_timeline_rollback_started", summary.rollback_started),
        "# HELP azure_incident_timeline_rollback_completed 1 when a rollback phase completes successfully.",
        "# TYPE azure_incident_timeline_rollback_completed gauge",
        sample("azure_incident_timeline_rollback_completed", summary.rollback_completed),
        "# HELP azure_incident_timeline_rollback_failed 1 when a rollback phase fails or times out.",
        "# TYPE azure_incident_timeline_rollback_failed gauge",
        sample("azure_incident_timeline_rollback_failed", summary.rollback_failed),
        "# HELP azure_incident_timeline_follow_up_required 1 when responders need follow-up.",
        "# TYPE azure_incident_timeline_follow_up_required gauge",
        sample(
            "azure_incident_timeline_follow_up_required",
            summary.follow_up_required,
        ),
    ]
    return "\n".join(lines) + "\n"


def _normalise_event_timestamp(value: str) -> str:
    """Require a timezone-aware ISO-8601 timestamp and normalize it to UTC."""
    normalized = value.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError("timeline occurred_at must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError("timeline occurred_at must include a timezone")
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def events_from_records(records: Iterable[dict[str, Any]]) -> list[TimelineEvent]:
    """Validate event records and return them in chronological order."""
    events: list[TimelineEvent] = []
    for record in records:
        if not isinstance(record, Mapping):
            raise ValueError("timeline events must be objects")
        values = {
            "occurred_at": record.get("occurred_at"),
            "phase": record.get("phase"),
            "status": record.get("status"),
            "message": record.get("message"),
        }
        if any(not isinstance(value, str) or not value.strip() for value in values.values()):
            raise ValueError(
                "timeline events require non-empty occurred_at, phase, status, and message"
            )
        events.append(
            TimelineEvent(
                occurred_at=_normalise_event_timestamp(values["occurred_at"].strip()),
                phase=values["phase"].strip(),
                status=values["status"].strip(),
                message=values["message"].strip(),
            )
        )
    return sorted(events, key=lambda event: event.occurred_at)


def render_incident_timeline(
    context: IncidentContext,
    verdict: DeploymentVerdict,
    events: Iterable[TimelineEvent],
    policy_profile: str | None = None,
) -> str:
    """Return JSON for incident triage and post-incident review."""
    ordered_events = sorted(events, key=lambda event: event.occurred_at)
    payload = {
        "context": asdict(context),
        "decision": "continue" if verdict.healthy else "rollback",
        "healthy": verdict.healthy,
        "probe_names": list(verdict.probe_names),
        "success_rate": round(verdict.success_rate, 3),
        "max_latency_ms": verdict.max_latency_ms,
        "reasons": list(verdict.reasons),
        "events": [event.as_dict() for event in ordered_events],
        "summary": summarize_timeline(verdict, ordered_events).as_dict(),
    }
    if policy_profile is not None:
        payload["policy_profile"] = policy_profile
    return json.dumps(
        payload,
        indent=2,
        sort_keys=True,
        allow_nan=False,
    ) + "\n"
