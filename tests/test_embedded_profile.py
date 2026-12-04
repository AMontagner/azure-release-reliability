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
        self.assertTrue(json.loads(output.getvalue())["healthy"])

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
            with redirect_stdout(io.StringIO()):
                result = _VERIFY.main(str(path), "production")
        self.assertEqual(result, 1)


if __name__ == "__main__":
    unittest.main()
