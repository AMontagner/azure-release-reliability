import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path


_SCRIPT = Path(__file__).parents[1] / "scripts" / "verify_deployment.py"
_SPEC = importlib.util.spec_from_file_location("verify_deployment", _SCRIPT)
_VERIFY = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_VERIFY)


class EmbeddedProfileTests(unittest.TestCase):
    def test_evidence_profile_supplies_omitted_thresholds(self):
        payload = {
            "schema_version": "1.0",
            "policy": {"profile": "staging"},
            "probes": [
                {
                    "name": "readiness",
                    "status": "pass",
                    "latency_ms": 600,
                    "threshold_ms": 900,
                }
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "evidence.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                result = _VERIFY.main(str(path))
        self.assertEqual(result, 0)
        summary = json.loads(output.getvalue())
        self.assertTrue(summary["healthy"])
        self.assertEqual(summary["policy"]["profile"], "staging")
        self.assertEqual(summary["policy"]["min_success_rate"], 0.95)
        self.assertEqual(summary["policy"]["max_latency_ms"], 750)

    def test_cli_profile_overrides_evidence_profile(self):
        payload = {
            "schema_version": "1.0",
            "policy": {"profile": "staging"},
            "probes": [
                {
                    "name": "readiness",
                    "status": "pass",
                    "latency_ms": 600,
                    "threshold_ms": 900,
                }
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "evidence.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                result = _VERIFY.main(str(path), "production")
        self.assertEqual(result, 1)
        self.assertEqual(json.loads(output.getvalue())["policy"]["profile"], "production")

    def test_weaker_explicit_policy_is_rejected(self):
        payload = {
            "schema_version": "1.0",
            "policy": {"profile": "production", "max_latency_ms": 900},
            "probes": [
                {
                    "name": "readiness",
                    "status": "pass",
                    "latency_ms": 600,
                    "threshold_ms": 900,
                }
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "evidence.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                result = _VERIFY.main(str(path))
        self.assertEqual(result, 2)
        self.assertIn("policy drift", json.loads(output.getvalue())["error"])


if __name__ == "__main__":
    unittest.main()
