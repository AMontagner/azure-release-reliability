import hashlib
import unittest

from azure_sre_observability import (
    build_retention_manifest,
    is_retention_active,
    redact_payload,
    verify_retention_manifest,
)

from azure_sre_observability.provenance import canonical_json


class RetentionManifestTests(unittest.TestCase):
    def test_nested_credentials_are_redacted(self):
        payload = {
            "service": "orders-api",
            "token": "do-not-store",
            "checks": [{"authorization": "Bearer secret", "status": "pass"}],
        }
        redacted = redact_payload(payload)
        self.assertEqual(redacted["service"], "orders-api")
        self.assertEqual(redacted["token"], "[REDACTED]")
        self.assertEqual(redacted["checks"][0]["authorization"], "[REDACTED]")
        self.assertEqual(redacted["checks"][0]["status"], "pass")

    def test_composite_credential_keys_are_redacted_without_prefix_collisions(self):
        payload = {
            "db_password": "do-not-store",
            "clientSecretValue": "also-do-not-store",
            "oauth_token": "still-do-not-store",
            "tokenizer": "keep-this",
        }
        redacted = redact_payload(payload)
        self.assertEqual(redacted["db_password"], "[REDACTED]")
        self.assertEqual(redacted["clientSecretValue"], "[REDACTED]")
        self.assertEqual(redacted["oauth_token"], "[REDACTED]")
        self.assertEqual(redacted["tokenizer"], "keep-this")

    def test_manifest_calculates_expiry(self):
        manifest = build_retention_manifest(
            "deployment-evidence",
            "internal",
            "2026-12-04T10:00:00Z",
            30,
            {"status": "pass"},
        )
        self.assertEqual(manifest.created_at, "2026-12-04T10:00:00Z")
        self.assertEqual(manifest.expires_at, "2027-01-03T10:00:00Z")
        self.assertEqual(manifest.evidence, {"status": "pass"})
        self.assertEqual(len(manifest.evidence_sha256), 64)
        self.assertTrue(verify_retention_manifest(manifest))

    def test_manifest_rejects_invalid_expiry_order(self):
        manifest = build_retention_manifest(
            "evidence", "internal", "2026-12-04T10:00:00Z", 1, {"status": "pass"}
        )

        object.__setattr__(manifest, "expires_at", manifest.created_at)
        self.assertFalse(verify_retention_manifest(manifest))

        object.__setattr__(manifest, "expires_at", "2026-12-04T09:00:00Z")
        self.assertFalse(verify_retention_manifest(manifest))

    def test_manifest_digest_detects_tampering(self):
        manifest = build_retention_manifest(
            "evidence", "internal", "2026-12-04T10:00:00Z", 1, {"status": "pass"}
        )
        object.__setattr__(manifest, "evidence", {"status": "fail"})
        self.assertFalse(verify_retention_manifest(manifest))

    def test_manifest_expiry_tampering_is_rejected(self):
        manifest = build_retention_manifest(
            "evidence", "internal", "2026-12-04T10:00:00Z", 1, {"status": "pass"}
        )
        object.__setattr__(manifest, "expires_at", "2027-01-10T10:00:00Z")
        self.assertFalse(verify_retention_manifest(manifest))
        self.assertFalse(is_retention_active(manifest, "2026-12-05T12:00:00Z"))

    def test_blank_manifest_metadata_is_rejected(self):
        manifest = build_retention_manifest(
            "evidence", "internal", "2026-12-04T10:00:00Z", 1, {"status": "pass"}
        )
        object.__setattr__(manifest, "classification", " ")
        self.assertFalse(verify_retention_manifest(manifest))

    def test_padded_manifest_metadata_is_rejected(self):
        manifest = build_retention_manifest(
            "evidence", "internal", "2026-12-04T10:00:00Z", 1, {"status": "pass"}
        )
        object.__setattr__(manifest, "artifact_name", " evidence")
        self.assertFalse(verify_retention_manifest(manifest))

        object.__setattr__(manifest, "artifact_name", "evidence")
        object.__setattr__(manifest, "classification", "internal ")
        self.assertFalse(verify_retention_manifest(manifest))

    def test_non_json_retention_evidence_is_rejected(self):
        manifest = build_retention_manifest(
            "evidence", "internal", "2026-12-04T10:00:00Z", 1, {"status": "pass"}
        )
        object.__setattr__(manifest, "evidence", {"status": float("nan")})
        self.assertFalse(verify_retention_manifest(manifest))

    def test_unsanitized_retention_evidence_is_rejected(self):
        manifest = build_retention_manifest(
            "evidence", "internal", "2026-12-04T10:00:00Z", 1, {"status": "pass"}
        )
        unsanitized = {"token": "do-not-store"}
        object.__setattr__(manifest, "evidence", unsanitized)
        object.__setattr__(
            manifest,
            "evidence_sha256",
            hashlib.sha256(canonical_json(unsanitized)).hexdigest(),
        )
        self.assertFalse(verify_retention_manifest(manifest))

    def test_retention_window_expires_at_boundary(self):
        manifest = build_retention_manifest(
            "evidence", "internal", "2026-12-04T10:00:00Z", 1, {"status": "pass"}
        )
        self.assertTrue(is_retention_active(manifest, "2026-12-05T09:59:59Z"))
        self.assertFalse(is_retention_active(manifest, "2026-12-05T10:00:00Z"))

    def test_retention_window_requires_timezone(self):
        manifest = build_retention_manifest(
            "evidence", "internal", "2026-12-04T10:00:00Z", 1, {"status": "pass"}
        )
        with self.assertRaises(ValueError):
            is_retention_active(manifest, "2026-12-05T09:59:59")

    def test_tampered_manifest_is_not_active(self):
        manifest = build_retention_manifest(
            "evidence", "internal", "2026-12-04T10:00:00Z", 1, {"status": "pass"}
        )
        object.__setattr__(manifest, "evidence", {"status": "fail"})
        self.assertFalse(is_retention_active(manifest, "2026-12-04T12:00:00Z"))

    def test_invalid_retention_is_rejected(self):
        with self.assertRaises(ValueError):
            build_retention_manifest(
                "evidence",
                "internal",
                "2026-12-04T10:00:00Z",
                0,
                {},
            )

    def test_timezone_is_required(self):
        with self.assertRaises(ValueError):
            build_retention_manifest("evidence", "internal", "2026-12-04T10:00:00", 1, {})


if __name__ == "__main__":
    unittest.main()
