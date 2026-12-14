"""Build deterministic, offline provenance for deployment evidence."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .schema import validate_evidence


@dataclass(frozen=True)
class EvidenceProvenance:
    """Content hash and producer metadata for an evidence payload."""

    schema_version: str
    producer: str
    evidence_sha256: str
    algorithm: str = "sha256"

    def as_dict(self) -> dict[str, str]:
        """Return a JSON-serializable provenance record."""
        return {
            "algorithm": self.algorithm,
            "evidence_sha256": self.evidence_sha256,
            "producer": self.producer,
            "schema_version": self.schema_version,
        }


def _validate_json_object_keys(payload: Any) -> None:
    """Reject object keys that JSON encoders would silently coerce."""
    if isinstance(payload, Mapping):
        for key, value in payload.items():
            if not isinstance(key, str):
                raise ValueError("JSON object keys must be strings")
            _validate_json_object_keys(value)
    elif isinstance(payload, (list, tuple)):
        for value in payload:
            _validate_json_object_keys(value)


def canonical_json(payload: Any) -> bytes:
    """Serialize JSON-compatible data deterministically before hashing it."""
    _validate_json_object_keys(payload)
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def canonical_evidence(payload: Mapping[str, Any]) -> bytes:
    """Serialize evidence deterministically before hashing it."""
    if not isinstance(payload, Mapping):
        raise ValueError("evidence must be a JSON object")
    return canonical_json(payload)


def build_provenance(payload: Mapping[str, Any], producer: str) -> EvidenceProvenance:
    """Create a SHA-256 provenance record without mutating the evidence."""
    if not isinstance(producer, str) or not producer.strip():
        raise ValueError("producer must be a non-empty string")
    normalized_producer = producer.strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", normalized_producer):
        raise ValueError("producer must contain only safe identifier characters")
    schema_version = validate_evidence(payload)
    digest = hashlib.sha256(canonical_evidence(payload)).hexdigest()
    return EvidenceProvenance(
        schema_version=schema_version,
        producer=normalized_producer,
        evidence_sha256=digest,
    )


def verify_provenance(
    payload: Mapping[str, Any],
    provenance: EvidenceProvenance,
) -> bool:
    """Return whether provenance matches the current evidence bytes."""
    if provenance.algorithm != "sha256":
        raise ValueError("unsupported provenance algorithm")
    expected = build_provenance(payload, provenance.producer)
    return (
        expected.schema_version == provenance.schema_version
        and expected.evidence_sha256 == provenance.evidence_sha256
    )
