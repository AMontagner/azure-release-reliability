#!/usr/bin/env python3
"""Render SLO burn-rate metrics for deployment evidence."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import (  # noqa: E402
    ProbeResult,
    assess_burn_rate,
    available_profiles,
    check_policy_drift,
    evaluate_deployment,
    get_policy_profile,
    render_slo_metrics,
    validate_evidence,
)
from azure_sre_observability.safe_io import read_json  # noqa: E402


def _labels(values: list[str]) -> dict[str, str]:
    labels: dict[str, str] = {}
    for value in values:
        key, separator, label_value = value.partition("=")
        key = key.strip()
        if not separator or not key:
            raise ValueError(f"label must use KEY=VALUE format: {value!r}")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*\Z", key):
            raise ValueError(f"label name is not a Prometheus identifier: {key!r}")
        if key in labels:
            raise ValueError(f"duplicate metric label: {key}")
        labels[key] = label_value
    return labels


def main(
    path: str,
    profile: str | None = None,
    label_values: list[str] | None = None,
    warning_burn_rate: float = 2.0,
    critical_burn_rate: float = 14.0,
) -> int:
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
        target = policy.get(
            "min_success_rate",
            profile_policy.min_success_rate if profile_policy else 1.0,
        )
        verdict = evaluate_deployment(
            probes,
            min_success_rate=target,
            max_latency_ms=policy.get(
                "max_latency_ms",
                profile_policy.max_latency_ms if profile_policy else None,
            ),
        )
        assessment = assess_burn_rate(
            verdict,
            target_success_rate=target,
            warning_burn_rate=warning_burn_rate,
            critical_burn_rate=critical_burn_rate,
        )
        print(
            render_slo_metrics(
                assessment,
                labels=_labels(label_values or []),
                policy_profile=selected_profile,
            ),
            end="",
        )
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"metrics": False, "error": str(exc)}))
        return 2
    return 1 if assessment.severity == "critical" else 0


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", help="deployment evidence JSON file")
    parser.add_argument(
        "--profile", choices=available_profiles(), help="override the evidence policy profile"
    )
    parser.add_argument(
        "--warning-burn-rate", type=float, default=2.0, help="warning burn-rate threshold"
    )
    parser.add_argument(
        "--critical-burn-rate", type=float, default=14.0, help="critical burn-rate threshold"
    )
    parser.add_argument(
        "--label", action="append", default=[], help="metric label in KEY=VALUE format; repeatable"
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args(sys.argv[1:])
    raise SystemExit(
        main(
            args.path,
            args.profile,
            args.label,
            args.warning_burn_rate,
            args.critical_burn_rate,
        )
    )


