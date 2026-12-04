# Azure SRE Deployment Observability

A practical, offline-first reference implementation for validating Azure service deployments before they receive production traffic.

The project turns deployment evidence into a repeatable release decision: **continue** when required probes meet the service-level objectives, or **rollback** when health, latency, or availability evidence is outside the policy.

## Why this matters

Azure platform teams need a fast answer after a deployment: *is this version safe to keep serving?* A green deployment job is not enough if readiness probes, dependency checks, or latency budgets are failing. This project keeps the decision deterministic and reviewable by storing the inputs, thresholds, verdict, and reasons together.

## Capabilities

- Normalize Azure Monitor availability-test results into a common probe contract.
- Evaluate readiness, dependency, and smoke-test probe evidence.
- Enforce per-probe latency budgets and an overall success-rate objective.
- Compare a candidate revision with the stable revision before promoting a canary.
- Emit a machine-readable verdict that can gate an Azure DevOps or GitHub Actions deployment.
- Return stable exit codes for automation: 0 healthy, 1 rollback recommended, 2 invalid evidence.
- Render a structured incident handoff with the deployment, SLO policy, failed probes, and next action.
- Run completely offline with Python's standard library.
- Preserve incident-ready evidence that can be attached to a deployment record.

## Quick start

    python -m unittest discover -s tests -v
    python scripts/normalize_monitor.py examples/azure-monitor-results.json
    python scripts/verify_deployment.py examples/deployment-evidence.json
    python scripts/render_handoff.py examples/deployment-evidence.json examples/incident-context.json
    python scripts/compare_canary.py examples/stable-evidence.json examples/candidate-evidence.json

The example commands normalize monitor results and print a JSON verdict, an incident-ready handoff, and a canary promotion decision.

## Evidence contract

Each probe contains:

    {
      "name": "orders-readiness",
      "status": "pass",
      "latency_ms": 84,
      "threshold_ms": 250,
      "detail": "HTTP 200 from the service readiness endpoint"
    }

A deployment is healthy only when every probe is healthy, the aggregate success rate meets the policy, and the maximum observed latency stays within the deployment budget.

## SRE workflow

1. Capture availability-test results from Azure Monitor or a staged Azure environment.
2. Normalize the provider response into the probe contract.
3. Run verify_deployment.py as a release gate.
4. Compare candidate evidence with the stable revision before shifting traffic.
5. Render and store the handoff with the deployment ID and commit SHA.
6. Continue traffic only for a healthy, non-regressing verdict; otherwise trigger the rollback path and link the evidence to the incident.

This repository intentionally uses local fixtures instead of paid Azure resources. The same contract can be populated by Azure Monitor, Application Insights, AKS probes, Container Apps revisions, or an Azure DevOps pipeline task.

## Validation

GitHub Actions runs the standard-library test suite, monitor normalization, the healthy evidence fixture, the handoff renderer, and the canary comparison on every push and pull request.

## Next increments

- Add retention and redaction rules for long-lived incident evidence.
- Add a promotion report that links canary evidence to an Azure deployment record.
- Add an Azure DevOps task wrapper that publishes the verdict as a pipeline artifact.
