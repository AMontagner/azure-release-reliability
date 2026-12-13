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
        self.assertEqual(payload["decision"]["latency_regression_tolerance_ms"], 0.0)
        self.assertEqual(payload["decision"]["reasons"], [])

    def test_probe_coverage_is_recorded(self):
        stable = DeploymentVerdict(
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
            probe_names=("readiness", "smoke"),
        )
        payload = build_promotion_report(
            "deploy-45",
            "staging",
            "revisions/orders-v6",
            "jkl012",
            stable,
            candidate,
        ).as_dict()
        self.assertEqual(payload["stable"]["probe_names"], ["readiness", "smoke"])
        self.assertEqual(payload["candidate"]["probe_names"], ["readiness", "smoke"])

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

    def test_tolerance_is_recorded_and_allows_jitter(self):
        stable = DeploymentVerdict(True, 1.0, 120.0, ())
        candidate = DeploymentVerdict(True, 1.0, 140.0, ())
        report = build_promotion_report(
            "deploy-44",
            "staging",
            "revisions/orders-v5",
            "ghi789",
            stable,
            candidate,
            latency_regression_tolerance_ms=25,
        )
        self.assertTrue(report.promote)
        self.assertEqual(
            report.as_dict()["decision"]["latency_regression_tolerance_ms"],
            25,
        )

    def test_metadata_must_be_canonical_and_control_free(self):
        verdict = DeploymentVerdict(True, 1.0, 10.0, ())

        with self.assertRaisesRegex(ValueError, "unpadded"):
            build_promotion_report(
                "deploy-46",
                " staging ",
                "revisions/orders-v7",
                "mno345",
                verdict,
                verdict,
            )
        with self.assertRaisesRegex(ValueError, "control-free"):
            build_promotion_report(
                "deploy-47",
                "staging",
                "revisions/orders-v7",
                "mno\\n345",
                verdict,
                verdict,
            )

    def test_metadata_must_be_present(self):
        verdict = DeploymentVerdict(True, 1.0, 10.0, ())
        with self.assertRaises(ValueError):
            build_promotion_report("", "staging", "revision", "sha", verdict, verdict)


if __name__ == "__main__":
    unittest.main()
