"""Bounded, regular-file reads for release evidence inputs."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path
from typing import Any


def _reject_symlinked_parents(target: Path) -> None:
    parent = target.parent
    while parent != parent.parent:
        if parent.is_symlink():
            raise ValueError("evidence input parent must not be a symlink")
        parent = parent.parent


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
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise ValueError("evidence input must be a regular file")
        with os.fdopen(descriptor, "r", encoding="utf-8") as stream:
            descriptor = -1
            return json.load(stream)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
