#!/usr/bin/env python3
"""Render deployment health-gate metrics in Prometheus text format."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import (  # noqa: E402
    ProbeResult,
    available_profiles,
    check_policy_drift,
    evaluate_deployment,
    get_policy_profile,
    render_prometheus_metrics,
    validate_evidence,
)
from azure_sre_observability.safe_io import read_json  # noqa: E402


_PROMETHEUS_LABEL_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")


def _labels(values: list[str]) -> dict[str, str]:
    labels: dict[str, str] = {}
    for value in values:
        key, separator, label_value = value.partition("=")
        key = key.strip()
        if not separator or not key or not _PROMETHEUS_LABEL_NAME.fullmatch(key):
            raise ValueError(f"label must use a valid Prometheus KEY=VALUE format: {value!r}")
        if key in labels:
            raise ValueError(f"duplicate Prometheus label: {key!r}")
        labels[key] = label_value
    return labels


def main(path: str, profile: str | None = None, label_values: list[str] | None = None) -> int:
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
        labels = _labels(label_values or [])
        print(
            render_prometheus_metrics(
                verdict,
                labels=labels,
                policy_profile=selected_profile,
                policy_min_success_rate=min_success_rate,
                policy_max_latency_ms=max_latency_ms,
            ),
            end="",
        )
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"metrics": False, "error": str(exc)}))
        return 2
    return 0


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", help="deployment evidence JSON file")
    parser.add_argument(
        "--profile",
        choices=available_profiles(),
        help="override the evidence policy profile",
    )
    parser.add_argument(
        "--label",
        action="append",
        default=[],
        help="metric label in KEY=VALUE format; repeatable",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args(sys.argv[1:])
    raise SystemExit(main(args.path, args.profile, args.label))

