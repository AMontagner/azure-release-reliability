#!/usr/bin/env python3
"""Classify deployment evidence for incident response."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import (  # noqa: E402
    ProbeResult,
    assess_incident,
    available_profiles,
    evaluate_deployment,
    get_policy_profile,
    validate_evidence,
    verify_rollback,
)


def _verdict(path: str, profile: str | None):
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    validate_evidence(payload)
    policy = payload.get("policy", {})
    selected_profile = profile or policy.get("profile")
    profile_policy = (
        get_policy_profile(selected_profile) if selected_profile else None
    )
    probes = [ProbeResult(**item) for item in payload["probes"]]
    return evaluate_deployment(
        probes,
        min_success_rate=policy.get(
            "min_success_rate",
            profile_policy.min_success_rate if profile_policy else 1.0,
        ),
        max_latency_ms=policy.get(
            "max_latency_ms",
            profile_policy.max_latency_ms if profile_policy else None,
        ),
    )


def main(
    candidate_path: str,
    rollback_path: str | None = None,
    profile: str | None = None,
    stable_path: str | None = None,
) -> int:
    """Print a triage assessment and return 1 only for critical incidents."""
    try:
        candidate = _verdict(candidate_path, profile)
        rollback = None
        if rollback_path:
            if not stable_path:
                raise ValueError("stable evidence is required with rollback evidence")
            stable = _verdict(stable_path, profile)
            rollback_verdict = _verdict(rollback_path, profile)
            rollback = verify_rollback(stable, rollback_verdict)
        result = assess_incident(candidate, rollback)
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"severity": "invalid", "error": str(exc)}))
        return 2

    print(json.dumps(result.as_dict(), indent=2))
    return 1 if result.severity == "critical" else 0


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate_path", help="candidate deployment evidence JSON")
    parser.add_argument(
        "rollback_path",
        nargs="?",
        help="optional post-rollback evidence JSON",
    )
    parser.add_argument(
        "--profile",
        choices=available_profiles(),
        help="override evidence policy profiles",
    )
    parser.add_argument(
        "--stable-path",
        help="known-good stable evidence used to verify the rollback target",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args(sys.argv[1:])
    raise SystemExit(
        main(args.candidate_path, args.rollback_path, args.profile, args.stable_path)
    )
