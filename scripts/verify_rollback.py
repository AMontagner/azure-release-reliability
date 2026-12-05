#!/usr/bin/env python3
"""Verify that a rollback target restores healthy deployment evidence."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import (  # noqa: E402
    ProbeResult,
    available_profiles,
    check_policy_drift,
    evaluate_deployment,
    get_policy_profile,
    render_rollback_metrics,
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
    if selected_profile:
        drift = check_policy_drift(payload, selected_profile)
        if not drift.safe:
            raise ValueError("policy drift: " + "; ".join(drift.reasons))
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
    ), selected_profile


def main(
    stable_path: str,
    rollback_path: str,
    profile: str | None = None,
    output_format: str = "json",
    label_values: list[str] | None = None,
) -> int:
    try:
        stable, stable_profile = _verdict(stable_path, profile)
        rollback, rollback_profile = _verdict(rollback_path, profile)
        if stable_profile != rollback_profile:
            raise ValueError(
                "rollback evidence profiles differ: "
                f"{stable_profile or 'none'} vs {rollback_profile or 'none'}"
            )
        result = verify_rollback(stable, rollback)
        if output_format == "prometheus":
            labels = {}
            for value in label_values or []:
                key, separator, label_value = value.partition("=")
                if not separator or not key.strip():
                    raise ValueError(f"label must use KEY=VALUE format: {value!r}")
                labels[key.strip()] = label_value
            print(
                render_rollback_metrics(
                    result,
                    labels=labels,
                    policy_profile=stable_profile,
                ),
                end="",
            )
        else:
            output = result.as_dict()
            if stable_profile:
                output["policy_profile"] = stable_profile
            print(json.dumps(output, indent=2))
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"verified": False, "error": str(exc)}))
        return 2
    return 0 if result.verified else 1


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stable_path", help="known-good stable evidence JSON")
    parser.add_argument("rollback_path", help="post-rollback evidence JSON")
    parser.add_argument(
        "--profile",
        choices=available_profiles(),
        help="override evidence policy profiles",
    )
    parser.add_argument(
        "--format",
        choices=("json", "prometheus"),
        default="json",
        dest="output_format",
        help="output format for the verification result",
    )
    parser.add_argument(
        "--label",
        action="append",
        default=[],
        help="Prometheus label in KEY=VALUE format; repeatable",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args(sys.argv[1:])
    raise SystemExit(
        main(
            args.stable_path,
            args.rollback_path,
            args.profile,
            args.output_format,
            args.label,
        )
    )
