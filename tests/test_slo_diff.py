import unittest

from azure_sre_observability import DeploymentVerdict, diff_verdicts


class SloDiffTests(unittest.TestCase):
    def test_improvement_has_positive_latency_signal(self):
        baseline = DeploymentVerdict(True, 0.99, 220.0, ())
        candidate = DeploymentVerdict(True, 1.0, 180.0, ())
        diff = diff_verdicts(baseline, candidate)
        self.assertFalse(diff.regressed)
        self.assertAlmostEqual(diff.success_rate_delta, 0.01)
        self.assertEqual(diff.max_latency_delta_ms, -40.0)
        self.assertEqual(diff.reasons, ())
        self.assertEqual(diff.as_dict()["baseline_probe_names"], [])
        self.assertEqual(diff.as_dict()["candidate_probe_names"], [])

    def test_unhealthy_candidate_is_a_regression(self):
        baseline = DeploymentVerdict(True, 1.0, 120.0, ())
        candidate = DeploymentVerdict(False, 0.5, 250.0, ("readiness failed",))
        diff = diff_verdicts(baseline, candidate)
        self.assertTrue(diff.regressed)
        self.assertIn("candidate is unhealthy", diff.reasons)
        self.assertIn("success_rate_delta=-0.500 indicates a regression", diff.reasons)
        self.assertIn("max_latency_delta_ms=130 indicates a regression", diff.reasons)

    def test_probe_coverage_change_is_a_regression(self):
        baseline = DeploymentVerdict(
            True,
            1.0,
            120.0,
            (),
            probe_names=("readiness", "smoke"),
        )
        candidate = DeploymentVerdict(
            True,
            1.0,
            100.0,
            (),
            probe_names=("readiness",),
        )
        diff = diff_verdicts(baseline, candidate)
        self.assertTrue(diff.regressed)
        self.assertEqual(diff.reasons, ("probe coverage changed: missing=smoke",))
        self.assertEqual(
            diff.as_dict()["baseline_probe_names"],
            ["readiness", "smoke"],
        )
        self.assertEqual(diff.as_dict()["candidate_probe_names"], ["readiness"])

    def test_equal_verdicts_are_not_a_regression(self):
        verdict = DeploymentVerdict(True, 1.0, 100.0, ())
        diff = diff_verdicts(verdict, verdict)
        self.assertFalse(diff.regressed)
        self.assertEqual(diff.success_rate_delta, 0.0)
        self.assertEqual(diff.max_latency_delta_ms, 0.0)


if __name__ == "__main__":
    unittest.main()
