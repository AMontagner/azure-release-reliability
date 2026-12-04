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


if __name__ == "__main__":
    unittest.main()
