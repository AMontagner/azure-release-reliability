"""Incident-ready rendering for deployment health decisions."""

from dataclasses import asdict, dataclass
import hashlib
import json
import unicodedata

from .health import DeploymentVerdict
from .policy_profiles import get_policy_profile
from .provenance import EvidenceProvenance
from .triage import assess_incident


_MAX_CONTEXT_FIELD_LENGTH = 128
CORRELATION_KEY_SCHEME = "sha256-nfc-v1"
HANDOFF_SCHEMA_VERSION = "1.0"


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
        canonical = tuple(
            unicodedata.normalize("NFC", value.strip()) for value in values
        )
        if any(
            unicodedata.category(character) == "Cc"
            for value in canonical
            for character in value
        ):
            raise ValueError(
                "incident context fields must not contain control characters"
            )
        if any(
            unicodedata.category(character) == "Cf"
            for value in canonical
            for character in value
        ):
            raise ValueError(
                "incident context fields must not contain Unicode format characters"
            )
        if any(len(value) > _MAX_CONTEXT_FIELD_LENGTH for value in canonical):
            raise ValueError(
                "incident context fields must be at most 128 characters"
            )
        object.__setattr__(self, "service", canonical[0])
        object.__setattr__(self, "environment", canonical[1])
        object.__setattr__(self, "deployment_id", canonical[2])
        object.__setattr__(self, "commit_sha", canonical[3])

    def correlation_key(self) -> str:
        """Return a deterministic key for deduplicating this release context."""
        encoded = "\0".join(
            (self.service, self.environment, self.deployment_id, self.commit_sha)
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def correlation_key_scheme(self) -> str:
        """Return the canonicalization scheme used by the correlation key."""
        return CORRELATION_KEY_SCHEME


def render_incident_handoff(
    context: IncidentContext,
    verdict: DeploymentVerdict,
    provenance: EvidenceProvenance | None = None,
    policy_profile: str | None = None,
) -> str:
    """Return deterministic JSON that an incident system can ingest."""
    payload = {
        "schema_version": HANDOFF_SCHEMA_VERSION,
        "service": context.service,
        "environment": context.environment,
        "deployment_id": context.deployment_id,
        "commit_sha": context.commit_sha,
        "correlation_key": context.correlation_key(),
        "correlation_key_scheme": context.correlation_key_scheme(),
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
