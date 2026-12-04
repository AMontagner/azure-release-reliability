#!/usr/bin/env python3
"""Report deployment evidence compatibility before a release gate."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import assess_compatibility  # noqa: E402


def main(path: str) -> int:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        report = assess_compatibility(payload)
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"compatible": False, "issues": [str(exc)]}))
        return 1

    print(json.dumps(report.as_dict(), indent=2))
    return 0 if report.compatible else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]) if len(sys.argv) == 2 else 2)
