import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from contextlib import redirect_stdout

from scripts.azure_devops_gate import main


class AzureDevOpsCliTests(unittest.TestCase):
    def test_json_format_exposes_incident_summary(self):
        output = io.StringIO()
        with tempfile.TemporaryDirectory() as directory:
            summary_path = Path(directory) / "artifacts" / "incident-summary.json"
            with redirect_stdout(output):
                result = main(
                    "examples/profiled-deployment-evidence.json",
                    "staging",
                    "azure-monitor",
                    "json",
                    str(summary_path),
                    "c" * 64,
                )

            self.assertEqual(result, 0)
            summary = json.loads(output.getvalue())
            persisted = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(summary, persisted)
        self.assertEqual(summary["deployment_health"], "healthy")
        self.assertEqual(summary["deployment_decision"], "continue")
        self.assertFalse(summary["rollback_recommended"])
        self.assertEqual(summary["incident"]["severity"], "none")
        self.assertTrue(summary["incident"]["recovered"])
        self.assertEqual(summary["evidence_producer"], "azure-monitor")
        self.assertEqual(summary["incident_correlation_key"], "c" * 64)
        self.assertEqual(summary["incident_correlation_key_scheme"], "sha256-nfc-v1")
        self.assertEqual(summary["incident_handoff_schema_version"], "1.0")
        self.assertEqual(
            summary["evidence_provenance"],
            {
                "algorithm": "sha256",
                "evidence_sha256": summary["evidence_sha256"],
                "producer": "azure-monitor",
                "schema_version": "1.0",
            },
        )
        self.assertEqual(summary["policy_profile"], "staging")
        self.assertEqual(summary["probe_names"], ["orders-readiness", "smoke-test"])
        self.assertEqual(summary["slo_target_success_rate"], 0.95)
        self.assertEqual(summary["slo_error_budget_remaining_fraction"], 1.0)
        self.assertEqual(summary["slo_burn_severity"], "healthy")
        self.assertEqual(summary["slo_burn_reason"], "error budget burn is within the expected rate")
        self.assertEqual(summary["slo_burn_rate"], 0.0)
        self.assertEqual(summary["slo_gate_decision"], "allow")
    def test_failed_json_format_preserves_rollback_decision(self):
        output = io.StringIO()
        with tempfile.TemporaryDirectory() as directory:
            summary_path = Path(directory) / "artifacts" / "failed-incident-summary.json"
            with redirect_stdout(output):
                result = main(
                    "examples/failed-deployment-evidence.json",
                    "production",
                    "azure-monitor",
                    "json",
                    str(summary_path),
                )

            self.assertEqual(result, 1)
            summary = json.loads(output.getvalue())
            persisted = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(summary, persisted)
        self.assertIsNone(summary["incident_correlation_key"])
        self.assertIsNone(summary["incident_correlation_key_scheme"])
        self.assertEqual(summary["incident_handoff_schema_version"], "1.0")
        self.assertEqual(summary["deployment_health"], "unhealthy")
        self.assertEqual(summary["deployment_decision"], "rollback")
        self.assertTrue(summary["rollback_recommended"])
        self.assertEqual(summary["incident"]["severity"], "critical")
        self.assertFalse(summary["incident"]["recovered"])
        self.assertEqual(summary["slo_target_success_rate"], 1.0)
        self.assertEqual(summary["slo_error_budget_remaining_fraction"], 0.0)
        self.assertEqual(summary["slo_burn_severity"], "critical")
        self.assertEqual(summary["slo_burn_reason"], "error budget is burning at the critical rate")
        self.assertIsNone(summary["slo_burn_rate"])
        self.assertEqual(summary["slo_gate_decision"], "hold")

    def test_invalid_correlation_key_fails_closed(self):
        output = io.StringIO()
        with redirect_stdout(output):
            result = main(
                "examples/profiled-deployment-evidence.json",
                "staging",
                "azure-monitor",
                "json",
                None,
                "not-a-key",
            )

        self.assertEqual(result, 2)
        self.assertIn("invalid deployment evidence", output.getvalue())

    def test_summary_output_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            destination = root / "destination.json"
            destination.write_text("sentinel", encoding="utf-8")
            summary_path = root / "summary.json"
            summary_path.symlink_to(destination)

            result = main(
                "examples/profiled-deployment-evidence.json",
                "staging",
                "azure-monitor",
                "json",
                str(summary_path),
            )

            self.assertEqual(result, 2)
            self.assertEqual(destination.read_text(encoding="utf-8"), "sentinel")

    def test_summary_output_fifo_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            summary_path = Path(directory) / "summary.json"
            os.mkfifo(summary_path)

            result = main(
                "examples/profiled-deployment-evidence.json",
                "staging",
                "azure-monitor",
                "json",
                str(summary_path),
            )

            self.assertEqual(result, 2)

    def test_summary_output_parent_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            destination = root / "destination"
            destination.mkdir()
            linked_parent = root / "linked-artifacts"
            linked_parent.symlink_to(destination, target_is_directory=True)

            result = main(
                "examples/profiled-deployment-evidence.json",
                "staging",
                "azure-monitor",
                "json",
                str(linked_parent / "summary.json"),
            )

            self.assertEqual(result, 2)
            self.assertFalse((destination / "summary.json").exists())


if __name__ == "__main__":
    unittest.main()

