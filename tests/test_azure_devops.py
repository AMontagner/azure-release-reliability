import unittest

from azure_sre_observability import DeploymentVerdict, pipeline_commands


class AzureDevOpsGateTests(unittest.TestCase):
    def test_healthy_verdict_continues(self):
        digest = "a" * 64
        commands = pipeline_commands(
            DeploymentVerdict(
                healthy=True,
                success_rate=1.0,
                max_latency_ms=84.0,
                reasons=(),
            ),
            digest,
            "azure-monitor",
            "production",
        )
        self.assertEqual(commands[0], "##vso[task.setvariable variable=deploymentHealth;isOutput=true]continue")
        self.assertEqual(commands[1], "##vso[task.setvariable variable=rollbackRecommended;isOutput=true]false")
        self.assertIn("result=Succeeded", commands[-1])
        self.assertIn("health gate passed", commands[-1])
        self.assertIn("variable=evidenceSha256", commands[2])
        self.assertTrue(commands[2].endswith(digest))
        self.assertIn("variable=evidenceProducer", commands[3])
        self.assertTrue(commands[3].endswith("azure-monitor"))
        self.assertIn("variable=deploymentPolicyProfile", commands[4])
        self.assertTrue(commands[4].endswith("production"))
        self.assertTrue(any("variable=incidentSeverity" in command and command.endswith("none") for command in commands))
        self.assertTrue(any("variable=incidentRecovered" in command and command.endswith("true") for command in commands))
        self.assertTrue(any("variable=incidentAction" in command and command.endswith("continue serving traffic") for command in commands))
        self.assertTrue(any("variable=incidentReason" in command and command.endswith("none") for command in commands))
        self.assertTrue(any("variable=deploymentSuccessRate" in command and command.endswith("1.000") for command in commands))
        self.assertTrue(any("variable=deploymentMaxLatencyMs" in command and command.endswith("84") for command in commands))

    def test_slo_budget_remaining_is_exposed_for_downstream_stages(self):
        commands = pipeline_commands(
            DeploymentVerdict(
                healthy=True,
                success_rate=0.99,
                max_latency_ms=84.0,
                reasons=(),
            ),
            slo_target_success_rate=0.95,
        )

        self.assertIn(
            "##vso[task.setvariable variable=sloErrorBudgetRemainingFraction;isOutput=true]0.800000",
            commands,
        )
        self.assertIn(
            "##vso[task.setvariable variable=sloBurnRate;isOutput=true]0.200000",
            commands,
        )
        self.assertIn(
            "##vso[task.setvariable variable=sloBurnSeverity;isOutput=true]healthy",
            commands,
        )
        self.assertIn(
            "##vso[task.setvariable variable=sloBurnReason;isOutput=true]error budget burn is within the expected rate",
            commands,
        )
        self.assertIn(
            "##vso[task.setvariable variable=sloGateDecision;isOutput=true]allow",
            commands,
        )

    def test_slo_burn_rate_is_exposed_for_downstream_stages(self):
        commands = pipeline_commands(
            DeploymentVerdict(
                healthy=False,
                success_rate=0.75,
                max_latency_ms=84.0,
                reasons=("orders-readiness failed",),
            ),
            slo_target_success_rate=0.95,
        )

        self.assertIn(
            "##vso[task.setvariable variable=sloBurnRate;isOutput=true]5.000000",
            commands,
        )

    def test_critical_slo_outputs_severity_and_reason(self):
        commands = pipeline_commands(
            DeploymentVerdict(
                healthy=False,
                success_rate=0.5,
                max_latency_ms=84.0,
                reasons=("orders-readiness failed",),
            ),
            slo_target_success_rate=1.0,
        )

        self.assertIn(
            "##vso[task.setvariable variable=sloBurnSeverity;isOutput=true]critical",
            commands,
        )
        self.assertIn(
            "##vso[task.setvariable variable=sloBurnReason;isOutput=true]error budget is burning at the critical rate",
            commands,
        )
        self.assertIn(
            "##vso[task.setvariable variable=sloGateDecision;isOutput=true]hold",
            commands,
        )

    def test_strict_slo_burn_rate_uses_infinite_sentinel(self):
        commands = pipeline_commands(
            DeploymentVerdict(
                healthy=False,
                success_rate=0.5,
                max_latency_ms=84.0,
                reasons=("orders-readiness failed",),
            ),
            slo_target_success_rate=1.0,
        )

        self.assertIn(
            "##vso[task.setvariable variable=sloBurnRate;isOutput=true]infinite",
            commands,
        )

    def test_provenance_metadata_is_exposed_for_downstream_stages(self):
        commands = pipeline_commands(
            DeploymentVerdict(True, 1.0, 20.0, ()),
            "a" * 64,
            "azure-monitor",
            "production",
            0.95,
            "1.0",
            "sha256",
            "b" * 64,
        )

        self.assertIn(
            "##vso[task.setvariable variable=evidenceSchemaVersion;isOutput=true]1.0",
            commands,
        )
        self.assertIn(
            "##vso[task.setvariable variable=evidenceHashAlgorithm;isOutput=true]sha256",
            commands,
        )
        self.assertIn(
            "##vso[task.setvariable variable=incidentCorrelationKey;isOutput=true]" + "b" * 64,
            commands,
        )
        self.assertIn(
            "##vso[task.setvariable variable=incidentCorrelationKeyScheme;isOutput=true]sha256-nfc-v1",
            commands,
        )
        self.assertIn(
            "##vso[task.setvariable variable=incidentHandoffSchemaVersion;isOutput=true]1.0",
            commands,
        )

    def test_invalid_provenance_metadata_is_rejected(self):
        with self.assertRaises(ValueError):
            pipeline_commands(DeploymentVerdict(True, 1.0, 20.0, ()), evidence_schema_version="v1")
        with self.assertRaises(ValueError):
            pipeline_commands(DeploymentVerdict(True, 1.0, 20.0, ()), evidence_hash_algorithm="sha 256")

    def test_invalid_correlation_key_is_rejected(self):
        with self.assertRaises(ValueError):
            pipeline_commands(DeploymentVerdict(True, 1.0, 20.0, ()), correlation_key="not-a-key")

    def test_invalid_digest_is_rejected(self):
        with self.assertRaises(ValueError):
            pipeline_commands(
                DeploymentVerdict(True, 1.0, 20.0, ()),
                "not-a-digest",
            )

    def test_invalid_producer_is_rejected(self):
        with self.assertRaises(ValueError):
            pipeline_commands(DeploymentVerdict(True, 1.0, 20.0, ()), evidence_producer="unsafe producer")

    def test_invalid_policy_profile_is_rejected(self):
        with self.assertRaises(ValueError):
            pipeline_commands(DeploymentVerdict(True, 1.0, 20.0, ()), policy_profile="unsafe profile")

    def test_unhealthy_verdict_recommends_rollback(self):
        commands = pipeline_commands(
            DeploymentVerdict(
                healthy=False,
                success_rate=0.5,
                max_latency_ms=900.0,
                reasons=("orders-readiness failed", "latency budget exceeded"),
            )
        )
        self.assertIn("]rollback", commands[0])
        self.assertIn("]true", commands[1])
        self.assertIn("result=Failed", commands[-1])
        self.assertIn("rollback recommended", commands[-1])
        self.assertIn("orders-readiness failed", commands[-1])
        self.assertTrue(any("variable=incidentSeverity" in command and command.endswith("critical") for command in commands))
        self.assertTrue(any("variable=incidentRecovered" in command and command.endswith("false") for command in commands))
        self.assertTrue(any("variable=incidentAction" in command and command.endswith("keep traffic stopped and execute rollback") for command in commands))
        self.assertTrue(any("variable=incidentReason" in command and command.endswith("orders-readiness failed; latency budget exceeded") for command in commands))

    def test_reason_text_cannot_break_command_line(self):
        commands = pipeline_commands(
            DeploymentVerdict(
                healthy=False,
                success_rate=0.0,
                max_latency_ms=0.0,
                reasons=("probe failed]\nnext line",),
            )
        )
        self.assertNotIn("]", commands[-1].split("]rollback recommended: ", 1)[-1])
        self.assertNotIn("\n", commands[-1])


if __name__ == "__main__":
    unittest.main()
