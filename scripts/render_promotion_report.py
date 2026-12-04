#!/usr/bin/env python3
"""Render a JSON promotion report from stable and candidate evidence."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import (  # noqa: E402
    ProbeResult,
    build_promotion_report,
    evaluate_deployment,
)


def load_verdict(path: str):
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    probes = [ProbeResult(**item) for item in payload["probes"]]
    policy = payload.get("policy", {})
    return evaluate_deployment(
        probes,
        min_success_rate=policy.get("min_success_rate", 1.0),
        max_latency_ms=policy.get("max_latency_ms"),
    )


def main(stable_path: str, candidate_path: str, metadata_path: str) -> int:
    try:
        metadata = json.loads(Path(metadata_path).read_text(encoding="utf-8"))
        report = build_promotion_report(
            deployment_id=metadata["deployment_id"],
            environment=metadata["environment"],
            candidate_revision=metadata["candidate_revision"],
            commit_sha=metadata["commit_sha"],
            stable=load_verdict(stable_path),
            candidate=load_verdict(candidate_path),
        )
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"promote": False, "error": str(exc)}))
        return 2

    print(json.dumps(report.as_dict(), indent=2))
    return 0 if report.promote else 1


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]) if len(sys.argv) == 4 else 2)
