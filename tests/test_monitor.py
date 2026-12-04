import unittest

from azure_sre_observability import (
    ProbeResult,
    probe_from_monitor,
    probes_from_monitor,
)


class AzureMonitorNormalizationTests(unittest.TestCase):
    def test_succeeded_result_maps_to_pass(self):
        probe = probe_from_monitor(
            {
                "testName": "readiness",
                "availabilityResult": "Succeeded",
                "durationMs": 84,
                "message": "HTTP 200",
            },
            threshold_ms=250,
        )
        self.assertEqual(probe.name, "readiness")
        self.assertEqual(probe.status, "pass")
        self.assertEqual(probe.latency_ms, 84.0)
        self.assertTrue(probe.is_healthy())

    def test_failed_result_maps_to_fail(self):
        probe = probe_from_monitor(
            {"name": "dependency", "status": "Unavailable", "latencyMs": 12}
        )
        self.assertEqual(probe.status, "fail")
        self.assertFalse(probe.is_healthy())

    def test_missing_latency_is_rejected(self):
        with self.assertRaises(ValueError):
            probe_from_monitor({"name": "smoke", "status": "Succeeded"})

    def test_order_is_preserved_for_collections(self):
        probes = probes_from_monitor(
            [
                {"name": "first", "status": "Succeeded", "durationMs": 1},
                {"name": "second", "status": "Succeeded", "durationMs": 2},
            ]
        )
        self.assertEqual([probe.name for probe in probes], ["first", "second"])


if __name__ == "__main__":
    unittest.main()
