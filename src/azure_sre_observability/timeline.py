"""Render a deterministic incident timeline from deployment evidence."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from typing import Any, Iterable

from .handoff import IncidentContext
from .health import DeploymentVerdict


@dataclass(frozen=True)
class TimelineEvent:
    """One ordered deployment or incident event."""

    occurred_at: str
    phase: str
    status: str
    message: str

    def as_dict(self) -> dict[str, str]:
        return asdict(self)


def events_from_records(records: Iterable[dict[str, Any]]) -> list[TimelineEvent]:
    """Validate event records and return them in chronological order."""
    events: list[TimelineEvent] = []
    for record in records:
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
                occurred_at=values["occurred_at"].strip(),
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
) -> str:
    """Return JSON for incident triage and post-incident review."""
    ordered_events = sorted(events, key=lambda event: event.occurred_at)
    payload = {
        "context": asdict(context),
        "decision": "continue" if verdict.healthy else "rollback",
        "healthy": verdict.healthy,
        "success_rate": round(verdict.success_rate, 3),
        "max_latency_ms": verdict.max_latency_ms,
        "reasons": list(verdict.reasons),
        "events": [event.as_dict() for event in ordered_events],
    }
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"
