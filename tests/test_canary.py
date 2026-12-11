import unittest

from azure_sre_observability import (
    ProbeResult,
    compare_canary,
    evaluate_deployment,
)


class CanaryComparisonTests(unittest.TestCase):
    def test_healthy_candidate_with_lower_latency_can_promote(self):
        stable = evaluate_deployment([ProbeResult("ready", "pass", 120, 250)])
        candidate = evaluate_deployment([ProbeResult("ready", "pass", 80, 250)])
        decision = compare_canary(stable, candidate)
        self.assertTrue(decision.promote)
        self.assertEqual(decision.reasons, ())

    def test_unhealthy_candidate_is_held(self):
        stable = evaluate_deployment([ProbeResult("ready", "pass", 120, 250)])
        candidate = evaluate_deployment([ProbeResult("ready", "fail", 20, 250)])
        decision = compare_canary(stable, candidate)
        self.assertFalse(decision.promote)
        self.assertIn("unhealthy", decision.reasons[0])

    def test_probe_coverage_change_is_held(self):
        stable = evaluate_deployment(
            [
                ProbeResult("readiness", "pass", 120, 250),
                ProbeResult("smoke", "pass", 210, 500),
            ]
        )
        candidate = evaluate_deployment([ProbeResult("readiness", "pass", 80, 250)])
        decision = compare_canary(stable, candidate)
        self.assertFalse(decision.promote)
        self.assertTrue(
            any("probe coverage changed" in reason for reason in decision.reasons)
        )
        self.assertIn("missing=smoke", decision.reasons[0])

    def test_latency_regression_is_held(self):
        stable = evaluate_deployment([ProbeResult("ready", "pass", 120, 250)])
        candidate = evaluate_deployment([ProbeResult("ready", "pass", 180, 250)])
        decision = compare_canary(stable, candidate)
        self.assertFalse(decision.promote)
        self.assertIn("exceeds stable", decision.reasons[0])


if __name__ == "__main__":
    unittest.main()
