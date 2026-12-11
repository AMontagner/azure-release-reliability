import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
from pathlib import Path

from scripts.build_review_context import build_review_context, main
from azure_sre_observability.review_identity import MAX_CONTEXT_FIELD_BYTES
from scripts.verify_review_context import (
    MAX_REVIEW_CONTEXT_BYTES,
    MAX_REVIEW_FILENAME_BYTES,
    MAX_REVIEW_INDEX_BYTES,
    _read_bounded_json,
    verify_context,
)


class ReviewContextTests(unittest.TestCase):
    def _metadata(self) -> dict[str, str]:
        return {
            "GITHUB_SHA": "abc123",
            "GITHUB_EVENT_NAME": "push",
            "GITHUB_REF": "refs/heads/main",
            "GITHUB_REPOSITORY": "AMontagner/azure-release-reliability",
            "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_RUN_ID": "42",
            "GITHUB_WORKFLOW": "verify",
            "REVIEW_RETENTION_DAYS": "7",
        }

    def test_build_context_requires_and_preserves_github_metadata(self):
        context = build_review_context(self._metadata())

        self.assertEqual(context["artifact"], "release-review-evidence")
        self.assertEqual(context["checksum_manifest"], "SHA256SUMS")
        self.assertEqual(context["commit"], "abc123")
        self.assertEqual(context["event"], "push")
        self.assertEqual(context["ref"], "refs/heads/main")
        self.assertEqual(context["repository"], "AMontagner/azure-release-reliability")
        self.assertEqual(context["retention_days"], "7")
        self.assertEqual(context["run_attempt"], "1")
        self.assertEqual(context["run_id"], "42")
        self.assertEqual(context["workflow"], "verify")
        self.assertEqual(64, len(context["review_key"]))

    def test_non_string_context_value_is_rejected(self):
        metadata = self._metadata()
        metadata["GITHUB_RUN_ID"] = 42

        with self.assertRaisesRegex(
            ValueError, "GitHub context values must be strings: run_id"
        ):
            build_review_context(metadata)

    def test_control_character_context_value_is_rejected(self):
        metadata = self._metadata()
        metadata["GITHUB_REF"] = "refs/heads/main" + chr(10) + "review"

        with self.assertRaisesRegex(
            ValueError, "fields must not contain control characters: ref"
        ):
            build_review_context(metadata)

    def test_non_nfc_context_value_is_rejected(self):
        metadata = self._metadata()
        metadata["GITHUB_WORKFLOW"] = "verify-" + "e\u0301"

        with self.assertRaisesRegex(
            ValueError, "fields must use NFC Unicode normalization: workflow"
        ):
            build_review_context(metadata)

    def test_unicode_format_context_value_is_rejected(self):
        metadata = self._metadata()
        metadata["GITHUB_WORKFLOW"] = "ver" + "\u200b" + "ify"

        with self.assertRaisesRegex(
            ValueError, "fields must not contain Unicode format characters: workflow"
        ):
            build_review_context(metadata)

    def test_oversized_context_value_is_rejected(self):
        metadata = self._metadata()
        metadata["GITHUB_WORKFLOW"] = "x" * (MAX_CONTEXT_FIELD_BYTES + 1)

        with self.assertRaisesRegex(
            ValueError, "fields must not exceed 256 UTF-8 bytes: workflow"
        ):
            build_review_context(metadata)

    def test_padded_context_value_is_rejected(self):
        metadata = self._metadata()
        metadata["GITHUB_REF"] = " refs/heads/main"

        with self.assertRaisesRegex(
            ValueError, "GitHub context values must not be padded: ref"
        ):
            build_review_context(metadata)

    def test_symlinked_context_output_fails_main(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            external = root / "external-context.json"
            external.write_text("untouched\n", encoding="utf-8")
            output = root / "review-context.json"
            output.symlink_to(external)

            stdout = io.StringIO()
            with patch.dict(os.environ, self._metadata(), clear=True):
                with redirect_stdout(stdout):
                    result = main(str(output))

            self.assertEqual(result, 2)
            self.assertEqual(external.read_text(encoding="utf-8"), "untouched\n")
            self.assertIn("review context output must not be symlink", stdout.getvalue())

    def test_symlinked_context_output_parent_fails_main(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            external = root / "external"
            external.mkdir()
            output_parent = root / "output"
            output_parent.symlink_to(external, target_is_directory=True)
            output = output_parent / "review-context.json"

            stdout = io.StringIO()
            with patch.dict(os.environ, self._metadata(), clear=True):
                with redirect_stdout(stdout):
                    result = main(str(output))

            self.assertEqual(result, 2)
            self.assertFalse((external / "review-context.json").exists())
            self.assertIn(
                "review context output parent must not be symlink",
                stdout.getvalue(),
            )


    def test_non_regular_context_output_fails_main(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "review-context.pipe"
            os.mkfifo(output)

            stdout = io.StringIO()
            with patch.dict(os.environ, self._metadata(), clear=True):
                with redirect_stdout(stdout):
                    result = main(str(output))

            self.assertEqual(result, 2)
            self.assertIn("review context output must be a regular file", stdout.getvalue())

    def test_invalid_retention_window_is_rejected(self):
        metadata = self._metadata()
        metadata["REVIEW_RETENTION_DAYS"] = "0"

        with self.assertRaisesRegex(ValueError, "retention_days must be between 1 and 90"):
            build_review_context(metadata)

    def test_retention_window_above_platform_limit_is_rejected(self):
        metadata = self._metadata()
        metadata["REVIEW_RETENTION_DAYS"] = "91"

        with self.assertRaisesRegex(ValueError, "retention_days must be between 1 and 90"):
            build_review_context(metadata)

    def test_invalid_run_attempt_is_rejected(self):
        metadata = self._metadata()
        metadata["GITHUB_RUN_ATTEMPT"] = "0"

        with self.assertRaisesRegex(ValueError, "run_attempt must be a positive integer"):
            build_review_context(metadata)

    def test_missing_metadata_is_rejected(self):
        metadata = self._metadata()
        del metadata["GITHUB_REF"]

        with self.assertRaisesRegex(ValueError, "missing GitHub context: ref"):
            build_review_context(metadata)

    def test_matching_context_is_verified(self):
        metadata = self._metadata()
        context = build_review_context(metadata)
        index = {
            "artifact": context["artifact"],
            "checksum_manifest": context["checksum_manifest"],
            "commit": context["commit"],
            "event": context["event"],
            "files": ["review-context.json"],
            "ref": context["ref"],
            "repository": context["repository"],
            "retention_days": context["retention_days"],
            "run_attempt": context["run_attempt"],
            "run_id": context["run_id"],
            "workflow": context["workflow"],
            "review_key": context["review_key"],
        }

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index_path = root / "index.json"
            context_path = root / "review-context.json"
            index_path.write_text(json.dumps(index), encoding="utf-8")
            context_path.write_text(json.dumps(context), encoding="utf-8")
            result = verify_context(index_path, context_path)

        self.assertTrue(result["valid"])
        self.assertEqual(result["errors"], [])

    def test_unexpected_index_metadata_is_rejected(self):
        metadata = self._metadata()
        context = build_review_context(metadata)
        index = {
            field: context[field]
            for field in (
                "artifact",
                "checksum_manifest",
                "commit",
                "event",
                "ref",
                "repository",
                "retention_days",
                "run_attempt",
                "run_id",
                "workflow",
                "review_key",
            )
        }
        index["files"] = ["review-context.json"]
        index["unexpected"] = "ignored"

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index_path = root / "index.json"
            context_path = root / "review-context.json"
            index_path.write_text(json.dumps(index), encoding="utf-8")
            context_path.write_text(json.dumps(context), encoding="utf-8")
            result = verify_context(index_path, context_path)

        self.assertFalse(result["valid"])
        self.assertIn(
            "review index contains unexpected fields: unexpected",
            result["errors"],
        )

    def test_padded_index_metadata_is_rejected(self):
        metadata = self._metadata()
        context = build_review_context(metadata)
        index = {
            field: context[field]
            for field in (
                "artifact",
                "checksum_manifest",
                "commit",
                "event",
                "ref",
                "repository",
                "retention_days",
                "run_attempt",
                "run_id",
                "workflow",
                "review_key",
            )
        }
        index["workflow"] = " verify"

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index_path = root / "index.json"
            context_path = root / "review-context.json"
            index_path.write_text(json.dumps(index), encoding="utf-8")
            context_path.write_text(json.dumps(context), encoding="utf-8")
            result = verify_context(index_path, context_path)

        self.assertFalse(result["valid"])
        self.assertIn(
            "review index workflow metadata must not be padded",
            result["errors"],
        )

    def test_padded_context_metadata_is_rejected(self):
        metadata = self._metadata()
        context = build_review_context(metadata)
        index = {
            field: context[field]
            for field in (
                "artifact",
                "checksum_manifest",
                "commit",
                "event",
                "ref",
                "repository",
                "retention_days",
                "run_attempt",
                "run_id",
                "workflow",
                "review_key",
            )
        }
        context["workflow"] = "verify "

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index_path = root / "index.json"
            context_path = root / "review-context.json"
            index_path.write_text(json.dumps(index), encoding="utf-8")
            context_path.write_text(json.dumps(context), encoding="utf-8")
            result = verify_context(index_path, context_path)

        self.assertFalse(result["valid"])
        self.assertIn(
            "review context workflow metadata must not be padded",
            result["errors"],
        )

    def test_index_file_count_limit_is_rejected(self):
        metadata = self._metadata()
        context = build_review_context(metadata)
        index = {
            field: context[field]
            for field in (
                "artifact",
                "checksum_manifest",
                "commit",
                "event",
                "ref",
                "repository",
                "retention_days",
                "run_attempt",
                "run_id",
                "workflow",
                "review_key",
            )
        }
        index["files"] = ["review-context.json"] + [
            f"extra-{number:03d}.json" for number in range(128)
        ]

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index_path = root / "index.json"
            context_path = root / "review-context.json"
            index_path.write_text(json.dumps(index), encoding="utf-8")
            context_path.write_text(json.dumps(context), encoding="utf-8")
            result = verify_context(index_path, context_path)

        self.assertFalse(result["valid"])
        self.assertIn("review index contains more than 128 files", result["errors"])

    def test_index_retention_window_above_platform_limit_is_rejected(self):
        metadata = self._metadata()
        context = build_review_context(metadata)
        index = {
            "artifact": context["artifact"],
            "checksum_manifest": context["checksum_manifest"],
            "commit": context["commit"],
            "event": context["event"],
            "files": [],
            "ref": context["ref"],
            "repository": context["repository"],
            "retention_days": "91",
            "run_id": context["run_id"],
            "workflow": context["workflow"],
        }

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index_path = root / "index.json"
            context_path = root / "review-context.json"
            index_path.write_text(json.dumps(index), encoding="utf-8")
            context_path.write_text(json.dumps(context), encoding="utf-8")
            result = verify_context(index_path, context_path)

        self.assertFalse(result["valid"])
        self.assertIn("review index retention_days must be between 1 and 90", result["errors"])

    def test_invalid_review_key_is_rejected(self):
        metadata = self._metadata()
        context = build_review_context(metadata)
        index = {
            field: context[field]
            for field in (
                "artifact",
                "checksum_manifest",
                "commit",
                "event",
                "ref",
                "repository",
                "retention_days",
                "run_attempt",
                "run_id",
                "workflow",
            )
        }
        index["review_key"] = "0" * 64

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index_path = root / "index.json"
            context_path = root / "review-context.json"
            index_path.write_text(json.dumps(index), encoding="utf-8")
            context_path.write_text(json.dumps(context), encoding="utf-8")
            result = verify_context(index_path, context_path)

        self.assertFalse(result["valid"])
        self.assertIn("review index review_key does not match metadata", result["errors"])

    def test_control_character_context_metadata_is_rejected(self):
        metadata = self._metadata()
        context = build_review_context(metadata)
        index = {
            field: context[field]
            for field in (
                "artifact",
                "checksum_manifest",
                "commit",
                "event",
                "ref",
                "repository",
                "retention_days",
                "run_attempt",
                "run_id",
                "workflow",
                "review_key",
            )
        }
        context["ref"] = "refs/heads/main" + chr(10) + "review"

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index_path = root / "index.json"
            context_path = root / "review-context.json"
            index_path.write_text(json.dumps(index), encoding="utf-8")
            context_path.write_text(json.dumps(context), encoding="utf-8")
            result = verify_context(index_path, context_path)

        self.assertFalse(result["valid"])
        self.assertIn(
            "review context ref metadata must not contain control characters",
            result["errors"],
        )

    def test_oversized_context_metadata_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            metadata = self._metadata()
            context = build_review_context(metadata)
            index = dict(context)
            index["files"] = ["review-context.json"]
            context["workflow"] = "x" * (MAX_CONTEXT_FIELD_BYTES + 1)
            index_path = root / "index.json"
            context_path = root / "review-context.json"
            index_path.write_text(json.dumps(index), encoding="utf-8")
            context_path.write_text(json.dumps(context), encoding="utf-8")

            result = verify_context(index_path, context_path)

            self.assertFalse(result["valid"])
            self.assertIn(
                "review context workflow metadata must not exceed 256 UTF-8 bytes",
                result["errors"],
            )

    def test_context_drift_is_rejected(self):
        metadata = self._metadata()
        context = build_review_context(metadata)
        index = {
            "artifact": context["artifact"],
            "checksum_manifest": context["checksum_manifest"],
            "commit": context["commit"],
            "event": context["event"],
            "files": [],
            "ref": context["ref"],
            "repository": context["repository"],
            "retention_days": context["retention_days"],
            "run_attempt": context["run_attempt"],
            "run_id": context["run_id"],
            "workflow": context["workflow"],
            "review_key": context["review_key"],
        }
        context["ref"] = "refs/heads/feature"

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index_path = root / "index.json"
            context_path = root / "review-context.json"
            index_path.write_text(json.dumps(index), encoding="utf-8")
            context_path.write_text(json.dumps(context), encoding="utf-8")
            result = verify_context(index_path, context_path)

        self.assertFalse(result["valid"])
        self.assertIn("review context does not match review index", result["errors"])


    def test_oversized_review_index_is_rejected(self):
        metadata = self._metadata()
        context = build_review_context(metadata)
        index = {
            field: context[field]
            for field in (
                "artifact",
                "checksum_manifest",
                "commit",
                "event",
                "ref",
                "repository",
                "retention_days",
                "run_attempt",
                "run_id",
                "workflow",
                "review_key",
            )
        }

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index_path = root / "index.json"
            context_path = root / "review-context.json"
            index_path.write_text(json.dumps(index), encoding="utf-8")
            index_path.write_bytes(
                index_path.read_bytes() + b" " * (MAX_REVIEW_INDEX_BYTES + 1)
            )
            context_path.write_text(json.dumps(context), encoding="utf-8")
            result = verify_context(index_path, context_path)

        self.assertFalse(result["valid"])
        self.assertIn(
            f"review index exceeds {MAX_REVIEW_INDEX_BYTES} bytes",
            result["errors"],
        )

    def test_oversized_review_context_is_rejected(self):
        metadata = self._metadata()
        context = build_review_context(metadata)
        index = {
            field: context[field]
            for field in (
                "artifact",
                "checksum_manifest",
                "commit",
                "event",
                "ref",
                "repository",
                "retention_days",
                "run_attempt",
                "run_id",
                "workflow",
                "review_key",
            )
        }

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index_path = root / "index.json"
            context_path = root / "review-context.json"
            index_path.write_text(json.dumps(index), encoding="utf-8")
            context_path.write_text(json.dumps(context), encoding="utf-8")
            context_path.write_bytes(
                context_path.read_bytes() + b" " * (MAX_REVIEW_CONTEXT_BYTES + 1)
            )
            result = verify_context(index_path, context_path)

        self.assertFalse(result["valid"])
        self.assertIn(
            f"review context exceeds {MAX_REVIEW_CONTEXT_BYTES} bytes",
            result["errors"],
        )

    def test_symlinked_review_context_is_rejected(self):
        metadata = self._metadata()
        context = build_review_context(metadata)
        index = {
            field: context[field]
            for field in (
                "artifact",
                "checksum_manifest",
                "commit",
                "event",
                "ref",
                "repository",
                "retention_days",
                "run_attempt",
                "run_id",
                "workflow",
                "review_key",
            )
        }

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index_path = root / "index.json"
            context_path = root / "review-context.json"
            target_path = root / "context-target.json"
            index_path.write_text(json.dumps(index), encoding="utf-8")
            target_path.write_text(json.dumps(context), encoding="utf-8")
            context_path.symlink_to(target_path)
            result = verify_context(index_path, context_path)

        self.assertFalse(result["valid"])
        self.assertIn("review context must not be a symlink", result["errors"])

    def test_bounded_reader_rejects_special_file_without_blocking(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "review.pipe"
            os.mkfifo(path)

            with self.assertRaisesRegex(ValueError, "review input must be a regular file"):
                _read_bounded_json(path, "review input", MAX_REVIEW_INDEX_BYTES)

    def test_non_regular_index_is_rejected(self):
        metadata = self._metadata()
        context = build_review_context(metadata)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index_path = root / "index.pipe"
            context_path = root / "review-context.json"
            os.mkfifo(index_path)
            context_path.write_text(json.dumps(context), encoding="utf-8")
            result = verify_context(index_path, context_path)

        self.assertFalse(result["valid"])
        self.assertIn("review index must be a regular file", result["errors"])

    def test_non_regular_context_is_rejected(self):
        metadata = self._metadata()
        context = build_review_context(metadata)
        index = {
            field: context[field]
            for field in (
                "artifact",
                "checksum_manifest",
                "commit",
                "event",
                "ref",
                "repository",
                "retention_days",
                "run_attempt",
                "run_id",
                "workflow",
                "review_key",
            )
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index_path = root / "index.json"
            context_path = root / "context.pipe"
            index_path.write_text(json.dumps(index), encoding="utf-8")
            os.mkfifo(context_path)
            result = verify_context(index_path, context_path)

        self.assertFalse(result["valid"])
        self.assertIn("review context must be a regular file", result["errors"])


    def test_duplicate_index_key_is_rejected(self):
        metadata = self._metadata()
        context = build_review_context(metadata)
        index = {
            field: context[field]
            for field in (
                "artifact",
                "checksum_manifest",
                "commit",
                "event",
                "ref",
                "repository",
                "retention_days",
                "run_attempt",
                "run_id",
                "workflow",
                "review_key",
            )
        }

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index_path = root / "index.json"
            context_path = root / "review-context.json"
            index_path.write_text(
                json.dumps(index)[:-1] + ", " + chr(34) + "workflow" + chr(34) + ": " + chr(34) + "forged" + chr(34) + "}",
                encoding="utf-8",
            )
            context_path.write_text(json.dumps(context), encoding="utf-8")
            result = verify_context(index_path, context_path)

        self.assertFalse(result["valid"])
        self.assertIn("review JSON contains duplicate key: workflow", result["errors"])

    def test_duplicate_context_key_is_rejected(self):
        metadata = self._metadata()
        context = build_review_context(metadata)
        index = {
            field: context[field]
            for field in (
                "artifact",
                "checksum_manifest",
                "commit",
                "event",
                "ref",
                "repository",
                "retention_days",
                "run_attempt",
                "run_id",
                "workflow",
                "review_key",
            )
        }

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index_path = root / "index.json"
            context_path = root / "review-context.json"
            index_path.write_text(json.dumps(index), encoding="utf-8")
            context_text = json.dumps(context)
            context_path.write_text(
                context_text[:-1] + ", " + chr(34) + "workflow" + chr(34) + ": " + chr(34) + "forged" + chr(34) + "}",
                encoding="utf-8",
            )
            result = verify_context(index_path, context_path)

        self.assertFalse(result["valid"])
        self.assertIn("review JSON contains duplicate key: workflow", result["errors"])


    def test_invalid_run_id_is_rejected_when_building_context(self):
        metadata = self._metadata()
        metadata["GITHUB_RUN_ID"] = "0"

        with self.assertRaisesRegex(ValueError, "run_id must be a positive integer"):
            build_review_context(metadata)

    def test_invalid_run_id_is_rejected_when_verifying_context(self):
        metadata = self._metadata()
        context = build_review_context(metadata)
        index = {
            field: context[field]
            for field in (
                "artifact",
                "checksum_manifest",
                "commit",
                "event",
                "ref",
                "repository",
                "retention_days",
                "run_attempt",
                "run_id",
                "workflow",
                "review_key",
            )
        }
        index["run_id"] = "0"

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index_path = root / "index.json"
            context_path = root / "review-context.json"
            index_path.write_text(json.dumps(index), encoding="utf-8")
            context_path.write_text(json.dumps(context), encoding="utf-8")
            result = verify_context(index_path, context_path)

        self.assertFalse(result["valid"])
        self.assertIn(
            "review index run_id must be a positive integer",
            result["errors"],
        )


    def test_expected_run_metadata_match_succeeds(self):
        metadata = self._metadata()
        context = build_review_context(metadata)
        index = {
            "artifact": context["artifact"],
            "checksum_manifest": context["checksum_manifest"],
            "commit": context["commit"],
            "event": context["event"],
            "files": ["review-context.json"],
            "ref": context["ref"],
            "repository": context["repository"],
            "retention_days": context["retention_days"],
            "run_attempt": context["run_attempt"],
            "run_id": context["run_id"],
            "workflow": context["workflow"],
            "review_key": context["review_key"],
        }

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index_path = root / "index.json"
            context_path = root / "review-context.json"
            index_path.write_text(json.dumps(index), encoding="utf-8")
            context_path.write_text(json.dumps(context), encoding="utf-8")
            result = verify_context(
                index_path,
                context_path,
                expected_workflow="verify",
                expected_run_id="42",
                expected_run_attempt="1",
                expected_repository="AMontagner/azure-release-reliability",
                expected_commit="abc123",
                expected_ref="refs/heads/main",
                expected_event="push",
                expected_retention_days="7",
            )

        self.assertTrue(result["valid"])
        self.assertEqual(result["errors"], [])

    def test_expected_run_metadata_mismatch_fails_verification(self):
        metadata = self._metadata()
        context = build_review_context(metadata)
        index = {
            "artifact": context["artifact"],
            "checksum_manifest": context["checksum_manifest"],
            "commit": context["commit"],
            "event": context["event"],
            "files": ["review-context.json"],
            "ref": context["ref"],
            "repository": context["repository"],
            "retention_days": context["retention_days"],
            "run_attempt": context["run_attempt"],
            "run_id": context["run_id"],
            "workflow": context["workflow"],
            "review_key": context["review_key"],
        }

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index_path = root / "index.json"
            context_path = root / "review-context.json"
            index_path.write_text(json.dumps(index), encoding="utf-8")
            context_path.write_text(json.dumps(context), encoding="utf-8")
            result = verify_context(
                index_path,
                context_path,
                expected_workflow="release",
                expected_run_id="43",
                expected_run_attempt="2",
                expected_repository="other/repository",
                expected_commit="def456",
                expected_ref="refs/heads/release",
                expected_event="pull_request",
                expected_retention_days="8",
            )

        self.assertFalse(result["valid"])
        self.assertIn(
            "review context workflow does not match expected workflow",
            result["errors"],
        )
        self.assertIn(
            "review context run_id does not match expected run ID",
            result["errors"],
        )
        self.assertIn(
            "review context run_attempt does not match expected run attempt",
            result["errors"],
        )
        self.assertIn(
            "review context repository does not match expected repository",
            result["errors"],
        )
        self.assertIn(
            "review context commit does not match expected commit",
            result["errors"],
        )
        self.assertIn(
            "review context ref does not match expected ref",
            result["errors"],
        )
        self.assertIn(
            "review context event does not match expected event",
            result["errors"],
        )
        self.assertIn(
            "review context retention_days does not match expected retention days",
            result["errors"],
        )


    def test_empty_context_metadata_is_rejected(self):
        metadata = self._metadata()
        context = build_review_context(metadata)
        index = {
            "artifact": context["artifact"],
            "checksum_manifest": context["checksum_manifest"],
            "commit": context["commit"],
            "event": context["event"],
            "files": ["review-context.json"],
            "ref": context["ref"],
            "repository": context["repository"],
            "retention_days": context["retention_days"],
            "run_attempt": context["run_attempt"],
            "run_id": context["run_id"],
            "workflow": context["workflow"],
            "review_key": context["review_key"],
        }
        context["run_id"] = ""

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index_path = root / "index.json"
            context_path = root / "review-context.json"
            index_path.write_text(json.dumps(index), encoding="utf-8")
            context_path.write_text(json.dumps(context), encoding="utf-8")
            result = verify_context(index_path, context_path)

        self.assertFalse(result["valid"])
        self.assertIn(
            "review context run_id metadata is required",
            result["errors"],
        )


    def test_context_key_drift_reports_missing_and_unexpected_fields(self):
        metadata = self._metadata()
        context = build_review_context(metadata)
        index = {
            "artifact": context["artifact"],
            "checksum_manifest": context["checksum_manifest"],
            "commit": context["commit"],
            "event": context["event"],
            "files": ["review-context.json"],
            "ref": context["ref"],
            "repository": context["repository"],
            "retention_days": context["retention_days"],
            "run_attempt": context["run_attempt"],
            "run_id": context["run_id"],
            "workflow": context["workflow"],
            "review_key": context["review_key"],
        }
        context.pop("workflow")
        context["forged"] = "value"

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index_path = root / "index.json"
            context_path = root / "review-context.json"
            index_path.write_text(json.dumps(index), encoding="utf-8")
            context_path.write_text(json.dumps(context), encoding="utf-8")
            result = verify_context(index_path, context_path)

        self.assertFalse(result["valid"])
        self.assertIn("review context missing fields: workflow", result["errors"])
        self.assertIn(
            "review context contains unexpected fields: forged",
            result["errors"],
        )


    def test_index_files_are_sorted_unique_and_include_context(self):
        metadata = self._metadata()
        context = build_review_context(metadata)

        for files, expected_error in (
            ([], "review index files must include review-context.json"),
            (["z.json", "review-context.json"], "review index files must be sorted"),
            (["review-context.json", "review-context.json"], "review index files must not contain duplicates"),
            (["bad name.json", "review-context.json"], "review index files must be non-empty and whitespace-free"),
            (["bad\u0000name.json", "review-context.json"], "review index files must not contain control characters"),
            ([r"bad\name.json", "review-context.json"], "review index files must not contain path separators"),
            (["bad" + chr(0x202E) + "name.json", "review-context.json"], "review index files must not contain Unicode format characters"),
            (["a" * (MAX_REVIEW_FILENAME_BYTES + 1), "review-context.json"], "review index files must not exceed 255 UTF-8 bytes"),
            (["Foo.json", "foo.json", "review-context.json"], "review index files must not collide ignoring case: Foo.json, foo.json"),
            (["nested/review-context.json"], "review index files must include review-context.json"),
        ):
            with self.subTest(files=files):
                index = {
                    "artifact": context["artifact"],
                    "checksum_manifest": context["checksum_manifest"],
                    "commit": context["commit"],
                    "event": context["event"],
                    "files": files,
                    "ref": context["ref"],
                    "repository": context["repository"],
                    "retention_days": context["retention_days"],
                    "run_attempt": context["run_attempt"],
                    "run_id": context["run_id"],
                    "workflow": context["workflow"],
                    "review_key": context["review_key"],
                }
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    index_path = root / "index.json"
                    context_path = root / "review-context.json"
                    index_path.write_text(json.dumps(index), encoding="utf-8")
                    context_path.write_text(json.dumps(context), encoding="utf-8")
                    result = verify_context(index_path, context_path)

                self.assertFalse(result["valid"])
                self.assertIn(expected_error, result["errors"])


    def test_symlinked_review_context_parent_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            index_path = root / "index.json"
            index_path.write_text("{}", encoding="utf-8")
            external = root / "external"
            external.mkdir()
            linked_parent = root / "linked"
            linked_parent.symlink_to(external, target_is_directory=True)
            result = verify_context(index_path, linked_parent / "review-context.json")

        self.assertFalse(result["valid"])
        self.assertIn("review context parent must not be symlink", result["errors"])


if __name__ == "__main__":
    unittest.main()







