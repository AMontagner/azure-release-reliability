#!/usr/bin/env python3
"""Evaluate a deployment evidence JSON file and return a release-gate exit code."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Allow running this script directly from a clean checkout without installation.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import (  # noqa: E402
    ProbeResult,
    available_profiles,
    check_policy_drift,
    evaluate_deployment,
    get_policy_profile,
    validate_evidence,
)
from azure_sre_observability.safe_io import read_json  # noqa: E402


def main(path: str, profile: str | None = None) -> int:
    try:
        payload = read_json(path)
        validate_evidence(payload)
        policy = payload.get("policy", {})
        selected_profile = profile or policy.get("profile")
        profile_policy = (
            get_policy_profile(selected_profile) if selected_profile else None
        )
        if selected_profile:
            drift = check_policy_drift(payload, selected_profile)
            if not drift.safe:
                raise ValueError("policy drift: " + "; ".join(drift.reasons))
        probes = [ProbeResult(**item) for item in payload["probes"]]
        min_success_rate = policy.get(
            "min_success_rate",
            profile_policy.min_success_rate if profile_policy else 1.0,
        )
        max_latency_ms = policy.get(
            "max_latency_ms",
            profile_policy.max_latency_ms if profile_policy else None,
        )
        verdict = evaluate_deployment(
            probes,
            min_success_rate=min_success_rate,
            max_latency_ms=max_latency_ms,
        )
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"healthy": False, "error": str(exc)}))
        return 2

    effective_policy = {
        "min_success_rate": min_success_rate,
        "max_latency_ms": max_latency_ms,
    }
    if selected_profile:
        effective_policy["profile"] = selected_profile
    print(json.dumps({
        "healthy": verdict.healthy,
        "success_rate": round(verdict.success_rate, 3),
        "max_latency_ms": verdict.max_latency_ms,
        "policy": effective_policy,
        "reasons": list(verdict.reasons),
    }, indent=2))
    return 0 if verdict.healthy else 1


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", help="deployment evidence JSON file")
    parser.add_argument(
        "--profile",
        choices=available_profiles(),
        help="override the evidence policy profile",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args(sys.argv[1:])
    raise SystemExit(main(args.path, args.profile))

