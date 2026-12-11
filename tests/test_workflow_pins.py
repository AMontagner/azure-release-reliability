import tempfile
import unittest
from pathlib import Path

from scripts.verify_workflow_pins import verify_workflow_pins


class WorkflowPinTests(unittest.TestCase):
    def _write(self, content: str) -> Path:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "verify.yml"
        path.write_text(content, encoding="utf-8")
        return path

    def test_immutable_action_shas_pass(self):
        path = self._write(
            """
steps:
  - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4
  - uses: actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065 # v5
"""
        )

        self.assertEqual(
            verify_workflow_pins(path),
            ["actions/checkout", "actions/setup-python"],
        )

    def test_mapping_action_shas_pass(self):
        path = self._write(
            """
jobs:
  build:
    steps:
      uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02 # v4
"""
        )

        self.assertEqual(verify_workflow_pins(path), ["actions/upload-artifact"])

    def test_mutable_tag_is_rejected(self):
        path = self._write("steps:\n  - uses: actions/checkout@v4\n")

        with self.assertRaisesRegex(
            ValueError, "line 2 must pin actions/checkout to a 40-character commit SHA"
        ):
            verify_workflow_pins(path)

    def test_short_revision_is_rejected(self):
        path = self._write("steps:\n  - uses: actions/checkout@abc123\n")

        with self.assertRaisesRegex(
            ValueError, "line 2 must pin actions/checkout to a 40-character commit SHA"
        ):
            verify_workflow_pins(path)

    def test_malformed_action_is_rejected(self):
        path = self._write("steps:\n  - uses: checkout@v4\n")

        with self.assertRaisesRegex(
            ValueError, "line 2 has a malformed uses reference"
        ):
            verify_workflow_pins(path)

    def test_missing_actions_are_rejected(self):
        path = self._write("name: verify\n")

        with self.assertRaisesRegex(
            ValueError, "workflow must declare at least one action"
        ):
            verify_workflow_pins(path)
