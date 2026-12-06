import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from scripts.build_review_index import build_review_index, main


class ReviewIndexTests(unittest.TestCase):
    def test_index_lists_files_and_context(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "promotion-report.json").write_text("{}\n", encoding="utf-8")
            (root / "timeline-metrics.prom").write_text("# HELP\n", encoding="utf-8")
            payload = build_review_index(
                root,
                commit="abc123",
                run_id="42",
                workflow="verify",
            )

        self.assertEqual(
            payload,
            {
                "artifact": "release-review-evidence",
                "checksum_manifest": "SHA256SUMS",
                "commit": "abc123",
                "files": ["promotion-report.json", "timeline-metrics.prom"],
                "run_id": "42",
                "workflow": "verify",
            },
        )

    def test_main_persists_sorted_index(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "z-last.json").write_text("{}\n", encoding="utf-8")
            (root / "a-first.json").write_text("{}\n", encoding="utf-8")
            output = root / "nested" / "index.json"
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                result = main(
                    str(root),
                    str(output),
                    "commit-sha",
                    "run-id",
                    "workflow-name",
                )

            self.assertEqual(result, 0)
            persisted = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(persisted["files"], ["a-first.json", "z-last.json"])
            self.assertEqual(persisted["commit"], "commit-sha")
            self.assertEqual(json.loads(stdout.getvalue())["workflow"], "workflow-name")


if __name__ == "__main__":
    unittest.main()
