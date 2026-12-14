import unittest

from azure_sre_observability.health import ProbeResult, evaluate_deployment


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

    def test_probe_names_are_trimmed_and_canonical(self):
        verdict = evaluate_deployment(
            [ProbeResult("  readiness  ", "pass", 80, 250)]
        )
        self.assertEqual(verdict.probe_names, ("readiness",))

        with self.assertRaisesRegex(ValueError, "probe names must be unique"):
            evaluate_deployment(
                [
                    ProbeResult("readiness", "pass", 80, 250),
                    ProbeResult(" readiness ", "pass", 90, 250),
                ]
            )

    def test_blank_probe_names_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "probe names must be non-empty"):
            evaluate_deployment([ProbeResult("  ", "pass", 80, 250)])

    def test_blank_probe_statuses_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "probe statuses must be non-empty"):
            evaluate_deployment([ProbeResult("readiness", "  ", 80, 250)])

    def test_nonnumeric_probe_measurements_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "must be numeric"):
            evaluate_deployment([ProbeResult("smoke", "pass", "slow", 100)])

    def test_extremely_large_probe_latency_is_unhealthy(self):
        verdict = evaluate_deployment(
            [ProbeResult("smoke", "pass", 10**1000, 100)]
        )
        self.assertFalse(verdict.healthy)
        self.assertIn("latency_ms=", verdict.reasons[0])

    def test_non_finite_probe_latency_is_unhealthy(self):
        verdict = evaluate_deployment(
            [ProbeResult("smoke", "pass", float("inf"), float("inf"))]
        )
        self.assertFalse(verdict.healthy)
        self.assertIn("latency_ms=inf", verdict.reasons[0])

    def test_non_finite_latency_budget_is_rejected(self):
        with self.assertRaisesRegex(
            ValueError, "max_latency_ms must be a finite non-negative number"
        ):
            evaluate_deployment(
                [ProbeResult("smoke", "pass", 20, 100)],
                max_latency_ms=float("inf"),
            )

    def test_negative_latency_budget_is_rejected(self):
        with self.assertRaisesRegex(
            ValueError, "max_latency_ms must be a finite non-negative number"
        ):
            evaluate_deployment(
                [ProbeResult("smoke", "pass", 20, 100)],
                max_latency_ms=-1,
            )

    def test_malformed_probe_records_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "ProbeResult instances"):
            evaluate_deployment([{"name": "ready", "status": "pass"}])

    def test_empty_evidence_is_invalid(self):
        with self.assertRaises(ValueError):
            evaluate_deployment([])

    def test_invalid_policy_is_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_deployment([ProbeResult("x", "pass", 1, 2)], min_success_rate=1.1)

    def test_non_finite_success_rate_policy_is_rejected(self):
        for threshold in (float("nan"), float("inf"), float("-inf")):
            with self.assertRaisesRegex(ValueError, "finite number"):
                evaluate_deployment(
                    [ProbeResult("x", "pass", 1, 2)],
                    min_success_rate=threshold,
                )


if __name__ == "__main__":
    unittest.main()
