import unittest

from azure_release_observability.health import ProbeResult, evaluate_deployment


class DeploymentHealthTests(unittest.TestCase):
    def test_all_probes_healthy(self):
        verdict = evaluate_deployment(
            [
                ProbeResult("readiness", "pass", 80, 250),
                ProbeResult("dependency", "ok", 120, 300),
            ],
            min_success_rate=1.0,
            max_latency_ms=300,
        )
        self.assertTrue(verdict.healthy)
        self.assertEqual(verdict.success_rate, 1.0)
        self.assertEqual(verdict.reasons, ())

    def test_failed_probe_recommends_rollback(self):
        verdict = evaluate_deployment(
            [
                ProbeResult("readiness", "pass", 80, 250),
                ProbeResult("database", "fail", 20, 300, "connection refused"),
            ],
            min_success_rate=1.0,
        )
        self.assertFalse(verdict.healthy)
        self.assertEqual(verdict.success_rate, 0.5)
        self.assertIn("database", verdict.reasons[0])

    def test_latency_budget_is_enforced(self):
        verdict = evaluate_deployment(
            [ProbeResult("smoke", "pass", 900, 1000)],
            max_latency_ms=500,
        )
        self.assertFalse(verdict.healthy)
        self.assertIn("exceeds budget", verdict.reasons[0])

    def test_duplicate_probe_names_are_rejected(self):
        probes = [
            ProbeResult("readiness", "pass", 80, 250),
            ProbeResult("readiness", "pass", 90, 250),
        ]
        with self.assertRaisesRegex(ValueError, "probe names must be unique"):
            evaluate_deployment(probes)

    def test_empty_evidence_is_invalid(self):
        with self.assertRaises(ValueError):
            evaluate_deployment([])

    def test_invalid_policy_is_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_deployment([ProbeResult("x", "pass", 1, 2)], min_success_rate=1.1)


if __name__ == "__main__":
    unittest.main()
