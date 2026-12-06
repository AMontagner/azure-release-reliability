import io
import json
import unittest
from contextlib import redirect_stdout

from scripts.azure_devops_gate import main


class AzureDevOpsCliTests(unittest.TestCase):
    def test_json_format_exposes_incident_summary(self):
        output = io.StringIO()
        with redirect_stdout(output):
            result = main(
                "examples/profiled-deployment-evidence.json",
                "staging",
                "azure-monitor",
                "json",
            )

        self.assertEqual(result, 0)
        summary = json.loads(output.getvalue())
        self.assertEqual(summary["deployment_health"], "healthy")
        self.assertEqual(summary["deployment_decision"], "continue")
        self.assertFalse(summary["rollback_recommended"])
        self.assertEqual(summary["incident"]["severity"], "none")
        self.assertTrue(summary["incident"]["recovered"])
        self.assertEqual(summary["evidence_producer"], "azure-monitor")
        self.assertEqual(summary["policy_profile"], "staging")


if __name__ == "__main__":
    unittest.main()
