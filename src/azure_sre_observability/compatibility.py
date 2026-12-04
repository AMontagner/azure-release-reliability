"""Compatibility helpers for deployment evidence producers."""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from .schema import DEFAULT_SCHEMA_VERSION, validate_evidence


@dataclass(frozen=True)
class CompatibilityReport:
    """Machine-readable producer compatibility result."""

    compatible: bool
    schema_version: str | None
    legacy: bool
    issues: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable report."""
        return {
            "compatible": self.compatible,
            "schema_version": self.schema_version,
            "legacy": self.legacy,
            "issues": list(self.issues),
        }


def normalize_evidence(payload: Any) -> dict[str, Any]:
    """Normalize legacy evidence and validate it as the current contract."""
    if not isinstance(payload, Mapping):
        raise ValueError("evidence must be a JSON object")

    normalized = deepcopy(dict(payload))
    normalized.setdefault("schema_version", DEFAULT_SCHEMA_VERSION)
    validate_evidence(normalized, expected_version=DEFAULT_SCHEMA_VERSION)
    return normalized


def assess_compatibility(payload: Any) -> CompatibilityReport:
    """Classify evidence as current, legacy-compatible, or incompatible."""
    if not isinstance(payload, Mapping):
        return CompatibilityReport(
            compatible=False,
            schema_version=None,
            legacy=False,
            issues=("evidence must be a JSON object",),
        )

    raw_version = payload.get("schema_version")
    version = raw_version if isinstance(raw_version, str) else None
    legacy = "schema_version" not in payload
    try:
        normalize_evidence(payload)
    except ValueError as exc:
        return CompatibilityReport(
            compatible=False,
            schema_version=version,
            legacy=legacy,
            issues=(str(exc),),
        )

    issues = (
        ("schema_version missing; normalize before release",)
        if legacy
        else ()
    )
    return CompatibilityReport(
        compatible=True,
        schema_version=version or DEFAULT_SCHEMA_VERSION,
        legacy=legacy,
        issues=issues,
    )
