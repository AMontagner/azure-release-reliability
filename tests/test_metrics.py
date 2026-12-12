import unittest

from azure_sre_observability import DeploymentVerdict, render_prometheus_metrics


class MetricsTests(unittest.TestCase):
    def test_healthy_metrics_include_sorted_escaped_labels(self):
        verdict = DeploymentVerdict(
            healthy=True,
            success_rate=1.0,
            max_latency_ms=211,
            reasons=(),
        )

        metrics = render_prometheus_metrics(
            verdict,
            labels={"service": "orders", "environment": "prod\nblue"},
        )

        self.assertIn(
            'azure_deployment_health{environment="prod\\nblue", service="orders"} 1',
            metrics,
        )
        self.assertIn(
            'azure_deployment_success_rate{environment="prod\\nblue", service="orders"} 1',
            metrics,
        )
        self.assertIn(
            'azure_deployment_rollback_recommended{environment="prod\\nblue", service="orders"} 0',
            metrics,
        )

    def test_probe_count_is_exported(self):
        verdict = DeploymentVerdict(
            True,
            1.0,
            211,
            (),
            probe_names=("readiness", "smoke"),
        )
        metrics = render_prometheus_metrics(verdict)
        self.assertIn("azure_deployment_probe_count 2", metrics)

    def test_carriage_return_is_escaped_in_label_values(self):
        metrics = render_prometheus_metrics(
            DeploymentVerdict(True, 1.0, 211, ()),
            labels={"environment": "prod\rblue"},
        )
        self.assertIn('environment="prod\\rblue"', metrics)

    def test_invalid_label_name_is_rejected(self):
        with self.assertRaises(ValueError):
            render_prometheus_metrics(
                DeploymentVerdict(True, 1.0, 211, ()),
                labels={"deployment.env": "prod"},
            )

    def test_canonical_label_name_collision_is_rejected(self):
        with self.assertRaises(ValueError):
            render_prometheus_metrics(
                DeploymentVerdict(True, 1.0, 211, ()),
                labels={1: "numeric", "1": "text"},
            )

    def test_unhealthy_metrics_expose_rollback(self):
        verdict = DeploymentVerdict(
            healthy=False,
            success_rate=0.5,
            max_latency_ms=900,
            reasons=("readiness failed",),
        )

        metrics = render_prometheus_metrics(verdict, labels={"environment": "staging"})

        self.assertIn("azure_deployment_health{environment=\"staging\"} 0", metrics)
        self.assertIn(
            "azure_deployment_rollback_recommended{environment=\"staging\"} 1",
            metrics,
        )
        self.assertIn(
            "azure_deployment_success_rate{environment=\"staging\"} 0.5",
            metrics,
        )

    def test_profile_is_exported_as_a_dashboard_label(self):
        verdict = DeploymentVerdict(True, 1.0, 211, ())

        metrics = render_prometheus_metrics(verdict, policy_profile="production")

        self.assertIn(
            'azure_deployment_health{policy_profile="production"} 1',
            metrics,
        )
        self.assertIn(
            'azure_deployment_policy_success_rate{policy_profile="production"} 1',
            metrics,
        )
        self.assertIn(
            'azure_deployment_policy_max_latency_ms{policy_profile="production"} 500',
            metrics,
        )

    def test_explicit_policy_thresholds_are_exported(self):
        metrics = render_prometheus_metrics(
            DeploymentVerdict(True, 1.0, 211, ()),
            policy_min_success_rate=0.98,
            policy_max_latency_ms=320,
        )

        self.assertIn("azure_deployment_policy_success_rate 0.98", metrics)
        self.assertIn("azure_deployment_policy_max_latency_ms 320", metrics)

    def test_conflicting_profile_label_is_rejected(self):
        with self.assertRaises(ValueError):
            render_prometheus_metrics(
                DeploymentVerdict(True, 1.0, 211, ()),
                labels={"policy_profile": "staging"},
                policy_profile="production",
            )


if __name__ == "__main__":
    unittest.main()
