"""Azure SRE deployment evidence evaluation."""

from .canary import CanaryDecision, compare_canary
from .handoff import IncidentContext, render_incident_handoff
from .health import DeploymentVerdict, ProbeResult, evaluate_deployment
from .monitor import probe_from_monitor, probes_from_monitor

__all__ = [
    "CanaryDecision",
    "DeploymentVerdict",
    "IncidentContext",
    "ProbeResult",
    "compare_canary",
    "evaluate_deployment",
    "probe_from_monitor",
    "probes_from_monitor",
    "render_incident_handoff",
]
