"""Bounded, regular-file reads and durable atomic writes for release evidence."""

from __future__ import annotations

import json
import os
import stat
import tempfile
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


def _reject_nonstandard_constant(value: str) -> None:
    raise ValueError(f"evidence JSON contains non-standard constant: {value}")


def _sync_parent_directory(parent: Path) -> None:
    """Persist an atomic rename when the host supports directory fsync."""
    if not hasattr(os, "O_DIRECTORY"):
        return
    flags = os.O_RDONLY | os.O_DIRECTORY
    if hasattr(os, "O_CLOEXEC"):
        flags |= os.O_CLOEXEC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(parent, flags)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def read_json(path: str | Path) -> Any:
    """Read strict, bounded JSON from a regular, non-symlinked file."""
    target = Path(path)
    if target.is_symlink():
        raise ValueError("evidence input must not be a symlink")
    _reject_symlinked_parents(target)
    if not stat.S_ISREG(os.lstat(target).st_mode):
        raise ValueError("evidence input must be a regular file")
    flags = os.O_RDONLY
    # Keep a raced path from blocking if it becomes a FIFO before open.
    if hasattr(os, "O_NONBLOCK"):
        flags |= os.O_NONBLOCK
    if hasattr(os, "O_CLOEXEC"):
        flags |= os.O_CLOEXEC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(target, flags)
    try:
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError("evidence input must be a regular file")
        if metadata.st_size > MAX_JSON_BYTES:
            raise ValueError(f"evidence input exceeds {MAX_JSON_BYTES} bytes")
        with os.fdopen(descriptor, "rb") as stream:
            descriptor = -1
            raw = stream.read(MAX_JSON_BYTES + 1)
        if len(raw) > MAX_JSON_BYTES:
            raise ValueError(f"evidence input exceeds {MAX_JSON_BYTES} bytes")
        return json.loads(
            raw,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_nonstandard_constant,
        )
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def write_json(path: str | Path, payload: Any) -> None:
    """Durably atomically write strict, bounded JSON through a safe path."""
    target = Path(path)
    if target.is_symlink():
        raise ValueError("evidence output must not be a symlink")
    _reject_symlinked_parents(target)
    existing_mode = None
    if target.exists():
        if not stat.S_ISREG(os.lstat(target).st_mode):
            raise ValueError("evidence output must be a regular file")
        existing_mode = stat.S_IMODE(os.lstat(target).st_mode)
    serialized = (
        json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n"
    ).encode("utf-8")
    if len(serialized) > MAX_JSON_BYTES:
        raise ValueError(f"evidence output exceeds {MAX_JSON_BYTES} bytes")
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
    )
    try:
        os.fchmod(descriptor, existing_mode if existing_mode is not None else 0o644)
        with os.fdopen(descriptor, "wb") as stream:
            descriptor = -1
            stream.write(serialized)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, target)
        temporary_name = ""
        _sync_parent_directory(target.parent)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        if temporary_name:
            try:
                os.unlink(temporary_name)
            except FileNotFoundError:
                pass
