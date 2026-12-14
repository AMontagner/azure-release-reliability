"""Azure SRE deployment evidence evaluation."""

from .azure_devops import pipeline_commands
from .canary import CanaryDecision, compare_canary
from .compatibility import (
    CompatibilityReport,
    assess_compatibility,
    normalize_evidence,
)
from .handoff import CORRELATION_KEY_SCHEME, HANDOFF_SCHEMA_VERSION, IncidentContext, render_incident_handoff
from .health import DeploymentVerdict, ProbeResult, evaluate_deployment
from .monitor import probe_from_monitor, probes_from_monitor
from .policy_profiles import PolicyProfile, available_profiles, get_policy_profile
from .policy_drift import PolicyDriftReport, check_policy_drift
from .provenance import (
    EvidenceProvenance,
    build_provenance,
    canonical_evidence,
    canonical_json,
    verify_provenance,
)
from .promotion import PromotionReport, build_promotion_report
from .retention import (
    RetentionManifest,
    build_retention_manifest,
    is_retention_active,
    redact_payload,
    verify_retention_manifest,
)
from .rollback import RollbackVerification, render_rollback_metrics, verify_rollback
from .slo import BurnRateAssessment, assess_burn_rate, render_slo_metrics
from .triage import IncidentAssessment, assess_incident
from .schema import (
    DEFAULT_SCHEMA_VERSION,
    SUPPORTED_SCHEMA_VERSIONS,
    validate_evidence,
)
from .slo_diff import SloDiff, diff_verdicts
from .timeline import (
    TimelineEvent,
    TimelineSummary,
    events_from_records,
    render_incident_timeline,
    render_incident_timeline_metrics,
    summarize_timeline,
)
from .metrics import render_prometheus_metrics

__all__ = [
    "CanaryDecision",
    "CORRELATION_KEY_SCHEME",
    "HANDOFF_SCHEMA_VERSION",
    "BurnRateAssessment",
    "CompatibilityReport",
    "DEFAULT_SCHEMA_VERSION",
    "DeploymentVerdict",
    "IncidentContext",
    "IncidentAssessment",
    "PolicyProfile",
    "PolicyDriftReport",
    "EvidenceProvenance",
    "ProbeResult",
    "PromotionReport",
    "RetentionManifest",
    "RollbackVerification",
    "SloDiff",
    "SUPPORTED_SCHEMA_VERSIONS",
    "TimelineEvent",
    "TimelineSummary",
    "assess_compatibility",
    "assess_burn_rate",
    "assess_incident",
    "available_profiles",
    "build_promotion_report",
    "build_retention_manifest",
    "build_provenance",
    "canonical_evidence",
    "canonical_json",
    "check_policy_drift",
    "compare_canary",
    "diff_verdicts",
    "evaluate_deployment",
    "events_from_records",
    "get_policy_profile",
    "normalize_evidence",
    "is_retention_active",
    "pipeline_commands",
    "probe_from_monitor",
    "probes_from_monitor",
    "redact_payload",
    "render_incident_handoff",
    "render_incident_timeline",
    "render_incident_timeline_metrics",
    "summarize_timeline",
    "render_rollback_metrics",
    "render_prometheus_metrics",
    "render_slo_metrics",
    "validate_evidence",
    "verify_provenance",
    "verify_retention_manifest",
    "verify_rollback",
]
