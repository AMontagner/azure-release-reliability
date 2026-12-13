import unittest

from azure_sre_observability import validate_evidence


class EvidenceSchemaTests(unittest.TestCase):
    def test_valid_fixture_shape_is_accepted(self):
        version = validate_evidence(
            {
                "schema_version": "1.0",
                "policy": {"min_success_rate": 1.0, "max_latency_ms": 500},
                "probes": [
                    {
                        "name": "readiness",
                        "status": "pass",
                        "latency_ms": 84,
                        "threshold_ms": 250,
                    }
                ],
            },
            expected_version="1.0",
        )
        self.assertEqual(version, "1.0")

    def test_missing_probe_field_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "threshold_ms is required"):
            validate_evidence(
                {
                    "probes": [
                        {
                            "name": "readiness",
                            "status": "pass",
                            "latency_ms": 84,
                        }
                    ]
                }
            )

    def test_extremely_large_integer_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "latency_ms must be a non-negative number"):
            validate_evidence(
                {
                    "probes": [
                        {
                            "name": "readiness",
                            "status": "pass",
                            "latency_ms": 10**10000,
                            "threshold_ms": 100,
                        }
                    ]
                }
            )

    def test_invalid_policy_and_latency_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "latency_ms must be a non-negative number"):
            validate_evidence(
                {
                    "policy": {"min_success_rate": 2},
                    "probes": [
                        {
                            "name": "readiness",
                            "status": "pass",
                            "latency_ms": -1,
                            "threshold_ms": 0,
                        }
                    ],
                }
            )

    def test_non_object_probe_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "probes\[0\] must be an object"):
            validate_evidence({"probes": ["invalid"]})

    def test_unsupported_version_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "schema_version .*unsupported"):
            validate_evidence(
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

    def test_expected_version_mismatch_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "does not match expected"):
            validate_evidence(
                {
                    "schema_version": "1.0",
                    "probes": [
                        {
                            "name": "readiness",
                            "status": "pass",
                            "latency_ms": 84,
                            "threshold_ms": 250,
                        }
                    ],
                },
                expected_version="2.0",
            )


if __name__ == "__main__":
    unittest.main()
