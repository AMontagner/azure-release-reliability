import json
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest

from scripts.render_timeline import main as render_timeline_main

from azure_sre_observability import (
    DeploymentVerdict,
    IncidentContext,
    TimelineEvent,
    events_from_records,
    render_incident_timeline,
    render_incident_timeline_metrics,
    summarize_timeline,
)


class IncidentTimelineTests(unittest.TestCase):
    def setUp(self):
        self.context = IncidentContext("orders-api", "staging", "deploy-42", "abc123")
        self.verdict = DeploymentVerdict(False, 0.5, 250.0, ("readiness failed",))

    def test_events_are_sorted_and_decision_is_preserved(self):
        events = events_from_records(
            [
                {
                    "occurred_at": "2026-12-04T10:05:00Z",
                    "phase": "rollback",
                    "status": "started",
                    "message": "restore stable revision",
                },
                {
                    "occurred_at": "2026-12-04T10:01:00Z",
                    "phase": "health-gate",
                    "status": "failed",
                    "message": "readiness probe failed",
                },
            ]
        )
        payload = json.loads(
            render_incident_timeline(
                self.context,
                self.verdict,
                events,
                "staging",
            )
        )
        self.assertEqual(payload["events"][0]["phase"], "health-gate")
        self.assertEqual(payload["events"][1]["phase"], "rollback")
        self.assertEqual(payload["decision"], "rollback")
        self.assertEqual(payload["context"]["deployment_id"], "deploy-42")
        self.assertEqual(payload["policy_profile"], "staging")
        self.assertEqual(payload["summary"]["event_count"], 2)
        self.assertEqual(payload["summary"]["failed_event_count"], 1)
        self.assertTrue(payload["summary"]["follow_up_required"])

    def test_render_preserves_probe_coverage(self):
        verdict = DeploymentVerdict(
            True,
            1.0,
            120.0,
            (),
            probe_names=("readiness", "smoke"),
        )
        payload = json.loads(render_incident_timeline(self.context, verdict, []))
        self.assertEqual(payload["probe_names"], ["readiness", "smoke"])

    def test_empty_event_fields_are_rejected(self):
        with self.assertRaises(ValueError):
            events_from_records(
                [{"occurred_at": "", "phase": "deploy", "status": "started", "message": "begin"}]
            )

    def test_event_timestamps_require_timezone_and_iso_format(self):
        record = {
            "occurred_at": "2026-12-04T10:00:00",
            "phase": "deploy",
            "status": "started",
            "message": "begin",
        }
        with self.assertRaisesRegex(ValueError, "must include a timezone"):
            events_from_records([record])

        record["occurred_at"] = "not-a-timestamp"
        with self.assertRaisesRegex(ValueError, "ISO-8601"):
            events_from_records([record])

    def test_event_offsets_are_normalized_before_ordering(self):
        events = events_from_records([
            {
                "occurred_at": "2026-12-04T05:01:00-05:00",
                "phase": "rollback",
                "status": "started",
                "message": "restore stable revision",
            },
            {
                "occurred_at": "2026-12-04T10:00:00Z",
                "phase": "health-gate",
                "status": "failed",
                "message": "readiness probe failed",
            },
        ])
        self.assertEqual("2026-12-04T10:00:00Z", events[0].occurred_at)
        self.assertEqual("2026-12-04T10:01:00Z", events[1].occurred_at)

    def test_timeline_event_constructor_enforces_invariants(self):
        with self.assertRaises(ValueError):
            TimelineEvent("2026-12-04T10:00:00Z", "deploy", "started", "")
        with self.assertRaisesRegex(ValueError, "ISO-8601"):
            TimelineEvent("not-a-timestamp", "deploy", "started", "begin")

        event = TimelineEvent(
            "2026-12-04T05:01:00-05:00", " deploy ", " failed ", " probe failed "
        )
        self.assertEqual("2026-12-04T10:01:00Z", event.occurred_at)
        self.assertEqual("deploy", event.phase)
        self.assertEqual("failed", event.status)
        self.assertEqual("probe failed", event.message)

    def test_non_object_event_records_are_rejected(self):
        with self.assertRaises(ValueError):
            events_from_records(["not-an-event"])

    def test_render_is_deterministic(self):
        event = events_from_records(
            [
                {
                    "occurred_at": "2026-12-04T10:00:00Z",
                    "phase": "deploy",
                    "status": "started",
                    "message": "begin",
                }
            ]
        )
        first = render_incident_timeline(self.context, self.verdict, event)
        second = render_incident_timeline(self.context, self.verdict, event)
        self.assertEqual(first, second)

    def test_non_finite_verdict_values_are_rejected(self):
        verdict = DeploymentVerdict(True, float("nan"), 100.0, ())

        with self.assertRaises(ValueError):
            render_incident_timeline(self.context, verdict, [])

    def test_metrics_summarize_failed_rollback_and_follow_up(self):
        events = events_from_records(
            [
                {
                    "occurred_at": "2026-12-04T10:03:00Z",
                    "phase": "rollback",
                    "status": "started",
                    "message": "restore stable revision",
                },
                {
                    "occurred_at": "2026-12-04T10:01:00Z",
                    "phase": "health-gate",
                    "status": "failed",
                    "message": "readiness probe failed",
                },
            ]
        )
        metrics = render_incident_timeline_metrics(
            self.context,
            self.verdict,
            events,
            labels={"region": "east\n2"},
            policy_profile="staging",
        )

        self.assertIn(
            'azure_incident_timeline_event_count{environment="staging", policy_profile="staging", region="east\\n2", service="orders-api"} 2',
            metrics,
        )
        self.assertIn(
            'azure_incident_timeline_failed_event_count{environment="staging", policy_profile="staging", region="east\\n2", service="orders-api"} 1',
            metrics,
        )
        self.assertIn(
            'azure_incident_timeline_rollback_started{environment="staging", policy_profile="staging", region="east\\n2", service="orders-api"} 1',
            metrics,
        )
        self.assertIn(
            'azure_incident_timeline_rollback_completed{environment="staging", policy_profile="staging", region="east\\n2", service="orders-api"} 0',
            metrics,
        )
        self.assertIn(
            'azure_incident_timeline_rollback_failed{environment="staging", policy_profile="staging", region="east\\n2", service="orders-api"} 0',
            metrics,
        )
        self.assertIn(
            'azure_incident_timeline_follow_up_required{environment="staging", policy_profile="staging", region="east\\n2", service="orders-api"} 1',
            metrics,
        )

    def test_metrics_export_probe_count(self):
        verdict = DeploymentVerdict(
            True,
            1.0,
            120.0,
            (),
            probe_names=("readiness", "smoke"),
        )
        metrics = render_incident_timeline_metrics(self.context, verdict, [])
        self.assertIn(
            'azure_incident_timeline_probe_count{environment="staging", service="orders-api"} 2',
            metrics,
        )

    def test_completed_rollback_clears_follow_up_signal(self):
        context = IncidentContext("orders-api", "staging", "deploy-43", "def456")
        verdict = DeploymentVerdict(True, 1.0, 120.0, ())
        events = events_from_records(
            [
                {
                    "occurred_at": "2026-12-04T10:01:00Z",
                    "phase": "rollback",
                    "status": "completed",
                    "message": "stable revision restored",
                }
            ]
        )
        metrics = render_incident_timeline_metrics(context, verdict, events)

        self.assertIn(
            'azure_incident_timeline_rollback_completed{environment="staging", service="orders-api"} 1',
            metrics,
        )
        self.assertIn(
            'azure_incident_timeline_follow_up_required{environment="staging", service="orders-api"} 0',
            metrics,
        )

    def test_metrics_reject_conflicting_policy_profile_label(self):
        with self.assertRaises(ValueError):
            render_incident_timeline_metrics(
                self.context,
                self.verdict,
                [],
                labels={"policy_profile": "production"},
                policy_profile="staging",
            )

    def test_summary_is_shared_and_deterministic(self):
        events = events_from_records(
            [
                {
                    "occurred_at": "2026-12-04T10:02:00Z",
                    "phase": "rollback",
                    "status": "failed",
                    "message": "fallback unavailable",
                },
                {
                    "occurred_at": "2026-12-04T10:01:00Z",
                    "phase": "health-gate",
                    "status": "error",
                    "message": "probe failed",
                },
            ]
        )
        summary = summarize_timeline(self.verdict, events)
        self.assertEqual(summary.event_count, 2)
        self.assertEqual(summary.failed_event_count, 2)
        self.assertTrue(summary.rollback_started)
        self.assertTrue(summary.rollback_failed)
        self.assertFalse(summary.rollback_completed)
        self.assertTrue(summary.follow_up_required)

    def test_metrics_reject_context_label_conflict(self):
        with self.assertRaises(ValueError):
            render_incident_timeline_metrics(
                self.context,
                self.verdict,
                [],
                labels={"environment": "production"},
            )

    def test_metrics_reject_invalid_label_names(self):
        with self.assertRaisesRegex(ValueError, "invalid Prometheus label name"):
            render_incident_timeline_metrics(
                self.context,
                self.verdict,
                [],
                labels={"region.name": "east"},
            )

    def test_metrics_reject_duplicate_label_names_after_conversion(self):
        with self.assertRaisesRegex(ValueError, "duplicate Prometheus label"):
            render_incident_timeline_metrics(
                self.context,
                self.verdict,
                [],
                labels={True: "boolean", "True": "text"},
            )

    def test_cli_applies_named_policy_profile(self):
        output = StringIO()
        with redirect_stdout(output):
            status = render_timeline_main(
                "examples/profiled-deployment-evidence.json",
                "examples/incident-context.json",
                "examples/incident-timeline-events.json",
                "staging",
            )

        self.assertEqual(status, 0)
        self.assertIn('"healthy": true', output.getvalue())

    def test_cli_rejects_policy_drift(self):
        evidence = json.loads(Path("examples/deployment-evidence.json").read_text())
        evidence["policy"] = {"min_success_rate": 0.5, "max_latency_ms": 900}
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json") as evidence_file:
            json.dump(evidence, evidence_file)
            evidence_file.flush()
            output = StringIO()
            with redirect_stdout(output):
                status = render_timeline_main(
                    evidence_file.name,
                    "examples/incident-context.json",
                    "examples/incident-timeline-events.json",
                    "staging",
                )

        self.assertEqual(status, 2)
        self.assertIn("policy drift", output.getvalue())


if __name__ == "__main__":
    unittest.main()
