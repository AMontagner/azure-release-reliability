import unittest

from azure_sre_observability import check_policy_drift


class PolicyDriftTests(unittest.TestCase):
    def test_omitted_thresholds_use_the_selected_profile(self):
        result = check_policy_drift({"policy": {}}, "production")

        self.assertTrue(result.safe)
        self.assertEqual(result.actual_min_success_rate, 1.0)
        self.assertEqual(result.actual_max_latency_ms, 500.0)

    def test_weaker_success_objective_is_rejected(self):
        result = check_policy_drift(
            {"policy": {"min_success_rate": 0.95}},
            "production",
        )

        self.assertFalse(result.safe)
        self.assertEqual(
            result.reasons,
            ("min_success_rate=0.95 is weaker than production profile=1",),
        )

    def test_wider_latency_budget_is_rejected(self):
        result = check_policy_drift(
            {"policy": {"max_latency_ms": 800}},
            "production",
        )

        self.assertFalse(result.safe)
        self.assertEqual(
            result.reasons,
            ("max_latency_ms=800 is weaker than production profile=500",),
        )

    def test_stricter_explicit_thresholds_are_safe(self):
        result = check_policy_drift(
            {"policy": {"min_success_rate": 1.0, "max_latency_ms": 400}},
            "production",
        )

        self.assertTrue(result.safe)

    def test_invalid_policy_shape_is_rejected(self):
        with self.assertRaises(ValueError):
            check_policy_drift({"policy": {"min_success_rate": "high"}}, "staging")


if __name__ == "__main__":
    unittest.main()
