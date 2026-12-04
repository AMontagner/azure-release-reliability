import json
import unittest

from azure_sre_observability import (
    DeploymentVerdict,
    IncidentContext,
    events_from_records,
    render_incident_timeline,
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
        payload = json.loads(render_incident_timeline(self.context, self.verdict, events))
        self.assertEqual(payload["events"][0]["phase"], "health-gate")
        self.assertEqual(payload["events"][1]["phase"], "rollback")
        self.assertEqual(payload["decision"], "rollback")
        self.assertEqual(payload["context"]["deployment_id"], "deploy-42")

    def test_empty_event_fields_are_rejected(self):
        with self.assertRaises(ValueError):
            events_from_records(
                [{"occurred_at": "", "phase": "deploy", "status": "started", "message": "begin"}]
            )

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


if __name__ == "__main__":
    unittest.main()
