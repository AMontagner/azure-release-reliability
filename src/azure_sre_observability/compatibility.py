"""Compatibility helpers for deployment evidence producers."""

from __future__ import annotations

from copy import deepcopy
from collections.abc import Mapping
from typing import Any

from .schema import DEFAULT_SCHEMA_VERSION, validate_evidence


def normalize_evidence(payload: Any) -> dict[str, Any]:
    """Normalize legacy evidence and validate it as the current contract."""
    if not isinstance(payload, Mapping):
        raise ValueError("evidence must be a JSON object")

    normalized = deepcopy(dict(payload))
    normalized.setdefault("schema_version", DEFAULT_SCHEMA_VERSION)
    validate_evidence(normalized, expected_version=DEFAULT_SCHEMA_VERSION)
    return normalized
