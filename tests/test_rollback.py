import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from azure_sre_observability import (
    DeploymentVerdict,
    render_rollback_metrics,
    verify_rollback,
)


_SCRIPT = Path(__file__).parents[1] / "scripts" / "verify_rollback.py"
_SPEC = importlib.util.spec_from_file_location("verify_rollback_cli", _SCRIPT)
_VERIFY = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_VERIFY)


def _verdict(healthy, probe_names=()):
    return DeploymentVerdict(
        healthy=healthy,
        success_rate=1.0 if healthy else 0.5,
        max_latency_ms=200 if healthy else 900,
        reasons=() if healthy else ("probe failed",),
        probe_names=tuple(probe_names),
    )


class RollbackVerificationTests(unittest.TestCase):
    def test_healthy_baseline_and_target_are_verified(self):
        result = verify_rollback(_verdict(True), _verdict(True))

        self.assertTrue(result.verified)
        self.assertEqual(result.reasons, ())
        self.assertTrue(result.as_dict()["rollback_healthy"])

    def test_unhealthy_target_requires_follow_up(self):
        result = verify_rollback(_verdict(True), _verdict(False))

        self.assertFalse(result.verified)
        self.assertEqual(result.reasons, ("rollback target evidence is unhealthy",))

    def test_unhealthy_baseline_is_not_a_valid_comparison(self):
        result = verify_rollback(_verdict(False), _verdict(True))

        self.assertFalse(result.verified)
        self.assertEqual(result.reasons, ("stable revision evidence is unhealthy",))

    def test_duplicate_rollback_probe_names_are_not_verified(self):
        result = verify_rollback(
            _verdict(True, ("readiness", "smoke")),
            _verdict(True, ("readiness", "smoke", "smoke")),
        )

        self.assertFalse(result.verified)
        self.assertEqual(
            result.reasons,
            ("rollback probe coverage changed: unexpected=smoke",),
        )

    def test_missing_rollback_probe_names_are_not_verified(self):
        result = verify_rollback(
            _verdict(True, ("readiness", "smoke")),
            _verdict(True),
        )

        self.assertFalse(result.verified)
        self.assertEqual(
            result.reasons,
            ("rollback probe coverage changed: missing=readiness,smoke",),
        )

    def test_rollback_probe_coverage_change_is_not_verified(self):
        result = verify_rollback(
            _verdict(True, ("readiness", "smoke")),
            _verdict(True, ("readiness",)),
        )

        self.assertFalse(result.verified)
        self.assertEqual(
            result.reasons,
            ("rollback probe coverage changed: missing=smoke",),
        )

    def test_rollback_metrics_expose_recovery_state(self):
        metrics = render_rollback_metrics(
            verify_rollback(_verdict(True), _verdict(False)),
            labels={"service": "orders", "environment": "prod\nblue"},
            policy_profile="production",
        )

        self.assertIn(
            'azure_rollback_verified{environment="prod\\nblue", policy_profile="production", service="orders"} 0',
            metrics,
        )
        self.assertIn(
            'azure_rollback_target_healthy{environment="prod\\nblue", policy_profile="production", service="orders"} 0',
            metrics,
        )
        self.assertIn(
            'azure_rollback_follow_up_required{environment="prod\\nblue", policy_profile="production", service="orders"} 1',
            metrics,
        )

    def test_rollback_reason_count_is_exported(self):
        metrics = render_rollback_metrics(
            verify_rollback(
                _verdict(True, ("readiness", "smoke")),
                _verdict(True, ("readiness",)),
            )
        )

        self.assertIn("azure_rollback_reason_count 1", metrics)

    def test_rollback_metrics_escape_carriage_return(self):
        metrics = render_rollback_metrics(
            verify_rollback(_verdict(True), _verdict(False)),
            labels={"environment": "prod\rblue"},
        )

        self.assertIn('environment="prod\\rblue"', metrics)

    def test_invalid_rollback_label_name_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "invalid Prometheus label name"):
            render_rollback_metrics(
                verify_rollback(_verdict(True), _verdict(True)),
                labels={"deployment.env": "prod"},
            )

    def test_duplicate_rollback_label_name_is_rejected(self):
        with self.assertRaises(ValueError):
            render_rollback_metrics(
                verify_rollback(_verdict(True), _verdict(True)),
                labels={1: "numeric", "1": "text"},
            )

    def test_conflicting_rollback_profile_label_is_rejected(self):
        result = verify_rollback(_verdict(True), _verdict(True))
        with self.assertRaises(ValueError):
            render_rollback_metrics(
                result,
                labels={"policy_profile": "staging"},
                policy_profile="production",
            )

    def test_cli_reports_matching_policy_profile(self):
        evidence = {
            "schema_version": "1.0",
            "policy": {"profile": "production"},
            "probes": [
                {
                    "name": "ready",
                    "status": "pass",
                    "latency_ms": 100,
                    "threshold_ms": 200,
                }
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            stable_path = Path(directory) / "stable.json"
            rollback_path = Path(directory) / "rollback.json"
            stable_path.write_text(json.dumps(evidence), encoding="utf-8")
            rollback_path.write_text(json.dumps(evidence), encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                result = _VERIFY.main(str(stable_path), str(rollback_path))
        self.assertEqual(result, 0)
        self.assertEqual(json.loads(output.getvalue())["policy_profile"], "production")

    def test_cli_rejects_mismatched_policy_profiles(self):
        def evidence(profile):
            return {
                "schema_version": "1.0",
                "policy": {"profile": profile},
                "probes": [
                    {
                        "name": "ready",
                        "status": "pass",
                        "latency_ms": 100,
                        "threshold_ms": 200,
                    }
                ],
            }

        with tempfile.TemporaryDirectory() as directory:
            stable_path = Path(directory) / "stable.json"
            rollback_path = Path(directory) / "rollback.json"
            stable_path.write_text(json.dumps(evidence("production")), encoding="utf-8")
            rollback_path.write_text(json.dumps(evidence("staging")), encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                result = _VERIFY.main(str(stable_path), str(rollback_path))
        self.assertEqual(result, 2)
        self.assertIn("profiles differ", json.loads(output.getvalue())["error"])


if __name__ == "__main__":
    unittest.main()
