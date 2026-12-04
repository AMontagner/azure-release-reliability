import unittest

from azure_sre_observability import DeploymentVerdict, verify_rollback


def _verdict(healthy):
    return DeploymentVerdict(
        healthy=healthy,
        success_rate=1.0 if healthy else 0.5,
        max_latency_ms=200 if healthy else 900,
        reasons=() if healthy else ("probe failed",),
    )


class RollbackVerificationTests(unittest.TestCase):
    def test_healthy_baseline_and_target_are_verified(self):
        result = verify_rollback(_verdict(True), _verdict(True))

        self.assertTrue(result.verified)
        self.assertEqual(result.reasons, ())
        self.assertTrue(result.as_dict()["rollback_healthy"])

    def test_unhealthy_target_requires_follow_up(self):
        result = verify_rollback(_verdict(True), _verdict(False))

        self.assertFalse(result.verified)
        self.assertEqual(result.reasons, ("rollback target evidence is unhealthy",))

    def test_unhealthy_baseline_is_not_a_valid_comparison(self):
        result = verify_rollback(_verdict(False), _verdict(True))

        self.assertFalse(result.verified)
        self.assertEqual(result.reasons, ("stable revision evidence is unhealthy",))


if __name__ == "__main__":
    unittest.main()
