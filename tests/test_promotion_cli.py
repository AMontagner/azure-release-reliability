import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.render_promotion_report import main


class PromotionReportCliTests(unittest.TestCase):
    def test_metadata_tolerance_is_recorded(self):
        metadata = {
            "deployment_id": "deploy-42",
            "environment": "staging",
            "candidate_revision": "orders-v3",
            "commit_sha": "abc123",
            "latency_regression_tolerance_ms": 25,
        }
        with TemporaryDirectory() as directory:
            metadata_path = Path(directory) / "metadata.json"
            metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                result = main(
                    "examples/stable-evidence.json",
                    "examples/candidate-evidence.json",
                    str(metadata_path),
                )

        self.assertEqual(result, 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["decision"]["latency_regression_tolerance_ms"], 25)

    def test_cli_override_takes_precedence_over_metadata(self):
        metadata = {
            "deployment_id": "deploy-42",
            "environment": "staging",
            "candidate_revision": "orders-v3",
            "commit_sha": "abc123",
            "latency_regression_tolerance_ms": 25,
        }
        with TemporaryDirectory() as directory:
            metadata_path = Path(directory) / "metadata.json"
            metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                result = main(
                    "examples/stable-evidence.json",
                    "examples/candidate-evidence.json",
                    str(metadata_path),
                    latency_regression_tolerance_ms=0.0,
                )

        self.assertEqual(result, 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report["decision"]["latency_regression_tolerance_ms"], 0.0)


if __name__ == "__main__":
    unittest.main()
