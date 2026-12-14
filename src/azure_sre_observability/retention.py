"""Redact sensitive evidence and describe its retention window."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import re
from typing import Any, Mapping

from .provenance import canonical_json

_SENSITIVE_KEYS = frozenset(
    {
        "access_token",
        "api_key",
        "authorization",
        "client_secret",
        "connection_string",
        "password",
        "refresh_token",
        "secret",
        "token",
    }
)


def _normalise_key(key: object) -> str:
    value = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", str(key))
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")


def _is_sensitive_key(key: object) -> bool:
    normalized = _normalise_key(key)
    if normalized in _SENSITIVE_KEYS:
        return True
    return bool(
        set(normalized.split("_"))
        & {"api_key", "authorization", "credential", "password", "secret", "token"}
    )


def redact_payload(payload: Any) -> Any:
    """Recursively redact credential-like mapping values."""
    if isinstance(payload, Mapping):
        return {
            key: "[REDACTED]" if _is_sensitive_key(key) else redact_payload(value)
            for key, value in payload.items()
        }
    if isinstance(payload, list):
        return [redact_payload(value) for value in payload]
    if isinstance(payload, tuple):
        return [redact_payload(value) for value in payload]
    return payload


def _parse_created_at(created_at: str) -> datetime:
    if not isinstance(created_at, str) or not created_at.strip():
        raise ValueError("created_at must be a non-empty ISO-8601 string")
    value = created_at.strip().replace("Z", "+00:00")
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("created_at must include a timezone")
    return parsed.astimezone(timezone.utc)


@dataclass(frozen=True)
class RetentionManifest:
    """Storage metadata paired with sanitized deployment evidence."""

    artifact_name: str
    classification: str
    created_at: str
    expires_at: str
    retention_days: int
    evidence: Any
    evidence_sha256: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_retention_manifest(
    artifact_name: str,
    classification: str,
    created_at: str,
    retention_days: int,
    payload: Any,
) -> RetentionManifest:
    """Create a redacted evidence document with an explicit expiry."""
    metadata = (artifact_name, classification)
    if any(not isinstance(value, str) or not value.strip() for value in metadata):
        raise ValueError("artifact_name and classification must be non-empty strings")
    if not isinstance(retention_days, int) or isinstance(retention_days, bool) or retention_days <= 0:
        raise ValueError("retention_days must be a positive integer")

    created = _parse_created_at(created_at)
    expires = created + timedelta(days=retention_days)
    format_timestamp = lambda value: value.strftime("%Y-%m-%dT%H:%M:%SZ")
    sanitized = redact_payload(payload)
    evidence_sha256 = hashlib.sha256(canonical_json(sanitized)).hexdigest()
    return RetentionManifest(
        artifact_name=artifact_name.strip(),
        classification=classification.strip(),
        created_at=format_timestamp(created),
        expires_at=format_timestamp(expires),
        retention_days=retention_days,
        evidence=sanitized,
        evidence_sha256=evidence_sha256,
    )


def verify_retention_manifest(manifest: RetentionManifest) -> bool:
    """Return whether the retained evidence matches its recorded digest."""
    if not isinstance(manifest, RetentionManifest):
        raise TypeError("manifest must be a RetentionManifest")
    if not isinstance(manifest.evidence_sha256, str) or not manifest.evidence_sha256:
        return False
    metadata = (manifest.artifact_name, manifest.classification)
    if any(
        not isinstance(value, str)
        or not value.strip()
        or value != value.strip()
        for value in metadata
    ):
        return False
    try:
        created = _parse_created_at(manifest.created_at)
        expires = _parse_created_at(manifest.expires_at)
    except ValueError:
        return False
    if (
        not isinstance(manifest.retention_days, int)
        or isinstance(manifest.retention_days, bool)
        or manifest.retention_days <= 0
        or expires != created + timedelta(days=manifest.retention_days)
    ):
        return False
    if redact_payload(manifest.evidence) != manifest.evidence:
        return False
    try:
        actual = hashlib.sha256(canonical_json(manifest.evidence)).hexdigest()
    except (TypeError, ValueError):
        return False
    return actual == manifest.evidence_sha256


def is_retention_active(manifest: RetentionManifest, as_of: str) -> bool:
    """Return whether an evidence artifact is inside its approved window."""
    if not isinstance(manifest, RetentionManifest):
        raise TypeError("manifest must be a RetentionManifest")
    if not verify_retention_manifest(manifest):
        return False
    observed = _parse_created_at(as_of)
    created = _parse_created_at(manifest.created_at)
    expires = _parse_created_at(manifest.expires_at)
    return created <= observed < expires
