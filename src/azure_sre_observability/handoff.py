"""Incident-ready rendering for deployment health decisions."""

from dataclasses import asdict, dataclass
import json

from .health import DeploymentVerdict
from .policy_profiles import get_policy_profile
from .provenance import EvidenceProvenance
from .triage import assess_incident


@dataclass(frozen=True)
class IncidentContext:
    """Stable identifiers needed to correlate a release decision."""

    service: str
    environment: str
    deployment_id: str
    commit_sha: str

    def __post_init__(self) -> None:
        values = (self.service, self.environment, self.deployment_id, self.commit_sha)
        if any(not isinstance(value, str) or not value.strip() for value in values):
            raise ValueError(
                "incident context fields must be non-empty strings"
            )
        object.__setattr__(self, "service", self.service.strip())
        object.__setattr__(self, "environment", self.environment.strip())
        object.__setattr__(self, "deployment_id", self.deployment_id.strip())
        object.__setattr__(self, "commit_sha", self.commit_sha.strip())


def render_incident_handoff(
    context: IncidentContext,
    verdict: DeploymentVerdict,
    provenance: EvidenceProvenance | None = None,
    policy_profile: str | None = None,
) -> str:
    """Return deterministic JSON that an incident system can ingest."""
    payload = {
        "service": context.service,
        "environment": context.environment,
        "deployment_id": context.deployment_id,
        "commit_sha": context.commit_sha,
        "decision": "continue" if verdict.healthy else "rollback",
        "healthy": verdict.healthy,
        "incident_assessment": assess_incident(verdict).as_dict(),
        "probe_names": list(verdict.probe_names),
        "success_rate": round(verdict.success_rate, 3),
        "max_latency_ms": verdict.max_latency_ms,
        "reasons": list(verdict.reasons),
        "context": asdict(context),
    }
    if policy_profile is not None:
        payload["policy_profile"] = get_policy_profile(policy_profile).name
    if provenance is not None:
        payload["evidence_provenance"] = provenance.as_dict()
    return json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n"
