"""Validate deployment evidence before policy evaluation."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

_REQUIRED_PROBE_FIELDS = ("name", "status", "latency_ms", "threshold_ms")
DEFAULT_SCHEMA_VERSION = "1.0"
SUPPORTED_SCHEMA_VERSIONS = (DEFAULT_SCHEMA_VERSION,)


def _is_number(value: Any) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except (OverflowError, ValueError):
        return False


def validate_evidence(
    payload: Any,
    *,
    expected_version: str | None = None,
) -> str:
    """Raise ValueError when evidence cannot satisfy the probe contract."""
    errors: list[str] = []
    if not isinstance(payload, Mapping):
        raise ValueError("evidence must be a JSON object")

    schema_version = payload.get("schema_version", DEFAULT_SCHEMA_VERSION)
    if not isinstance(schema_version, str) or not schema_version.strip():
        errors.append("schema_version must be a non-empty string")
    elif schema_version not in SUPPORTED_SCHEMA_VERSIONS:
        supported = ", ".join(SUPPORTED_SCHEMA_VERSIONS)
        errors.append(
            f"schema_version {schema_version!r} is unsupported; choose one of: {supported}"
        )

    if expected_version is not None and schema_version != expected_version:
        errors.append(
            f"schema_version {schema_version!r} does not match expected={expected_version!r}"
        )

    probes = payload.get("probes")
    if not isinstance(probes, list) or not probes:
        errors.append("probes must be a non-empty array")
    else:
        for index, probe in enumerate(probes):
            prefix = f"probes[{index}]"
            if not isinstance(probe, Mapping):
                errors.append(f"{prefix} must be an object")
                continue
            for field in _REQUIRED_PROBE_FIELDS:
                if field not in probe:
                    errors.append(f"{prefix}.{field} is required")
            if "name" in probe and (
                not isinstance(probe["name"], str) or not probe["name"].strip()
            ):
                errors.append(f"{prefix}.name must be a non-empty string")
            if "status" in probe and (
                not isinstance(probe["status"], str) or not probe["status"].strip()
            ):
                errors.append(f"{prefix}.status must be a non-empty string")
            if "latency_ms" in probe and (
                not _is_number(probe["latency_ms"]) or probe["latency_ms"] < 0
            ):
                errors.append(f"{prefix}.latency_ms must be a non-negative number")
            if "threshold_ms" in probe and (
                not _is_number(probe["threshold_ms"]) or probe["threshold_ms"] <= 0
            ):
                errors.append(f"{prefix}.threshold_ms must be a positive number")
            if "detail" in probe and not isinstance(probe["detail"], str):
                errors.append(f"{prefix}.detail must be a string")

    policy = payload.get("policy", {})
    if not isinstance(policy, Mapping):
        errors.append("policy must be an object")
    else:
        if "profile" in policy and (
            not isinstance(policy["profile"], str) or not policy["profile"].strip()
        ):
            errors.append("policy.profile must be a non-empty string")
        if "min_success_rate" in policy and (
            not _is_number(policy["min_success_rate"])
            or not 0 <= policy["min_success_rate"] <= 1
        ):
            errors.append("policy.min_success_rate must be between 0 and 1")
        if "max_latency_ms" in policy and (
            not _is_number(policy["max_latency_ms"]) or policy["max_latency_ms"] <= 0
        ):
            errors.append("policy.max_latency_ms must be a positive number")

    if errors:
        raise ValueError("evidence schema invalid: " + "; ".join(errors))
    return schema_version
