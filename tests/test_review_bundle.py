import hashlib
import io
import os
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from scripts.verify_review_bundle import (
    MAX_REVIEW_FILE_BYTES,
    MAX_REVIEW_FILENAME_BYTES,
    MAX_REVIEW_INDEX_BYTES,
    MAX_REVIEW_MANIFEST_BYTES,
    MAX_REVIEW_FILES,
    main,
    verify_bundle,
)
from azure_sre_observability.review_identity import build_review_key


class ReviewBundleTests(unittest.TestCase):
    def _write_bundle(self, root: Path) -> None:
        index = {
            "artifact": "release-review-evidence",
            "checksum_manifest": "SHA256SUMS",
            "commit": "abc",
            "event": "push",
            "files": ["handoff.txt", "metrics.prom", "promotion-report.json", "review-context.json", "slo-diff.json"],
            "ref": "refs/heads/main",
            "repository": "AMontagner/azure-release-reliability",
            "retention_days": "7",
            "run_attempt": "1",
            "run_id": "42",
            "workflow": "verify",
        }
        index["review_key"] = build_review_key(index)
        files = {
            "index.json": json.dumps(index) + "\n",
            "handoff.txt": "rollback verified\n",
            "metrics.prom": "deployment_health 1\n",
            "promotion-report.json": "{}\n",
            "review-context.json": "{}\n",
            "slo-diff.json": "{}\n",
        }
        for name, content in files.items():
            (root / name).write_text(content, encoding="utf-8")
        lines = []
        for name in [
            "handoff.txt",
            "index.json",
            "metrics.prom",
            "promotion-report.json",
            "review-context.json",
            "slo-diff.json",
        ]:
            digest = hashlib.sha256((root / name).read_bytes()).hexdigest()
            lines.append(f"{digest}  {name}")
        (root / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def test_missing_review_key_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index = json.loads((root / "index.json").read_text(encoding="utf-8"))
            index.pop("review_key")
            (root / "index.json").write_text(
                json.dumps(index) + "\n",
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn("review index review_key metadata is required", result["errors"])

    def test_review_key_mismatch_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index = json.loads((root / "index.json").read_text(encoding="utf-8"))
            index["review_key"] = "0" * 64
            (root / "index.json").write_text(
                json.dumps(index) + "\n",
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn("review index review_key does not match metadata", result["errors"])

    def test_expected_repository_match_succeeds(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)

            result = verify_bundle(root, "AMontagner/azure-release-reliability")

        self.assertTrue(result["valid"])
        self.assertEqual(result["errors"], [])

    def test_expected_repository_mismatch_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)

            result = verify_bundle(root, "AMontagner/other-repository")

        self.assertFalse(result["valid"])
        self.assertIn(
            "review index repository does not match expected repository",
            result["errors"],
        )

    def test_expected_commit_and_ref_match_succeeds(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)

            result = verify_bundle(
                root,
                expected_commit="abc",
                expected_ref="refs/heads/main",
            )

        self.assertTrue(result["valid"])
        self.assertEqual(result["errors"], [])

    def test_expected_event_match_succeeds(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)

            result = verify_bundle(root, expected_event="push")

        self.assertTrue(result["valid"])
        self.assertEqual(result["errors"], [])

    def test_expected_event_mismatch_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)

            result = verify_bundle(root, expected_event="pull_request")

        self.assertFalse(result["valid"])
        self.assertIn(
            "review index event does not match expected event",
            result["errors"],
        )

    def test_expected_commit_or_ref_mismatch_fails_verification(self):
        for expected_commit, expected_ref, message in (
            ("def", "refs/heads/main", "review index commit does not match expected commit"),
            ("abc", "refs/heads/release", "review index ref does not match expected ref"),
        ):
            with self.subTest(expected_commit=expected_commit, expected_ref=expected_ref):
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    self._write_bundle(root)

                    result = verify_bundle(
                        root,
                        expected_commit=expected_commit,
                        expected_ref=expected_ref,
                    )

                self.assertFalse(result["valid"])
                self.assertIn(message, result["errors"])

    def test_valid_bundle_matches_index_and_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            result = verify_bundle(root)

        self.assertTrue(result["valid"])
        self.assertEqual(
            result["files"],
            [
                "handoff.txt",
                "index.json",
                "metrics.prom",
                "promotion-report.json",
                "review-context.json",
                "slo-diff.json",
            ],
        )
        self.assertEqual(result["errors"], [])

    def test_case_colliding_index_filenames_fail_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index = json.loads((root / "index.json").read_text(encoding="utf-8"))
            index["files"].append("Promotion-report.json")
            index["files"].sort()
            (root / "index.json").write_text(
                json.dumps(index) + "\n",
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn("index files must not collide ignoring case", result["errors"])

    def test_missing_required_file_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index = json.loads((root / "index.json").read_text(encoding="utf-8"))
            index["files"].remove("slo-diff.json")
            (root / "index.json").write_text(
                json.dumps(index) + "\n",
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "review index missing required files: slo-diff.json",
            result["errors"],
        )

    def test_missing_required_file_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index = json.loads((root / "index.json").read_text(encoding="utf-8"))
            index["files"].remove("slo-diff.json")
            (root / "index.json").write_text(
                json.dumps(index) + "\n",
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "review index missing required files: slo-diff.json",
            result["errors"],
        )

    def test_oversized_index_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index_path = root / "index.json"
            index_path.write_bytes(
                index_path.read_bytes()
                + b" " * (MAX_REVIEW_INDEX_BYTES + 1)
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            f"review index exceeds {MAX_REVIEW_INDEX_BYTES} bytes",
            result["errors"],
        )

    def test_non_regular_index_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            (root / "index.json").unlink()
            os.mkfifo(root / "index.json")

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn("review index must be a regular file", result["errors"])

    def test_non_regular_manifest_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            (root / "SHA256SUMS").unlink()
            os.mkfifo(root / "SHA256SUMS")

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "checksum manifest must be a regular file",
            result["errors"],
        )

    def test_oversized_repository_metadata_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index = json.loads((root / "index.json").read_text(encoding="utf-8"))
            index["repository"] = ("a" * 40) + "/azure-release-reliability"
            (root / "index.json").write_text(
                json.dumps(index) + "\n",
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "review index repository must use owner/name format",
            result["errors"],
        )

    def test_punctuation_bounded_repository_metadata_fails_verification(self):
        for repository in (
            "-AMontagner/azure-release-reliability",
            "AMontagner/azure-release-reliability-",
        ):
            with self.subTest(repository=repository):
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    self._write_bundle(root)
                    index = json.loads(
                        (root / "index.json").read_text(encoding="utf-8")
                    )
                    index["repository"] = repository
                    (root / "index.json").write_text(
                        json.dumps(index) + "\n",
                        encoding="utf-8",
                    )

                    result = verify_bundle(root)

                self.assertFalse(result["valid"])
                self.assertIn(
                    "review index repository must use owner/name format",
                    result["errors"],
                )

    def test_invalid_character_repository_metadata_fails_verification(self):
        for repository in (
            "AMontagner/azure$release",
            "AMontagner/azure/release",
        ):
            with self.subTest(repository=repository):
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    self._write_bundle(root)
                    index = json.loads(
                        (root / "index.json").read_text(encoding="utf-8")
                    )
                    index["repository"] = repository
                    (root / "index.json").write_text(
                        json.dumps(index) + "\n",
                        encoding="utf-8",
                    )

                    result = verify_bundle(root)

                self.assertFalse(result["valid"])
                self.assertIn(
                    "review index repository must use owner/name format",
                    result["errors"],
                )

    def test_invalid_repository_metadata_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index = json.loads((root / "index.json").read_text(encoding="utf-8"))
            index["repository"] = "azure-release-reliability"
            (root / "index.json").write_text(
                json.dumps(index) + "\n",
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "review index repository must use owner/name format",
            result["errors"],
        )

    def test_invalid_metadata_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index = json.loads((root / "index.json").read_text(encoding="utf-8"))
            index["artifact"] = "unexpected"
            (root / "index.json").write_text(
                json.dumps(index) + "\n",
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn("review index artifact name is invalid", result["errors"])

    def test_unexpected_index_metadata_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index = json.loads((root / "index.json").read_text(encoding="utf-8"))
            index["unexpected"] = "ignored"
            (root / "index.json").write_text(
                json.dumps(index) + "\n",
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "review index contains unexpected fields: unexpected",
            result["errors"],
        )

    def test_duplicate_index_entry_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index = json.loads((root / "index.json").read_text(encoding="utf-8"))
            index["files"].append("handoff.txt")
            (root / "index.json").write_text(
                json.dumps(index) + "\n",
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn("index files must not contain duplicates", result["errors"])

    def test_missing_retention_metadata_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index = json.loads((root / "index.json").read_text(encoding="utf-8"))
            index.pop("retention_days")
            (root / "index.json").write_text(
                json.dumps(index) + "\n",
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "review index retention_days metadata is required",
            result["errors"],
        )

    def test_invalid_retention_metadata_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index = json.loads((root / "index.json").read_text(encoding="utf-8"))
            index["retention_days"] = "91"
            (root / "index.json").write_text(
                json.dumps(index) + "\n",
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "review index retention_days must be between 1 and 90",
            result["errors"],
        )

    def test_missing_run_attempt_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index = json.loads((root / "index.json").read_text(encoding="utf-8"))
            index.pop("run_attempt")
            (root / "index.json").write_text(
                json.dumps(index) + "\n",
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "review index run_attempt metadata is required",
            result["errors"],
        )

    def test_invalid_run_attempt_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index = json.loads((root / "index.json").read_text(encoding="utf-8"))
            index["run_attempt"] = "0"
            (root / "index.json").write_text(
                json.dumps(index) + "\n",
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "review index run_attempt must be a positive integer",
            result["errors"],
        )

    def test_missing_provenance_metadata_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index = json.loads((root / "index.json").read_text(encoding="utf-8"))
            index.pop("run_id")
            (root / "index.json").write_text(
                json.dumps(index) + "\n",
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn("review index run_id metadata is required", result["errors"])

    def test_manifest_path_entry_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            manifest = (root / "SHA256SUMS").read_text(encoding="utf-8")
            (root / "SHA256SUMS").write_text(
                manifest.replace("  handoff.txt", "  ../handoff.txt"),
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "checksum manifest entries must not contain paths",
            result["errors"],
        )

    def test_absolute_manifest_path_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            manifest = (root / "SHA256SUMS").read_text(encoding="utf-8")
            (root / "SHA256SUMS").write_text(
                manifest.replace("  handoff.txt", f"  {root / 'handoff.txt'}"),
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "checksum manifest entries must not contain paths",
            result["errors"],
        )

    def test_duplicate_manifest_entry_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            manifest = (root / "SHA256SUMS").read_text(encoding="utf-8")
            handoff = next(line for line in manifest.splitlines() if line.endswith("  handoff.txt"))
            (root / "SHA256SUMS").write_text(
                manifest + handoff + "\n",
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn("checksum manifest contains duplicate entries", result["errors"])

    def test_unindexed_file_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            (root / "debug.log").write_text("untracked evidence\n", encoding="utf-8")

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "review bundle contains unindexed files: debug.log",
            result["errors"],
        )

    def test_empty_manifest_filename_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            manifest = (root / "SHA256SUMS").read_text(encoding="utf-8")
            digest, _, name = next(
                line.partition("  ")
                for line in manifest.splitlines()
                if line.endswith("  handoff.txt")
            )
            (root / "SHA256SUMS").write_text(
                manifest.replace(f"{digest}  {name}", f"{digest}  "),
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "checksum manifest file names must be non-empty and whitespace-free",
            result["errors"],
        )

    def test_whitespace_manifest_filename_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            manifest = (root / "SHA256SUMS").read_text(encoding="utf-8")
            (root / "SHA256SUMS").write_text(
                manifest.replace("  handoff.txt", "  handoff file.txt"),
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "checksum manifest file names must be non-empty and whitespace-free",
            result["errors"],
        )

    def test_symlinked_file_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            outside = root / "outside.txt"
            outside.write_text("deployment_health 1\n", encoding="utf-8")
            (root / "metrics.prom").unlink()
            os.symlink(outside, root / "metrics.prom")

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn("symlink review file: metrics.prom", result["errors"])

    def test_non_regular_review_file_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            (root / "metrics.prom").unlink()
            os.mkfifo(root / "metrics.prom")

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn("missing review file: metrics.prom", result["errors"])

    def test_invalid_manifest_digest_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            manifest = (root / "SHA256SUMS").read_text(encoding="utf-8")
            digest, _, name = next(
                line.partition("  ")
                for line in manifest.splitlines()
                if line.endswith("  handoff.txt")
            )
            (root / "SHA256SUMS").write_text(
                manifest.replace(f"{digest}  {name}", f"not-a-digest  {name}"),
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "checksum manifest digests must be lowercase SHA-256",
            result["errors"],
        )

    def test_malformed_manifest_line_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            manifest = (root / "SHA256SUMS").read_text(encoding="utf-8")
            (root / "SHA256SUMS").write_text(
                manifest + "malformed line\n",
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "checksum manifest lines must use SHA-256 format",
            result["errors"],
        )

    def test_non_utf8_index_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            (root / "index.json").write_bytes(b"\xff")

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertTrue(any("decode" in error for error in result["errors"]))

    def test_non_utf8_manifest_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            (root / "SHA256SUMS").write_bytes(b"\xff")

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertTrue(any("decode" in error for error in result["errors"]))

    def test_oversized_manifest_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            (root / "SHA256SUMS").write_bytes(
                b"x" * (MAX_REVIEW_MANIFEST_BYTES + 1)
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            f"checksum manifest exceeds {MAX_REVIEW_MANIFEST_BYTES} bytes",
            result["errors"],
        )

    def test_oversized_file_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            (root / "metrics.prom").write_bytes(b"x" * (MAX_REVIEW_FILE_BYTES + 1))

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            f"review file exceeds {MAX_REVIEW_FILE_BYTES} bytes: metrics.prom",
            result["errors"],
        )

    def test_tampered_file_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            (root / "metrics.prom").write_text("deployment_health 0\n", encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                status = main(str(root))
            result = json.loads(output.getvalue())

        self.assertEqual(status, 1)
        self.assertFalse(result["valid"])
        self.assertIn("checksum mismatch: metrics.prom", result["errors"])


    def test_expected_run_metadata_match_succeeds(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)

            result = verify_bundle(
                root,
                expected_workflow="verify",
                expected_run_id="42",
                expected_run_attempt="1",
            )

        self.assertTrue(result["valid"])
        self.assertEqual(result["errors"], [])

    def test_expected_run_metadata_mismatch_fails_verification(self):
        cases = (
            ("expected_workflow", "release", "review index workflow does not match expected workflow"),
            ("expected_run_id", "43", "review index run_id does not match expected run ID"),
            ("expected_run_attempt", "2", "review index run_attempt does not match expected run attempt"),
        )
        for field, value, message in cases:
            with self.subTest(field=field):
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    self._write_bundle(root)
                    result = verify_bundle(root, **{field: value})

                self.assertFalse(result["valid"])
                self.assertIn(message, result["errors"])


    def test_duplicate_index_key_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index_path = root / "index.json"
            index_text = index_path.read_text(encoding="utf-8").rstrip()
            index_path.write_text(
                index_text[:-1]
                + ", "
                + chr(34)
                + "workflow"
                + chr(34)
                + ": "
                + chr(34)
                + "forged"
                + chr(34)
                + "}\n",
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "review JSON contains duplicate key: workflow",
            result["errors"],
        )


    def test_index_file_count_limit_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index_path = root / "index.json"
            index = json.loads(index_path.read_text(encoding="utf-8"))
            index["files"] = [
                "promotion-report.json",
                "review-context.json",
                "slo-diff.json",
            ] + [
                "extra-index-" + str(number) + ".json"
                for number in range(MAX_REVIEW_FILES)
            ]
            index_path.write_text(json.dumps(index), encoding="utf-8")

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            f"review index contains more than {MAX_REVIEW_FILES} files",
            result["errors"],
        )

    def test_manifest_file_count_limit_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            manifest_path = root / "SHA256SUMS"
            extra_lines = [
                ("0" * 64) + "  extra-manifest-" + str(number)
                for number in range(MAX_REVIEW_FILES)
            ]
            manifest_path.write_text(
                manifest_path.read_text(encoding="utf-8")
                + "\n".join(extra_lines)
                + "\n",
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            f"checksum manifest contains more than {MAX_REVIEW_FILES} files",
            result["errors"],
        )


    def test_index_file_order_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index_path = root / "index.json"
            index = json.loads(index_path.read_text(encoding="utf-8"))
            index["files"] = list(reversed(index["files"]))
            index_path.write_text(json.dumps(index), encoding="utf-8")

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn("review index files must be sorted", result["errors"])

    def test_manifest_file_order_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            manifest_path = root / "SHA256SUMS"
            lines = manifest_path.read_text(encoding="utf-8").splitlines()
            manifest_path.write_text(
                "\n".join(reversed(lines)) + "\n",
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn("checksum manifest entries must be sorted", result["errors"])


    def test_whitespace_index_filename_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index_path = root / "index.json"
            index = json.loads(index_path.read_text(encoding="utf-8"))
            index["files"][0] = " handoff.txt"
            index_path.write_text(json.dumps(index), encoding="utf-8")

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "index files must be non-empty and whitespace-free",
            result["errors"],
        )


    def test_backslash_index_filename_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index_path = root / "index.json"
            index = json.loads(index_path.read_text(encoding="utf-8"))
            index["files"][0] = r"bad\name.txt"
            index_path.write_text(json.dumps(index), encoding="utf-8")

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "index files must not contain path separators",
            result["errors"],
        )


    def test_backslash_manifest_filename_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            manifest_path = root / "SHA256SUMS"
            manifest = manifest_path.read_text(encoding="utf-8")
            digest, _, name = next(
                line.partition("  ")
                for line in manifest.splitlines()
                if line.endswith("  handoff.txt")
            )
            manifest_path.write_text(
                manifest.replace(f"{digest}  {name}", f"{digest}  " + r"bad\name.txt"),
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "checksum manifest file names must not contain path separators",
            result["errors"],
        )


    def test_unicode_format_index_filename_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index_path = root / "index.json"
            index = json.loads(index_path.read_text(encoding="utf-8"))
            index["files"][0] = "bad" + chr(0x202E) + "name.txt"
            index_path.write_text(json.dumps(index), encoding="utf-8")

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "index files must not contain Unicode format characters",
            result["errors"],
        )


    def test_unicode_format_manifest_filename_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            manifest_path = root / "SHA256SUMS"
            manifest = manifest_path.read_text(encoding="utf-8")
            digest, _, name = next(
                line.partition("  ")
                for line in manifest.splitlines()
                if line.endswith("  handoff.txt")
            )
            replacement = "bad" + chr(0x202E) + "name.txt"
            manifest_path.write_text(
                manifest.replace(f"{digest}  {name}", f"{digest}  {replacement}"),
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "checksum manifest file names must not contain Unicode format characters",
            result["errors"],
        )


    def test_invalid_run_id_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index_path = root / "index.json"
            index = json.loads(index_path.read_text(encoding="utf-8"))
            index["run_id"] = "0"
            index_path.write_text(json.dumps(index), encoding="utf-8")

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "review index run_id must be a positive integer",
            result["errors"],
        )


    def test_symlinked_bundle_directory_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "bundle-target"
            target.mkdir()
            self._write_bundle(target)
            bundle_link = root / "bundle-link"
            bundle_link.symlink_to(target, target_is_directory=True)

            result = verify_bundle(bundle_link)

        self.assertFalse(result["valid"])
        self.assertIn(
            "review bundle directory must not be a symlink",
            result["errors"],
        )

    def test_oversized_index_filename_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index_path = root / "index.json"
            index = json.loads(index_path.read_text(encoding="utf-8"))
            index["files"][0] = "a" * (MAX_REVIEW_FILENAME_BYTES + 1)
            index_path.write_text(json.dumps(index), encoding="utf-8")

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            f"index files must not exceed {MAX_REVIEW_FILENAME_BYTES} UTF-8 bytes",
            result["errors"],
        )

    def test_oversized_manifest_filename_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            manifest_path = root / "SHA256SUMS"
            manifest = manifest_path.read_text(encoding="utf-8")
            digest, _, name = next(
                line.partition("  ")
                for line in manifest.splitlines()
                if line.endswith("  handoff.txt")
            )
            oversized = "a" * (MAX_REVIEW_FILENAME_BYTES + 1)
            manifest_path.write_text(
                manifest.replace(f"{digest}  {name}", f"{digest}  {oversized}"),
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            f"checksum manifest file names must not exceed {MAX_REVIEW_FILENAME_BYTES} UTF-8 bytes",
            result["errors"],
        )

    def test_symlinked_file_parent_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            external = root / "external"
            external.mkdir()
            bundle = external / "bundle"
            bundle.mkdir()
            self._write_bundle(bundle)
            link = root / "link"
            link.symlink_to(external, target_is_directory=True)

            result = verify_bundle(link / "bundle")

        self.assertFalse(result["valid"])
        self.assertIn("review index parent must not be symlink", result["errors"])

    def test_control_character_index_filename_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            index_path = root / "index.json"
            index = json.loads(index_path.read_text(encoding="utf-8"))
            index["files"][0] = "handoff\u0000.txt"
            index_path.write_text(json.dumps(index), encoding="utf-8")

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "index files must not contain control characters",
            result["errors"],
        )

    def test_control_character_manifest_filename_fails_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_bundle(root)
            manifest_path = root / "SHA256SUMS"
            manifest = manifest_path.read_text(encoding="utf-8")
            digest, _, name = next(
                line.partition("  ")
                for line in manifest.splitlines()
                if line.endswith("  handoff.txt")
            )
            manifest_path.write_text(
                manifest.replace(
                    f"{digest}  {name}",
                    f"{digest}  handoff\u0000.txt",
                ),
                encoding="utf-8",
            )

            result = verify_bundle(root)

        self.assertFalse(result["valid"])
        self.assertIn(
            "checksum manifest file names must not contain control characters",
            result["errors"],
        )


if __name__ == "__main__":
    unittest.main()


