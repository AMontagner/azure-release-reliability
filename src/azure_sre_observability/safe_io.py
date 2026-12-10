"""Bounded, regular-file reads for release evidence inputs."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path
from typing import Any


MAX_JSON_BYTES = 1_048_576


def _reject_symlinked_parents(target: Path) -> None:
    parent = target.parent
    while parent != parent.parent:
        if parent.is_symlink():
            raise ValueError("evidence input parent must not be a symlink")
        parent = parent.parent


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"evidence JSON contains duplicate key: {key}")
        result[key] = value
    return result


def read_json(path: str | Path) -> Any:
    """Read JSON only from a regular, non-symlinked evidence file."""
    target = Path(path)
    if target.is_symlink():
        raise ValueError("evidence input must not be a symlink")
    _reject_symlinked_parents(target)
    if not stat.S_ISREG(os.lstat(target).st_mode):
        raise ValueError("evidence input must be a regular file")
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(target, flags)
    try:
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError("evidence input must be a regular file")
        if metadata.st_size > MAX_JSON_BYTES:
            raise ValueError(f"evidence input exceeds {MAX_JSON_BYTES} bytes")
        with os.fdopen(descriptor, "r", encoding="utf-8") as stream:
            descriptor = -1
            return json.load(stream, object_pairs_hook=_reject_duplicate_keys)
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def write_json(path: str | Path, payload: Any) -> None:
    """Write JSON only through a regular, non-symlinked output path."""
    target = Path(path)
    if target.is_symlink():
        raise ValueError("evidence output must not be a symlink")
    _reject_symlinked_parents(target)
    if target.exists() and not stat.S_ISREG(os.lstat(target).st_mode):
        raise ValueError("evidence output must be a regular file")
    target.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(target, flags, 0o644)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            descriptor = -1
            json.dump(payload, stream, indent=2, sort_keys=True)
            stream.write("\n")
    finally:
        if descriptor >= 0:
            os.close(descriptor)
