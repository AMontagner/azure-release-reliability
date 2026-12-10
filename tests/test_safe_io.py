import math
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from azure_sre_observability.safe_io import (
    MAX_JSON_BYTES,
    _sync_parent_directory,
    read_json,
    write_json,
)


class SafeIoTests(unittest.TestCase):
    @unittest.skipUnless(
        hasattr(os, "O_DIRECTORY")
        and hasattr(os, "O_CLOEXEC")
        and hasattr(os, "O_NOFOLLOW"),
        "directory safety flags unavailable",
    )
    def test_sync_parent_directory_requests_safe_open_flags(self):
        with tempfile.TemporaryDirectory() as directory:
            original_open = os.open
            captured = {}

            def capture_flags(target, flags):
                captured["flags"] = flags
                return original_open(target, flags)

            with patch(
                "azure_sre_observability.safe_io.os.open",
                side_effect=capture_flags,
            ):
                _sync_parent_directory(Path(directory))

            self.assertTrue(captured["flags"] & os.O_CLOEXEC)
            self.assertTrue(captured["flags"] & os.O_NOFOLLOW)

    def test_reads_regular_json_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "evidence.json"
            path.write_text('{"healthy": true}', encoding="utf-8")
            self.assertEqual(read_json(path), {"healthy": True})

    def test_rejects_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "evidence.json"
            path.write_text('{"healthy": true, "healthy": false}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate key: healthy"):
                read_json(path)

    def test_rejects_nonstandard_numeric_constants(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "evidence.json"
            path.write_text('{"error_rate": NaN}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "non-standard constant: NaN"):
                read_json(path)

    def test_rejects_nonfinite_output_values(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "evidence.json"
            with self.assertRaises(ValueError):
                write_json(path, {"error_rate": math.inf})
            self.assertFalse(path.exists())

    def test_rejects_oversized_output(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "evidence.json"
            with self.assertRaisesRegex(ValueError, "evidence output exceeds"):
                write_json(path, {"payload": "x" * MAX_JSON_BYTES})
            self.assertFalse(path.exists())

    def test_rejects_symlinked_input(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "target.json"
            target.write_text("{}", encoding="utf-8")
            link = root / "link.json"
            link.symlink_to(target)
            with self.assertRaises(ValueError):
                read_json(link)

    @unittest.skipUnless(hasattr(os, "O_CLOEXEC"), "close-on-exec flag unavailable")
    def test_read_json_requests_close_on_exec(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "evidence.json"
            path.write_text("{}", encoding="utf-8")
            original_open = os.open
            captured = {}

            def capture_flags(target, flags):
                captured["flags"] = flags
                return original_open(target, flags)

            with patch("azure_sre_observability.safe_io.os.open", side_effect=capture_flags):
                self.assertEqual(read_json(path), {})

            self.assertTrue(captured["flags"] & os.O_CLOEXEC)

    def test_rejects_fifo_created_during_open_without_blocking(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "evidence.json"
            path.write_text("{}", encoding="utf-8")
            original_open = os.open

            def replace_with_fifo(target, flags):
                Path(target).unlink()
                os.mkfifo(target)
                return original_open(target, flags)

            with patch("azure_sre_observability.safe_io.os.open", side_effect=replace_with_fifo):
                with self.assertRaises(ValueError):
                    read_json(path)

    def test_rejects_fifo_input(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "evidence.json"
            os.mkfifo(path)
            with self.assertRaises(ValueError):
                read_json(path)

    def test_rejects_symlinked_parent(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "target"
            target.mkdir()
            (target / "evidence.json").write_text("{}", encoding="utf-8")
            linked_parent = root / "linked"
            linked_parent.symlink_to(target, target_is_directory=True)
            with self.assertRaises(ValueError):
                read_json(linked_parent / "evidence.json")

    def test_writes_regular_json_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "normalized.json"
            write_json(path, {"healthy": True})
            self.assertEqual(read_json(path), {"healthy": True})
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o644)

    def test_atomic_write_replaces_previous_payload_and_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "normalized.json"
            write_json(path, {"healthy": False})
            os.chmod(path, 0o640)
            write_json(path, {"healthy": True})
            self.assertEqual(read_json(path), {"healthy": True})
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o640)
            self.assertEqual(list(path.parent.glob(".normalized.json.*.tmp")), [])

    def test_rejects_symlinked_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "target.json"
            target.write_text("sentinel", encoding="utf-8")
            link = root / "link.json"
            link.symlink_to(target)
            with self.assertRaises(ValueError):
                write_json(link, {})

    def test_rejects_oversized_input(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "large.json"
            path.write_bytes(b"{" + b"a" * MAX_JSON_BYTES + b"}")
            with self.assertRaises(ValueError):
                read_json(path)


if __name__ == "__main__":
    unittest.main()
