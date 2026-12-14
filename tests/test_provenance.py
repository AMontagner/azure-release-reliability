import math
import unittest
from dataclasses import replace

from azure_sre_observability import (
    build_provenance,
    canonical_evidence,
    canonical_json,
    verify_provenance,
)


class ProvenanceTests(unittest.TestCase):
    def test_hash_is_stable_when_json_key_order_changes(self):
        first = {"schema_version": "1.0", "probes": [], "policy": {}}
        second = {"policy": {}, "probes": [], "schema_version": "1.0"}

        self.assertEqual(canonical_evidence(first), canonical_evidence(second))

    def test_canonical_json_supports_retention_values(self):
        self.assertEqual(
            canonical_json({"b": [2, 1], "a": True}),
            b'{"a":true,"b":[2,1]}',
        )

    def test_canonical_json_rejects_non_string_object_keys(self):
        with self.assertRaisesRegex(ValueError, "keys must be strings"):
            canonical_json({1: "one"})

        with self.assertRaisesRegex(ValueError, "keys must be strings"):
            canonical_json({"nested": [{2: "two"}]})

    def test_canonical_json_rejects_non_standard_numbers(self):
        with self.assertRaises(ValueError):
            canonical_json({"value": math.nan})

        with self.assertRaises(ValueError):
            canonical_json({"value": math.inf})

    def test_provenance_records_schema_and_producer(self):
        payload = {
            "schema_version": "1.0",
            "probes": [
                {
                    "name": "readiness",
                    "status": "pass",
                    "latency_ms": 20,
                    "threshold_ms": 100,
                }
            ],
        }

        result = build_provenance(payload, "azure-monitor")

        self.assertEqual(result.schema_version, "1.0")
        self.assertEqual(result.producer, "azure-monitor")
        self.assertEqual(len(result.evidence_sha256), 64)
        self.assertTrue(result.as_dict()["evidence_sha256"])

    def test_tampering_invalidates_the_digest(self):
        payload = {
            "schema_version": "1.0",
            "probes": [
                {
                    "name": "readiness",
                    "status": "pass",
                    "latency_ms": 20,
                    "threshold_ms": 100,
                }
            ],
        }
        provenance = build_provenance(payload, "azure-monitor")
        changed = {**payload, "policy": {"profile": "production"}}

        self.assertFalse(verify_provenance(changed, provenance))

    def test_provenance_metadata_tampering_invalidates_verification(self):
        payload = {
            "schema_version": "1.0",
            "probes": [
                {
                    "name": "readiness",
                    "status": "pass",
                    "latency_ms": 20,
                    "threshold_ms": 100,
                }
            ],
        }
        provenance = build_provenance(payload, "azure-monitor")

        self.assertFalse(
            verify_provenance(
                payload,
                replace(provenance, schema_version="2.0"),
            )
        )

    def test_invalid_producer_is_rejected(self):
        with self.assertRaises(ValueError):
            build_provenance({"schema_version": "1.0", "probes": [{}]}, " ")

    def test_producer_identifier_is_trimmed_and_safe(self):
        payload = {"schema_version": "1.0", "probes": [{"name": "ready", "status": "pass", "latency_ms": 20, "threshold_ms": 100}]}
        result = build_provenance(payload, " azure-monitor ")
        self.assertEqual(result.producer, "azure-monitor")

        for producer in ("azure monitor", "azure\nmonitor", "a" * 65):
            with self.assertRaisesRegex(ValueError, "safe identifier"):
                build_provenance(payload, producer)


if __name__ == "__main__":
    unittest.main()
