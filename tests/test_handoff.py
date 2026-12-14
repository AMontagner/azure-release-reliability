import json
import unittest

from azure_sre_observability import (
    DeploymentVerdict,
    IncidentContext,
    ProbeResult,
    build_provenance,
    evaluate_deployment,
    render_incident_handoff,
)


class IncidentHandoffTests(unittest.TestCase):
    def test_incident_context_requires_canonical_identifiers(self):
        context = IncidentContext(" orders-api ", " staging ", " deploy-7 ", " abc123 ")
        self.assertEqual("orders-api", context.service)
        self.assertEqual("staging", context.environment)
        self.assertEqual("deploy-7", context.deployment_id)
        self.assertEqual("abc123", context.commit_sha)
        self.assertEqual(64, len(context.correlation_key()))

        with self.assertRaisesRegex(ValueError, "non-empty strings"):
            IncidentContext("", "staging", "deploy-7", "abc123")

    def test_incident_context_rejects_control_characters(self):
        with self.assertRaisesRegex(ValueError, "control characters"):
            IncidentContext("orders-api", "staging", "deploy\n7", "abc123")

    def test_incident_context_rejects_unicode_control_characters(self):
        with self.assertRaisesRegex(ValueError, "control characters"):
            IncidentContext("orders\u0085-api", "staging", "deploy-7", "abc123")

    def test_incident_context_rejects_oversized_identifiers(self):
        with self.assertRaisesRegex(ValueError, "at most 128 characters"):
            IncidentContext("o" * 129, "staging", "deploy-7", "abc123")

    def test_incident_context_normalizes_unicode_for_correlation(self):
        decomposed = IncidentContext(
            "cafe\u0301-api", "staging", "deploy-7", "abc123"
        )
        composed = IncidentContext("caf\u00e9-api", "staging", "deploy-7", "abc123")

        self.assertEqual("caf\u00e9-api", decomposed.service)
        self.assertEqual(composed.correlation_key(), decomposed.correlation_key())

    def test_incident_context_rejects_unicode_format_characters(self):
        with self.assertRaisesRegex(ValueError, "Unicode format characters"):
            IncidentContext("orders\u200b-api", "staging", "deploy-7", "abc123")

    def test_healthy_decision_is_continue(self):
        verdict = evaluate_deployment(
            [
                ProbeResult("ready", "pass", 50, 100),
                ProbeResult("smoke", "pass", 80, 200),
            ]
        )
        payload = json.loads(
            render_incident_handoff(
                IncidentContext("orders-api", "staging", "deploy-7", "abc123"),
                verdict,
            )
        )
        self.assertEqual(payload["decision"], "continue")
        self.assertEqual(payload["schema_version"], "1.0")
        self.assertEqual(payload["deployment_id"], "deploy-7")
        self.assertEqual(payload["correlation_key"], IncidentContext("orders-api", "staging", "deploy-7", "abc123").correlation_key())
        self.assertEqual(payload["correlation_key_scheme"], "sha256-nfc-v1")
        self.assertEqual(payload["probe_names"], ["ready", "smoke"])
        self.assertEqual(payload["reasons"], [])
        self.assertEqual(payload["incident_assessment"]["severity"], "none")
        self.assertTrue(payload["incident_assessment"]["recovered"])

    def test_context_key_changes_when_release_identity_changes(self):
        first = IncidentContext("orders-api", "staging", "deploy-7", "abc123")
        second = IncidentContext("orders-api", "staging", "deploy-8", "abc123")
        self.assertNotEqual(first.correlation_key(), second.correlation_key())

    def test_failed_probe_is_rollback_with_reason(self):
        verdict = evaluate_deployment(
            [
                ProbeResult("ready", "fail", 20, 100, "HTTP 503"),
                ProbeResult("smoke", "pass", 80, 200),
            ]
        )
        payload = json.loads(
            render_incident_handoff(
                IncidentContext("orders-api", "staging", "deploy-8", "def456"),
                verdict,
            )
        )
        self.assertEqual(payload["decision"], "rollback")
        self.assertFalse(payload["healthy"])
        self.assertEqual(payload["probe_names"], ["ready", "smoke"])
        self.assertIn("ready", payload["reasons"][0])
        self.assertEqual(payload["incident_assessment"]["severity"], "critical")
        self.assertFalse(payload["incident_assessment"]["recovered"])

    def test_handoff_includes_evidence_provenance(self):
        evidence = {
            "schema_version": "1.0",
            "probes": [
                {
                    "name": "ready",
                    "status": "pass",
                    "latency_ms": 50,
                    "threshold_ms": 100,
                }
            ],
        }
        provenance = build_provenance(evidence, "azure-monitor")
        payload = json.loads(
            render_incident_handoff(
                IncidentContext("orders-api", "staging", "deploy-9", "ghi789"),
                evaluate_deployment([ProbeResult("ready", "pass", 50, 100)]),
                provenance,
                "production",
            )
        )
        self.assertEqual(payload["policy_profile"], "production")
        self.assertEqual(
            payload["evidence_provenance"]["evidence_sha256"],
            provenance.evidence_sha256,
        )
        self.assertEqual(payload["evidence_provenance"]["producer"], "azure-monitor")

    def test_non_finite_verdict_values_are_rejected(self):
        verdict = DeploymentVerdict(True, float("nan"), 10.0, ())

        with self.assertRaises(ValueError):
            render_incident_handoff(
                IncidentContext("orders-api", "staging", "deploy-11", "mno345"),
                verdict,
            )

    def test_unknown_policy_profile_is_rejected(self):
        with self.assertRaises(ValueError):
            render_incident_handoff(
                IncidentContext("orders-api", "staging", "deploy-10", "jkl012"),
                evaluate_deployment([ProbeResult("ready", "pass", 50, 100)]),
                policy_profile="unknown",
            )


if __name__ == "__main__":
    unittest.main()
