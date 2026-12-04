import json
import unittest

from azure_sre_observability import (
    IncidentContext,
    ProbeResult,
    evaluate_deployment,
    render_incident_handoff,
)


class IncidentHandoffTests(unittest.TestCase):
    def test_healthy_decision_is_continue(self):
        verdict = evaluate_deployment([ProbeResult("ready", "pass", 50, 100)])
        payload = json.loads(
            render_incident_handoff(
                IncidentContext("orders-api", "staging", "deploy-7", "abc123"),
                verdict,
            )
        )
        self.assertEqual(payload["decision"], "continue")
        self.assertEqual(payload["deployment_id"], "deploy-7")
        self.assertEqual(payload["reasons"], [])

    def test_failed_probe_is_rollback_with_reason(self):
        verdict = evaluate_deployment(
            [ProbeResult("ready", "fail", 20, 100, "HTTP 503")]
        )
        payload = json.loads(
            render_incident_handoff(
                IncidentContext("orders-api", "staging", "deploy-8", "def456"),
                verdict,
            )
        )
        self.assertEqual(payload["decision"], "rollback")
        self.assertFalse(payload["healthy"])
        self.assertIn("ready", payload["reasons"][0])


if __name__ == "__main__":
    unittest.main()
