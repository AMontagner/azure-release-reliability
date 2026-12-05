#!/usr/bin/env python3
"""Evaluate deployment evidence and emit Azure DevOps logging commands."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import (  # noqa: E402
    ProbeResult,
    build_provenance,
    evaluate_deployment,
    pipeline_commands,
)


def main(path: str) -> int:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        probes = [ProbeResult(**item) for item in payload["probes"]]
        policy = payload.get("policy", {})
        verdict = evaluate_deployment(
            probes,
            min_success_rate=policy.get("min_success_rate", 1.0),
            max_latency_ms=policy.get("max_latency_ms"),
        )
        provenance = build_provenance(payload, "azure-devops-gate")
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"##vso[task.complete result=Failed;]invalid deployment evidence: {exc}")
        return 2

    for command in pipeline_commands(verdict, provenance.evidence_sha256):
        print(command)
    return 0 if verdict.healthy else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]) if len(sys.argv) == 2 else 2)
