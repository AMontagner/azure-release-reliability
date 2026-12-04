import unittest

from azure_sre_observability import (
    DEFAULT_SCHEMA_VERSION,
    assess_compatibility,
    normalize_evidence,
)


def _probe():
    return {
        "name": "readiness",
        "status": "pass",
        "latency_ms": 84,
        "threshold_ms": 250,
    }


class CompatibilityTests(unittest.TestCase):
    def test_legacy_payload_gets_current_version_without_mutation(self):
        legacy = {"policy": {"min_success_rate": 1.0}, "probes": [_probe()]}

        normalized = normalize_evidence(legacy)

        self.assertNotIn("schema_version", legacy)
        self.assertEqual(normalized["schema_version"], DEFAULT_SCHEMA_VERSION)
        self.assertEqual(normalized["probes"][0]["name"], "readiness")

    def test_future_version_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "does not match expected"):
            normalize_evidence({"schema_version": "2.0", "probes": [_probe()]})

    def test_legacy_report_is_compatible_with_upgrade_warning(self):
        report = assess_compatibility({"probes": [_probe()]})

        self.assertTrue(report.compatible)
        self.assertTrue(report.legacy)
        self.assertEqual(report.schema_version, DEFAULT_SCHEMA_VERSION)
        self.assertIn("normalize before release", report.issues[0])

    def test_current_report_has_no_issues(self):
        report = assess_compatibility(
            {"schema_version": DEFAULT_SCHEMA_VERSION, "probes": [_probe()]}
        )

        self.assertTrue(report.compatible)
        self.assertFalse(report.legacy)
        self.assertEqual(report.issues, ())

    def test_unsupported_report_is_incompatible(self):
        report = assess_compatibility(
            {"schema_version": "2.0", "probes": [_probe()]}
        )

        self.assertFalse(report.compatible)
        self.assertIn("unsupported", report.issues[0])


if __name__ == "__main__":
    unittest.main()
