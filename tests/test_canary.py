import unittest

from azure_sre_observability import (
    DeploymentVerdict,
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

    def test_duplicate_candidate_probe_names_are_held(self):
        stable = DeploymentVerdict(
            True,
            1.0,
            120.0,
            (),
            probe_names=("readiness",),
        )
        candidate = DeploymentVerdict(
            True,
            1.0,
            80.0,
            (),
            probe_names=("readiness", "readiness"),
        )
        decision = compare_canary(stable, candidate)
        self.assertFalse(decision.promote)
        self.assertEqual(
            decision.reasons,
            ("probe coverage changed: unexpected=readiness",),
        )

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

    def test_one_sided_probe_coverage_is_held(self):
        stable = DeploymentVerdict(
            True,
            1.0,
            120.0,
            (),
            probe_names=("readiness",),
        )
        candidate = DeploymentVerdict(True, 1.0, 80.0, ())
        decision = compare_canary(stable, candidate)
        self.assertFalse(decision.promote)
        self.assertEqual(decision.reasons, ("probe coverage changed: missing=readiness",))

    def test_latency_regression_is_held(self):
        stable = evaluate_deployment([ProbeResult("ready", "pass", 120, 250)])
        candidate = evaluate_deployment([ProbeResult("ready", "pass", 180, 250)])
        decision = compare_canary(stable, candidate)
        self.assertFalse(decision.promote)
        self.assertIn("exceeds stable", decision.reasons[0])

    def test_latency_tolerance_allows_small_jitter(self):
        stable = evaluate_deployment([ProbeResult("ready", "pass", 120, 250)])
        candidate = evaluate_deployment([ProbeResult("ready", "pass", 140, 250)])
        decision = compare_canary(
            stable,
            candidate,
            latency_regression_tolerance_ms=25,
        )
        self.assertTrue(decision.promote)

    def test_negative_latency_tolerance_is_rejected(self):
        stable = evaluate_deployment([ProbeResult("ready", "pass", 120, 250)])
        candidate = evaluate_deployment([ProbeResult("ready", "pass", 120, 250)])
        with self.assertRaisesRegex(ValueError, "tolerance must be non-negative"):
            compare_canary(stable, candidate, latency_regression_tolerance_ms=-1)

    def test_non_finite_latency_tolerance_is_rejected(self):
        stable = evaluate_deployment([ProbeResult("ready", "pass", 120, 250)])
        candidate = evaluate_deployment([ProbeResult("ready", "pass", 120, 250)])
        for invalid in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(invalid=invalid):
                with self.assertRaisesRegex(ValueError, "tolerance must be a finite number"):
                    compare_canary(
                        stable,
                        candidate,
                        latency_regression_tolerance_ms=invalid,
                    )

    def test_boolean_latency_tolerance_is_rejected(self):
        stable = evaluate_deployment([ProbeResult("ready", "pass", 120, 250)])
        candidate = evaluate_deployment([ProbeResult("ready", "pass", 120, 250)])
        with self.assertRaisesRegex(ValueError, "tolerance must be a finite number"):
            compare_canary(
                stable,
                candidate,
                latency_regression_tolerance_ms=True,
            )


if __name__ == "__main__":
    unittest.main()
