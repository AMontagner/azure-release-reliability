import unittest

from azure_sre_observability import (
    DeploymentVerdict,
    build_promotion_report,
)


class PromotionReportTests(unittest.TestCase):
    def test_healthy_candidate_is_promotable(self):
        stable = DeploymentVerdict(True, 1.0, 120.0, ())
        candidate = DeploymentVerdict(True, 1.0, 100.0, ())
        report = build_promotion_report(
            "deploy-42",
            "staging",
            "revisions/orders-v3",
            "abc123",
            stable,
            candidate,
        )
        self.assertTrue(report.promote)
        self.assertFalse(report.rollback_recommended)
        payload = report.as_dict()
        self.assertEqual(payload["deployment"]["id"], "deploy-42")
        self.assertEqual(payload["candidate"]["max_latency_ms"], 100.0)
        self.assertEqual(payload["decision"]["reasons"], [])

    def test_regression_recommends_rollback(self):
        stable = DeploymentVerdict(True, 1.0, 120.0, ())
        candidate = DeploymentVerdict(False, 0.5, 250.0, ("readiness failed",))
        report = build_promotion_report(
            "deploy-43",
            "staging",
            "revisions/orders-v4",
            "def456",
            stable,
            candidate,
        )
        self.assertFalse(report.promote)
        self.assertTrue(report.rollback_recommended)
        self.assertIn("candidate is unhealthy", report.reasons)
        self.assertIn("candidate max_latency_ms=250 exceeds stable=120", report.reasons)

    def test_metadata_must_be_present(self):
        verdict = DeploymentVerdict(True, 1.0, 10.0, ())
        with self.assertRaises(ValueError):
            build_promotion_report("", "staging", "revision", "sha", verdict, verdict)


if __name__ == "__main__":
    unittest.main()
