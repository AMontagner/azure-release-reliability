import io
import os
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts.build_review_index import (
    MAX_REVIEW_FILENAME_BYTES,
    build_review_index,
    main,
)


class ReviewIndexTests(unittest.TestCase):
    def test_missing_review_directory_fails_index_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "missing"

            with self.assertRaisesRegex(
                ValueError,
                "review index directory must be a directory",
            ):
                build_review_index(
                    root,
                    commit="abc123",
                    run_id="42",
                    workflow="verify",
                    event="push",
                    ref="refs/heads/main",
                    repository="AMontagner/azure-release-reliability",
                    retention_days="7",
                    run_attempt="1",
                )

    def test_symlinked_review_directory_fails_index_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "target"
            target.mkdir()
            link = root / "link"
            link.symlink_to(target, target_is_directory=True)

            with self.assertRaisesRegex(
                ValueError,
                "review index directory must not be symlink",
            ):
                build_review_index(
                    link,
                    commit="abc123",
                    run_id="42",
                    workflow="verify",
                    event="push",
                    ref="refs/heads/main",
                    repository="AMontagner/azure-release-reliability",
                    retention_days="7",
                    run_attempt="1",
                )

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
                event="push",
                ref="refs/heads/main",
                repository="AMontagner/azure-release-reliability",
                retention_days="7",
                run_attempt="1",
            )

        self.assertEqual(
            payload,
            {
                "artifact": "release-review-evidence",
                "checksum_manifest": "SHA256SUMS",
                "commit": "abc123",
                "event": "push",
                "files": ["promotion-report.json", "timeline-metrics.prom"],
                "ref": "refs/heads/main",
                "repository": "AMontagner/azure-release-reliability",
                "retention_days": "7",
                "run_attempt": "1",
                "run_id": "42",
                "workflow": "verify",
                "review_key": "a0a461fadab7168390e94475a15a0c7316833551594f42c9127fd2d0028e0a02",
            },
        )

    def test_padded_metadata_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaisesRegex(
                ValueError,
                "review context fields must not be padded: commit",
            ):
                build_review_index(
                    root,
                    commit=" abc123",
                    run_id="42",
                    workflow="verify",
                    event="push",
                    ref="refs/heads/main",
                    repository="AMontagner/azure-release-reliability",
                    retention_days="7",
                    run_attempt="1",
                )

    def test_symlinked_index_output_parent_fails_main(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            review_dir = root / "review"
            review_dir.mkdir()
            external = root / "external"
            external.mkdir()
            link = root / "link"
            link.symlink_to(external, target_is_directory=True)
            output = link / "index.json"

            stdout = io.StringIO()
            with redirect_stdout(stdout):
                result = main(
                    str(review_dir),
                    output_path=str(output),
                    commit="abc123",
                    run_id="42",
                    workflow="verify",
                    event="push",
                    ref="refs/heads/main",
                    repository="AMontagner/azure-release-reliability",
                    retention_days="7",
                    run_attempt="1",
                )

            self.assertEqual(result, 2)
            self.assertFalse((external / "index.json").exists())
            self.assertIn("review index output parent must not be symlink", stdout.getvalue())


    def test_non_regular_index_output_fails_main(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            review_dir = root / "review"
            review_dir.mkdir()
            output = root / "index.pipe"
            os.mkfifo(output)

            stdout = io.StringIO()
            with redirect_stdout(stdout):
                result = main(
                    str(review_dir),
                    output_path=str(output),
                    commit="abc123",
                    run_id="42",
                    workflow="verify",
                    event="push",
                    ref="refs/heads/main",
                    repository="AMontagner/azure-release-reliability",
                    retention_days="7",
                    run_attempt="1",
                )

            self.assertEqual(result, 2)
            self.assertIn("review index output must be a regular file", stdout.getvalue())

    def test_symlinked_file_fails_index_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "target.json"
            target.write_text("{}\n", encoding="utf-8")
            (root / "review-context.json").symlink_to(target)

            with self.assertRaisesRegex(
                ValueError,
                "review index cannot include symlink: review-context.json",
            ):
                build_review_index(
                    root,
                    commit="abc123",
                    run_id="42",
                    workflow="verify",
                    event="push",
                    ref="refs/heads/main",
                    repository="AMontagner/azure-release-reliability",
                    retention_days="7",
                    run_attempt="1",
                )

    def test_whitespace_filename_fails_index_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "bad name.json").write_text("{}\n", encoding="utf-8")

            with self.assertRaisesRegex(
                ValueError,
                "review index file names must be non-empty and whitespace-free",
            ):
                build_review_index(
                    root,
                    commit="abc123",
                    run_id="42",
                    workflow="verify",
                    event="push",
                    ref="refs/heads/main",
                    repository="AMontagner/azure-release-reliability",
                    retention_days="7",
                    run_attempt="1",
                )

    def test_control_character_filename_fails_index_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bad_name = "bad" + chr(10) + "name.json"
            (root / bad_name).write_text("{}\\n", encoding="utf-8")

            with self.assertRaisesRegex(
                ValueError,
                "review index file names must not contain control characters",
            ):
                build_review_index(
                    root,
                    commit="abc123",
                    run_id="42",
                    workflow="verify",
                    event="push",
                    ref="refs/heads/main",
                    repository="AMontagner/azure-release-reliability",
                    retention_days="7",
                    run_attempt="1",
                )

    def test_backslash_filename_fails_index_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bad_name = r"bad\name.json"
            (root / bad_name).write_text("{}\n", encoding="utf-8")

            with self.assertRaisesRegex(
                ValueError,
                "review index file names must not contain path separators",
            ):
                build_review_index(
                    root,
                    commit="abc123",
                    run_id="42",
                    workflow="verify",
                    event="push",
                    ref="refs/heads/main",
                    repository="AMontagner/azure-release-reliability",
                    retention_days="7",
                    run_attempt="1",
                )

    def test_oversized_filename_fails_index_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            class OversizedEntry:
                name = "a" * (MAX_REVIEW_FILENAME_BYTES + 1)

                def is_symlink(self):
                    return False

                def is_dir(self):
                    return False

                def is_file(self):
                    return True

            with patch.object(Path, "iterdir", return_value=[OversizedEntry()]):
                with self.assertRaisesRegex(
                    ValueError,
                    "review index file names must not exceed 255 UTF-8 bytes",
                ):
                    build_review_index(
                        root,
                        commit="abc123",
                        run_id="42",
                        workflow="verify",
                        event="push",
                        ref="refs/heads/main",
                        repository="AMontagner/azure-release-reliability",
                        retention_days="7",
                        run_attempt="1",
                    )

    def test_unicode_format_filename_fails_index_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bad_name = "bad" + chr(0x202E) + "name.json"
            (root / bad_name).write_text("{}\n", encoding="utf-8")

            with self.assertRaisesRegex(
                ValueError,
                "review index file names must not contain Unicode format characters",
            ):
                build_review_index(
                    root,
                    commit="abc123",
                    run_id="42",
                    workflow="verify",
                    event="push",
                    ref="refs/heads/main",
                    repository="AMontagner/azure-release-reliability",
                    retention_days="7",
                    run_attempt="1",
                )

    def test_nested_directory_fails_index_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "nested").mkdir()

            with self.assertRaisesRegex(
                ValueError,
                "review index cannot include directory: nested",
            ):
                build_review_index(
                    root,
                    commit="abc123",
                    run_id="42",
                    workflow="verify",
                    event="push",
                    ref="refs/heads/main",
                    repository="AMontagner/azure-release-reliability",
                    retention_days="7",
                    run_attempt="1",
                )

    def test_non_regular_entry_fails_index_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            os.mkfifo(root / "review.pipe")

            with self.assertRaisesRegex(
                ValueError,
                "review index cannot include non-regular entry: review.pipe",
            ):
                build_review_index(
                    root,
                    commit="abc123",
                    run_id="42",
                    workflow="verify",
                    event="push",
                    ref="refs/heads/main",
                    repository="AMontagner/azure-release-reliability",
                    retention_days="7",
                    run_attempt="1",
                )

    def test_case_colliding_filenames_fail_index_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "Report.json").write_text("{}\n", encoding="utf-8")
            (root / "report.json").write_text("{}\n", encoding="utf-8")

            with self.assertRaisesRegex(
                ValueError,
                "review index file names must not collide ignoring case: Report.json, report.json",
            ):
                build_review_index(
                    root,
                    commit="abc123",
                    run_id="42",
                    workflow="verify",
                    event="push",
                    ref="refs/heads/main",
                    repository="AMontagner/azure-release-reliability",
                    retention_days="7",
                    run_attempt="1",
                )

    def test_oversized_review_directory_fails_index_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for index in range(129):
                (root / f"evidence-{index:03d}.json").write_text(
                    "{}\n",
                    encoding="utf-8",
                )

            with self.assertRaisesRegex(
                ValueError,
                "review index contains more than 128 files",
            ):
                build_review_index(
                    root,
                    commit="abc123",
                    run_id="42",
                    workflow="verify",
                    event="push",
                    ref="refs/heads/main",
                    repository="AMontagner/azure-release-reliability",
                    retention_days="7",
                    run_attempt="1",
                )

    def test_symlinked_index_output_fails_main(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            external = root / "external-index.json"
            external.write_text("untouched\n", encoding="utf-8")
            (root / "index.json").symlink_to(external)

            stdout = io.StringIO()
            with redirect_stdout(stdout):
                result = main(
                    str(root),
                    None,
                    "commit-sha",
                    "run-id",
                    "workflow-name",
                    "workflow-event",
                    "refs/heads/main",
                    "AMontagner/azure-release-reliability",
                    "7",
                    "1",
                )

            self.assertEqual(result, 2)
            self.assertEqual(external.read_text(encoding="utf-8"), "untouched\n")
            self.assertIn("review index output must not be symlink", stdout.getvalue())

    def test_main_persists_sorted_index(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "z-last.json").write_text("{}\n", encoding="utf-8")
            (root / "a-first.json").write_text("{}\n", encoding="utf-8")
            (root / "SHA256SUMS").write_text("stale manifest\n", encoding="utf-8")
            output = root / "nested" / "index.json"
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                result = main(
                    str(root),
                    str(output),
                    "commit-sha",
                    "run-id",
                    "workflow-name",
                    "workflow-event",
                    "refs/pull/7/merge",
                    "AMontagner/azure-release-reliability",
                    "7",
                    "1",
                )

            self.assertEqual(result, 0)
            persisted = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(persisted["files"], ["a-first.json", "z-last.json"])
            self.assertEqual(persisted["commit"], "commit-sha")
            output_payload = json.loads(stdout.getvalue())
            self.assertEqual(output_payload["workflow"], "workflow-name")
            self.assertEqual(output_payload["event"], "workflow-event")
            self.assertEqual(output_payload["ref"], "refs/pull/7/merge")
            self.assertEqual(output_payload["repository"], "AMontagner/azure-release-reliability")
            self.assertEqual(output_payload["run_attempt"], "1")
            self.assertEqual(len(output_payload["review_key"]), 64)


if __name__ == "__main__":
    unittest.main()



