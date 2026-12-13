import math
import unittest

from azure_sre_observability import (
    DeploymentVerdict,
    assess_burn_rate,
    render_slo_metrics,
)
from scripts.render_slo_burn import _labels


def _verdict(success_rate):
    return DeploymentVerdict(
        healthy=success_rate == 1.0,
        success_rate=success_rate,
        max_latency_ms=200,
        reasons=(),
    )


class SloBurnRateTests(unittest.TestCase):
    def test_perfect_strict_slo_has_no_burn(self):
        result = assess_burn_rate(_verdict(1.0), target_success_rate=1.0)

        self.assertEqual(result.severity, "healthy")
        self.assertEqual(result.burn_rate, 0.0)

    def test_two_percent_slo_with_twenty_five_percent_errors_warns(self):
        result = assess_burn_rate(_verdict(0.75), target_success_rate=0.95)

        self.assertAlmostEqual(result.burn_rate, 5.0)
        self.assertEqual(result.severity, "warning")
        self.assertAlmostEqual(result.error_budget_fraction, 0.05)

    def test_error_budget_remaining_is_exported(self):
        assessment = assess_burn_rate(_verdict(0.99), target_success_rate=0.95)

        self.assertAlmostEqual(assessment.error_budget_remaining_fraction, 0.8)
        self.assertAlmostEqual(
            assessment.as_dict()["error_budget_remaining_fraction"], 0.8
        )
        metrics = render_slo_metrics(assessment)
        self.assertIn("azure_slo_error_budget_remaining_fraction 0.8", metrics)

    def test_strict_slo_failure_is_critical_infinite_burn(self):
        result = assess_burn_rate(_verdict(0.5), target_success_rate=1.0)

        self.assertTrue(math.isinf(result.burn_rate))
        self.assertEqual(result.severity, "critical")
        metrics = render_slo_metrics(result)
        self.assertIn("azure_slo_burn_rate +Inf", metrics)
        self.assertIn("azure_slo_gate_hold 1", metrics)

    def test_metrics_have_stable_labels_and_severity_value(self):
        assessment = assess_burn_rate(_verdict(0.75), target_success_rate=0.95)

        metrics = render_slo_metrics(
            assessment,
            labels={"service": "orders", "environment": "prod\nblue"},
        )

        self.assertIn(
            'azure_slo_burn_rate{environment="prod\\nblue", service="orders"} 5',
            metrics,
        )
        self.assertIn(
            'azure_slo_burn_severity{environment="prod\\nblue", service="orders"} 1',
            metrics,
        )
        self.assertIn(
            'azure_slo_gate_hold{environment="prod\\nblue", service="orders"} 0',
            metrics,
        )
        self.assertIn(
            'azure_slo_target_success_rate{environment="prod\\nblue", service="orders"} 0.95',
            metrics,
        )

    def test_probe_count_is_exported(self):
        verdict = DeploymentVerdict(
            healthy=True,
            success_rate=1.0,
            max_latency_ms=200,
            reasons=(),
            probe_names=("readiness", "smoke"),
        )
        assessment = assess_burn_rate(verdict, target_success_rate=1.0)

        self.assertEqual(assessment.as_dict()["probe_names"], ["readiness", "smoke"])
        metrics = render_slo_metrics(assessment)
        self.assertIn("azure_slo_probe_count 2", metrics)

    def test_metric_labels_escape_carriage_returns(self):
        assessment = assess_burn_rate(_verdict(1.0), target_success_rate=1.0)

        metrics = render_slo_metrics(
            assessment,
            labels={"service": "orders\rblue"},
        )

        self.assertIn('service="orders\\rblue"', metrics)

    def test_metric_label_names_are_prometheus_identifiers(self):
        assessment = assess_burn_rate(_verdict(1.0), target_success_rate=1.0)

        with self.assertRaisesRegex(ValueError, "Prometheus identifier syntax"):
            render_slo_metrics(assessment, labels={"service.name": "orders"})

    def test_cli_metric_labels_reject_duplicates_and_invalid_names(self):
        with self.assertRaisesRegex(ValueError, "duplicate metric label"):
            _labels(["service=orders", "service=payments"])
        with self.assertRaisesRegex(ValueError, "not a Prometheus identifier"):
            _labels(["service.name=orders"])

    def test_metric_label_name_collision_is_rejected(self):
        assessment = assess_burn_rate(_verdict(1.0), target_success_rate=1.0)

        with self.assertRaisesRegex(ValueError, "duplicate SLO metric label"):
            render_slo_metrics(
                assessment,
                labels={True: "boolean", "True": "text"},
            )

    def test_profile_is_exported_with_target(self):
        assessment = assess_burn_rate(_verdict(1.0), target_success_rate=1.0)

        metrics = render_slo_metrics(assessment, policy_profile="production")

        self.assertIn(
            'azure_slo_target_success_rate{policy_profile="production"} 1',
            metrics,
        )

    def test_conflicting_profile_label_is_rejected(self):
        assessment = assess_burn_rate(_verdict(1.0), target_success_rate=1.0)

        with self.assertRaises(ValueError):
            render_slo_metrics(
                assessment,
                labels={"policy_profile": "staging"},
                policy_profile="production",
            )

    def test_non_finite_thresholds_are_rejected(self):
        assessment = _verdict(1.0)

        with self.assertRaisesRegex(ValueError, "warning_burn_rate must be finite"):
            assess_burn_rate(assessment, target_success_rate=0.95, warning_burn_rate=math.nan)
        with self.assertRaisesRegex(ValueError, "critical_burn_rate must be finite"):
            assess_burn_rate(assessment, target_success_rate=0.95, critical_burn_rate=math.inf)

    def test_invalid_thresholds_are_rejected(self):
        with self.assertRaises(ValueError):
            assess_burn_rate(_verdict(1.0), target_success_rate=0)
        with self.assertRaises(ValueError):
            assess_burn_rate(_verdict(1.0), target_success_rate=0.95, warning_burn_rate=3, critical_burn_rate=2)

    def test_non_finite_target_success_rate_is_rejected(self):
        for target in (math.nan, math.inf, -math.inf):
            with self.assertRaisesRegex(ValueError, "target_success_rate must be a finite number"):
                assess_burn_rate(_verdict(1.0), target_success_rate=target)


if __name__ == "__main__":
    unittest.main()

