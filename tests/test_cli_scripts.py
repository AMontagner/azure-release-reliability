import io
import json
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
        self.assertEqual(summary["policy_profile"], "staging")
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
        self.assertEqual(summary["deployment_health"], "unhealthy")
        self.assertEqual(summary["deployment_decision"], "rollback")
        self.assertTrue(summary["rollback_recommended"])
        self.assertEqual(summary["incident"]["severity"], "critical")
        self.assertFalse(summary["incident"]["recovered"])


if __name__ == "__main__":
    unittest.main()
