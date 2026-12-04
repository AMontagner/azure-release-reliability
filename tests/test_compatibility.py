import unittest

from azure_sre_observability import DEFAULT_SCHEMA_VERSION, normalize_evidence


class CompatibilityTests(unittest.TestCase):
    def test_legacy_payload_gets_current_version_without_mutation(self):
        legacy = {
            "policy": {"min_success_rate": 1.0},
            "probes": [
                {
                    "name": "readiness",
                    "status": "pass",
                    "latency_ms": 84,
                    "threshold_ms": 250,
                }
            ],
        }

        normalized = normalize_evidence(legacy)

        self.assertNotIn("schema_version", legacy)
        self.assertEqual(normalized["schema_version"], DEFAULT_SCHEMA_VERSION)
        self.assertEqual(normalized["probes"][0]["name"], "readiness")

    def test_future_version_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "does not match expected"):
            normalize_evidence(
                {
                    "schema_version": "2.0",
                    "probes": [
                        {
                            "name": "readiness",
                            "status": "pass",
                            "latency_ms": 84,
                            "threshold_ms": 250,
                        }
                    ],
                }
            )


if __name__ == "__main__":
    unittest.main()
