"""Azure SRE deployment evidence evaluation."""

from .azure_devops import pipeline_commands
from .canary import CanaryDecision, compare_canary
from .handoff import IncidentContext, render_incident_handoff
from .health import DeploymentVerdict, ProbeResult, evaluate_deployment
from .monitor import probe_from_monitor, probes_from_monitor
from .promotion import PromotionReport, build_promotion_report
from .timeline import (
    TimelineEvent,
    events_from_records,
    render_incident_timeline,
)

__all__ = [
    "CanaryDecision",
    "DeploymentVerdict",
    "IncidentContext",
    "ProbeResult",
    "PromotionReport",
    "TimelineEvent",
    "build_promotion_report",
    "compare_canary",
    "evaluate_deployment",
    "events_from_records",
    "pipeline_commands",
    "probe_from_monitor",
    "probes_from_monitor",
    "render_incident_handoff",
    "render_incident_timeline",
]
