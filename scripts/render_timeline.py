#!/usr/bin/env python3
"""Render deployment evidence and event records as an incident timeline."""

from __future__ import annotations

import json
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from azure_sre_observability import (  # noqa: E402
    IncidentContext,
    ProbeResult,
    events_from_records,
    evaluate_deployment,
    render_incident_timeline,
    render_incident_timeline_metrics,
)


def main(
    evidence_path: str,
    context_path: str,
    events_path: str,
    output_format: str = "json",
    label_values: list[str] | None = None,
) -> int:
    try:
        evidence = json.loads(Path(evidence_path).read_text(encoding="utf-8"))
        context = IncidentContext(
            **json.loads(Path(context_path).read_text(encoding="utf-8"))
        )
        records = json.loads(Path(events_path).read_text(encoding="utf-8"))
        probes = [ProbeResult(**item) for item in evidence["probes"]]
        policy = evidence.get("policy", {})
        verdict = evaluate_deployment(
            probes,
            min_success_rate=policy.get("min_success_rate", 1.0),
            max_latency_ms=policy.get("max_latency_ms"),
        )
        events = events_from_records(records)
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"healthy": False, "error": str(exc)}))
        return 2

    if output_format == "prometheus":
        try:
            labels = {}
            for value in label_values or []:
                key, separator, label_value = value.partition("=")
                if not separator or not key.strip():
                    raise ValueError(f"label must use KEY=VALUE format: {value!r}")
                labels[key.strip()] = label_value
            output = render_incident_timeline_metrics(
                context,
                verdict,
                events,
                labels=labels,
            )
        except ValueError as exc:
            print(json.dumps({"healthy": False, "error": str(exc)}))
            return 2
    else:
        output = render_incident_timeline(context, verdict, events)
    print(output, end="")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_path")
    parser.add_argument("context_path")
    parser.add_argument("events_path")
    parser.add_argument(
        "--format",
        choices=("json", "prometheus"),
        default="json",
        dest="output_format",
    )
    parser.add_argument("--label", action="append", default=[])
    args = parser.parse_args()
    raise SystemExit(
        main(
            args.evidence_path,
            args.context_path,
            args.events_path,
            args.output_format,
            args.label,
        )
    )
