import unittest

from azure_sre_observability import available_profiles, get_policy_profile


class PolicyProfileTests(unittest.TestCase):
    def test_profiles_are_stable_and_environment_specific(self):
        self.assertEqual(available_profiles(), ("staging", "production"))
        self.assertEqual(
            get_policy_profile("STAGING").as_policy(),
            {"min_success_rate": 0.95, "max_latency_ms": 750},
        )
        self.assertEqual(
            get_policy_profile("production").as_policy(),
            {"min_success_rate": 1.0, "max_latency_ms": 500},
        )

    def test_unknown_profile_explains_choices(self):
        with self.assertRaisesRegex(ValueError, "choose one of: staging, production"):
            get_policy_profile("dev")


if __name__ == "__main__":
    unittest.main()
