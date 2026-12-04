import unittest

from azure_sre_observability import (
    DeploymentVerdict,
    RollbackVerification,
    assess_incident,
)


def _verdict(healthy):
    return DeploymentVerdict(
        healthy=healthy,
        success_rate=1.0 if healthy else 0.5,
        max_latency_ms=200 if healthy else 900,
        reasons=() if healthy else ("database-dependency: status='fail'",),
    )


class IncidentTriageTests(unittest.TestCase):
    def test_healthy_candidate_can_continue_without_incident(self):
        result = assess_incident(_verdict(True))

        self.assertEqual(result.severity, "none")
        self.assertEqual(result.action, "continue serving traffic")
        self.assertTrue(result.recovered)
        self.assertIsNone(result.rollback_verified)

    def test_verified_rollback_reduces_failed_candidate_to_warning(self):
        rollback = RollbackVerification(True, True, True, ())

        result = assess_incident(_verdict(False), rollback)

        self.assertEqual(result.severity, "warning")
        self.assertEqual(
            result.action,
            "monitor rollback and complete incident review",
        )
        self.assertTrue(result.recovered)
        self.assertEqual(result.reasons[-1], "rollback target verified healthy")

    def test_failed_candidate_without_rollback_stays_critical(self):
        result = assess_incident(_verdict(False))

        self.assertEqual(result.severity, "critical")
        self.assertFalse(result.recovered)
        self.assertEqual(
            result.action,
            "keep traffic stopped and execute rollback",
        )

    def test_failed_rollback_keeps_incident_critical(self):
        rollback = RollbackVerification(
            verified=False,
            stable_healthy=True,
            rollback_healthy=False,
            reasons=("rollback target evidence is unhealthy",),
        )

        result = assess_incident(_verdict(False), rollback)

        self.assertEqual(result.severity, "critical")
        self.assertFalse(result.recovered)
        self.assertEqual(
            result.action,
            "keep traffic stopped and investigate rollback target",
        )
        self.assertIn("rollback target evidence is unhealthy", result.reasons)


if __name__ == "__main__":
    unittest.main()
