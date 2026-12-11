"""Deterministic identity for release-review artifacts."""

from __future__ import annotations

import hashlib
import json
import unicodedata
from collections.abc import Mapping
from typing import Any

MAX_CONTEXT_FIELD_BYTES = 256

CONTEXT_FIELDS = (
    "artifact",
    "checksum_manifest",
    "commit",
    "event",
    "ref",
    "repository",
    "retention_days",
    "run_attempt",
    "run_id",
    "workflow",
)


def build_review_key(context: Mapping[str, Any]) -> str:
    """Hash review provenance fields so reruns share a stable correlation key."""
    missing = [
        field
        for field in CONTEXT_FIELDS
        if not isinstance(context.get(field), str) or not context[field].strip()
    ]
    if missing:
        raise ValueError("review context fields must be non-empty: " + ", ".join(missing))
    padded = [
        field for field in CONTEXT_FIELDS if context[field] != context[field].strip()
    ]
    if padded:
        raise ValueError(
            "review context fields must not be padded: " + ", ".join(padded)
        )
    controls = [
        field
        for field in CONTEXT_FIELDS
        if any(ord(char) < 32 or ord(char) == 127 for char in context[field])
    ]
    if controls:
        raise ValueError(
            "review context fields must not contain control characters: "
            + ", ".join(controls)
        )
    non_nfc = [
        field
        for field in CONTEXT_FIELDS
        if unicodedata.normalize("NFC", context[field]) != context[field]
    ]
    if non_nfc:
        raise ValueError(
            "review context fields must use NFC Unicode normalization: "
            + ", ".join(non_nfc)
        )
    format_chars = [
        field
        for field in CONTEXT_FIELDS
        if any(unicodedata.category(char) == "Cf" for char in context[field])
    ]
    if format_chars:
        raise ValueError(
            "review context fields must not contain Unicode format characters: "
            + ", ".join(format_chars)
        )
    oversized = [
        field
        for field in CONTEXT_FIELDS
        if len(context[field].encode("utf-8")) > MAX_CONTEXT_FIELD_BYTES
    ]
    if oversized:
        raise ValueError(
            "review context fields must not exceed "
            + str(MAX_CONTEXT_FIELD_BYTES)
            + " UTF-8 bytes: "
            + ", ".join(oversized)
        )
    canonical = {field: context[field] for field in CONTEXT_FIELDS}
    payload = json.dumps(
        canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


