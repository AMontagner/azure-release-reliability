# Azure Release Reliability

A practical, offline-first reference implementation for validating Azure service deployments before they receive production traffic.

The project turns deployment evidence into a repeatable release decision: **continue** when required probes meet the service-level objectives, or **rollback** when health, latency, or availability evidence is outside the policy.

## Why this matters

Azure platform teams need a fast answer after a deployment: *is this version safe to keep serving?* A green deployment job is not enough if readiness probes, dependency checks, or latency budgets are failing. This project keeps the decision deterministic and reviewable by storing the inputs, thresholds, verdict, and reasons together.

## Capabilities

- Validate deployment evidence schema and producer version before policy evaluation.
- Report whether a producer is current, legacy-compatible, or incompatible.
- Upgrade legacy evidence payloads to the supported schema without mutating source data.
- Select staging or production policy profiles directly from evidence, with CLI overrides.
- Detect explicit thresholds that weaken the selected environment policy profile.
- Create deterministic SHA-256 provenance records for evidence without mutating it.\n- Validate provenance producer identifiers before hashing or emitting release handoff metadata so logs and downstream variables stay bounded and unambiguous.
- Export health, observed and configured SLO, latency, rollback, and policy-profile metrics in Prometheus text format.
- Calculate SLO error-budget burn rate and alert severity for observability systems.
- Export the target success rate and policy profile with SLO burn-rate metrics.
- Validate Prometheus label names, canonical label collisions, duplicate CLI labels, and carriage-return escaping before export.\n- Reject symlinked, parent-symlinked, and special-file evidence inputs before observability metric, canary, SLO-diff, and timeline rendering.\n- Use the same regular-file evidence reader for attestation, schema validation, deployment verification, and monitor normalization.\n- Keep the shared evidence reader non-blocking when a checked path changes to a special file during open.\n- Request close-on-exec descriptors for evidence reads so CI child processes cannot inherit review inputs.\n- Protect legacy-evidence upgrades with the same safe reader and writer so normalization cannot follow redirects.\n- Apply safe evidence reads to incident handoffs, promotion reports, and retention sanitization before producing responder artifacts.\n- Bound JSON evidence inputs to 1 MiB before parsing so health-gate work stays predictable under malformed or oversized payloads.\n- Use the hardened JSON writer for review indexes and contexts so provenance artifacts cannot be redirected during output races.
- Reject duplicate JSON keys during evidence reads so ambiguous health signals cannot silently override one another.
- Atomically replace generated JSON artifacts so interrupted writes cannot leave partial health-gate evidence behind.
- Enforce strict JSON parsing and serialization so NaN and Infinity cannot enter health-gate evidence.
- Enforce the byte limit on the descriptor read itself so evidence cannot grow past the parser bound after validation.
- Enforce the same byte bound during JSON serialization so generated evidence remains readable by the health gate.
- Preserve existing evidence file permissions when atomically replacing artifacts for downstream readers.
- Sync the evidence directory after atomic replacement so completed health-gate writes are durable across host restarts.
- Use descriptor-bounded reads for review contexts so size checks cannot race with artifact changes.
- Use descriptor-bounded reads for review bundles so index and checksum metadata cannot race with artifact changes.\n- Hash review files through the same non-blocking descriptor reader so a raced FIFO cannot stall checksum verification.
- Verify that a rollback target restores healthy evidence under the same policy profile before traffic is considered recovered.
- Export rollback verification and follow-up-required gauges for incident dashboards.
- Classify failed deployment evidence into deterministic severity and responder actions.
- Apply named staging and production policy profiles when evidence omits thresholds.
- Normalize Azure Monitor availability-test results into a common probe contract.
- Evaluate readiness, dependency, and smoke-test probe evidence.
- Enforce per-probe latency budgets and an overall success-rate objective.
- Compare a candidate revision with the stable revision before promoting a canary.
- Allow an explicit canary latency-jitter tolerance while keeping strict zero-tolerance behavior by default.
- Quantify success-rate and latency movement between stable and candidate evidence.
- Build a promotion report that records deployment metadata, both verdicts, and the rollback recommendation.
- Render a deterministic incident timeline and structured recovery summary for deployment, health-gate, promotion, and rollback events with the selected policy profile.
- Export incident timeline gauges with service, environment, and policy-profile labels for event volume, failed phases, rollback state, and responder follow-up.
- Redact credential-like fields before evidence is retained.
- Attach a retention manifest with classification, creation time, expiry, and sanitized evidence.
- Record and verify a deterministic digest for sanitized evidence before incident use.
- Check that retained evidence is still inside its approved retention window.
- Emit a machine-readable verdict that can gate an Azure DevOps or GitHub Actions deployment.
- Write incident summaries only to regular, non-symlinked paths so health-gate artifacts cannot redirect or block the runner.
- Include the effective policy profile and thresholds in the standalone gate summary.
- Emit Azure DevOps logging commands that set output variables and complete the task as succeeded or failed.
- Publish the evidence SHA-256 as an Azure DevOps output variable for downstream correlation.
- Publish the evidence producer identifier so downstream stages know which monitor supplied it.
- Publish success-rate and maximum-latency outputs so downstream stages can enforce SLO budgets.
- Publish the selected policy profile so release records explain which SLO baseline was applied.
- Publish incident severity, recovery state, and responder action as Azure DevOps output variables.
- Publish sanitized incident reasons and the deterministic incident correlation key as Azure DevOps output variables for downstream triage and release notes and declare its canonicalization scheme and handoff schema version.
- Emit a stable JSON incident summary with the optional incident correlation key for non-Azure automation and release records and its canonicalization scheme and handoff schema version.
- Persist the JSON incident summary as a release artifact for handoff retention.
- Publish the incident summary from CI as a seven-day downloadable artifact for responder review.
- Retain both healthy and failed deployment summaries so rollback decisions are reviewable after a run, including when a health gate fails.
- Run summary generation, checksum validation, and artifact upload with always-run CI steps so failed gates still leave responder evidence.
- Preserve review evidence when an earlier gate fails by recording explicit retention-manifest fallback state instead of aborting packaging.
- Package promotion, SLO-diff, timeline, handoff, retention metadata, and Prometheus health/SLO/rollback metrics as a checksum-verified release-review artifact for one responder download.
- Generate and test an index binding the review files to the GitHub commit, workflow run, and checksum manifest for downstream automation.
- Verify the review index, declared bundle metadata, and checksum manifest offline so tampered or missing handoff files fail the gate before upload.
- Reject missing or non-positive run attempts so rerun provenance cannot be ambiguous.
- Reject missing or out-of-range retention metadata so artifact expiry remains enforceable.
- Reject unindexed bundle files so every uploaded evidence file is covered by verification.
- Reject oversized checksum manifests before parsing so CI has a bounded input surface.
- Bound review indexes and contexts, reject symlinks, and reject duplicate JSON keys before parsing so provenance checks have a bounded, unambiguous, regular-file input surface.
- Reject oversized review indexes before parsing so CI has a bounded input surface.
- Cap review-index and checksum-manifest file counts so artifact verification has predictable work.
- Require sorted review-index and checksum-manifest entries so evidence diffs remain deterministic.
- Reject empty, padded, or whitespace-bearing index filenames so artifact references remain canonical.
- Reject duplicate JSON keys in review indexes so conflicting provenance cannot be silently overwritten.
- Fail closed on malformed text encoding so external evidence cannot terminate verification unexpectedly.
- Reject malformed repository identity values so provenance remains attributable.
- Reject overlong repository identity components so review provenance stays canonical.
- Reject punctuation-bounded repository identities so canonical provenance is unambiguous.
- Reject unsupported repository identity characters before release evidence is retained.
- Support exact repository matching when a release pipeline supplies its expected owner/name.
- Support exact commit and ref matching when a release pipeline supplies its expected provenance.
- Support exact event matching when a release pipeline supplies its expected provenance.
- Support exact workflow, run ID, and run-attempt matching so copied or rerun evidence cannot pass under a different CI identity.
- Enforce the workflow repository identity during CI release-review verification.
- Enforce the triggering commit and Git ref during CI release-review verification.
- Enforce the triggering event during CI release-review verification.
- Enforce the current workflow name, run ID, and run attempt during CI release-review verification.
- Return structured invalid results for non-UTF-8 indexes or checksum manifests instead of crashing.
- Require commit, workflow-run, and workflow metadata in review indexes so every packaged decision retains provenance context.
- Bind the triggering event and Git ref to each review index so operators can trace the exact CI context.
- Bind each review index to the producing repository so copied artifacts retain source identity.
- Optionally require an exact expected repository so downstream gates can reject copied evidence.
- Record the GitHub run attempt so rerun evidence stays distinguishable without timestamps.
- Require positive numeric run IDs and run attempts before accepting review provenance.
- Require repository identity and a 1–90 day retention window before accepting a review index.
- Require repository provenance to use owner/name format before accepting a review index.
- Bound repository owner and name lengths before accepting review provenance.
- Reject repository owner or name components with punctuation at their boundaries.
- Allow only GitHub-safe alphanumeric, dash, underscore, and dot characters in provenance names.
- Derive a deterministic review key from repository, ref, commit, workflow, run, and attempt metadata for artifact correlation.
- Verify the deterministic review key inside bundle verification so copied or altered indexes fail before upload.
- Reject unexpected review-index fields so evidence schema drift fails before release decisions.
- Show the trigger and Git ref in the job summary so responders can orient before downloading evidence.
- Package a machine-readable review context and verify it matches the index before exposing it in the job summary.
- Bind the review context retention window to the CI upload policy so evidence expiry is visible and reviewable.
- Reject retention windows outside the platform-supported 1–90 day range before packaging evidence.
- Reject checksum manifest path traversal and duplicate entries before hashing retained evidence.
- Reject duplicate file declarations in the review index before checksum comparison.
- Reject symlinked bundle directories, indexes, manifests, review contexts, and review files before reading or hashing them.
- Enforce a bounded review-file size before hashing release artifacts.
- Enforce a bounded review-index size before parsing release artifacts.
- Enforce bounded review-context and index inputs before parsing release artifacts.
- Reject duplicate JSON keys so conflicting provenance fields cannot be silently overwritten by a parser.
- Enforce a bounded checksum-manifest size before parsing release artifacts.
- Reject malformed checksum lines and non-SHA-256 digests before bundle verification.
- Reject empty or whitespace-bearing checksum filenames before bundle verification.
- Reject files that are present in a review bundle but absent from its index and checksum manifest.
- Require promotion, SLO-diff, and review-context files before accepting a release-review bundle.
- Publish the review-context verifier result and deterministic review key in the job summary for immediate responder confirmation.
- Bind the standalone review-context verifier to the active workflow name, run ID, and run attempt.
- Require the standalone context index to list a sorted, duplicate-free `review-context.json` entry.
- Report missing or unexpected context keys explicitly so release-review failures are actionable.
- Reject empty, whitespace-bearing, and case-colliding standalone context index filenames.
- Reject FIFOs and other non-regular context inputs before reading so health gates cannot hang on special files.
- Reject special-file review indexes and checksum manifests before reading the bundle.
- Reject control characters in review filenames during generation and verification so producer and verifier contracts stay aligned.
- Bound review filenames to 255 UTF-8 bytes so retained evidence remains portable across filesystems.
- Reject symlinked bundle parents so evidence verification cannot follow an unexpected directory during a race.
- Use close-on-exec and no-follow flags while syncing evidence directories to keep durable writes isolated.
- Reject absolute checksum-manifest paths so bundle filenames remain canonical and portable.
- Bind standalone context verification to the expected repository, commit, ref, event, and retention policy.\n- Cap standalone context index file declarations so provenance checks have predictable work.\n- Keep standalone context reads non-blocking when a review path changes to a special file during verification.
- Reject empty context provenance values with field-specific diagnostics before release review.
- Exclude a stale `SHA256SUMS` file when rebuilding the review index so reruns cannot self-reference their manifest.
- Reject symlinked review files during index generation so unsafe artifacts fail before packaging.
- Reject whitespace-bearing review filenames during index generation so producer and verifier contracts stay aligned.
- Reject nested review directories during index generation so every packaged file is explicitly indexed.
- Reject non-regular review entries during index generation so FIFOs and sockets cannot be silently omitted.
- Validate the review directory root before indexing so missing, file-backed, or symlinked roots fail early.
- Reject case-colliding review filenames so artifacts remain portable across case-sensitive and case-insensitive filesystems.
- Enforce the 128-file review-index limit during generation so oversized evidence fails before packaging.
- Refuse symlinked index outputs so generation cannot overwrite files outside the review directory.
- Reject FIFO and other non-regular index outputs so artifact generation cannot block a health gate.
- Refuse symlinked context outputs so provenance generation cannot overwrite files outside the review directory.
- Refuse symlinked output parents so generated review artifacts cannot escape the intended directory.
- Reject non-string GitHub context values with field-specific diagnostics so malformed provenance cannot crash the generator.
- Reject padded GitHub context metadata so review keys and provenance comparisons remain canonical.\n- Reject control characters in review provenance metadata so summaries and correlation keys remain unambiguous.
- Report control characters in externally supplied review context fields with actionable diagnostics.
- Bound review provenance fields to 256 UTF-8 bytes so correlation keys stay predictable.
- Require NFC-normalized provenance so visually equivalent metadata shares one correlation form.
- Reject Unicode format characters in provenance fields so summaries and correlation keys remain unambiguous.
- Reject Unicode format characters in incident context identifiers so responder correlation keys cannot hide characters.
- Reject Unicode control characters in incident context identifiers so C1 and ASCII controls cannot enter responder correlation keys.
- Bound standalone review-index filenames to 255 UTF-8 bytes for filesystem portability.
- Reject backslash path separators so evidence names behave consistently on Linux and Windows agents.
- Bound generated review-index filenames to 255 UTF-8 bytes before packaging.
- Reject Unicode format characters in evidence filenames to keep incident artifacts visually unambiguous.
- Publish the review artifact, commit, run link, and checksum manifest in the GitHub Actions job summary for fast responder orientation.
- Surface the offline bundle verifier's structured result in the job summary so responders can confirm artifact validity without downloading the bundle.
- Allow responders to manually rerun the complete offline health gate and evidence packaging on demand.
- Serialize verification runs per ref and cap the CI job runtime to prevent stale or hung release decisions.
- Verify SHA-256 checksums for incident summaries before CI upload and retain the checksum manifest with the handoff artifacts.
- Return stable exit codes for automation: 0 healthy, 1 rollback recommended, 2 invalid evidence.
- Render a versioned incident handoff (schema 1.0) with the deployment, SLO policy, failed probes, triage assessment, next action, and deterministic correlation key from NFC-normalized identifiers.
- Declare the correlation-key scheme in incident handoffs so downstream responders can migrate canonicalization rules without ambiguity.
- Include the evidence provenance digest in incident handoffs for responder correlation.
- Include the selected policy profile in incident handoffs so responders know which SLO baseline was applied.
- Run completely offline with Python's standard library.
- Compile the source, scripts, and tests in CI before executing release checks.
- Pin GitHub Actions to immutable commit SHAs so CI dependencies cannot drift through mutable tags.
- Verify workflow action references remain immutable 40-character commit SHAs before CI executes.
- Pin the GitHub Actions runner to Ubuntu 24.04 so platform image updates are intentional and reproducible.
- Preserve incident-ready evidence that can be attached to a deployment record.

## Quick start

    PYTHONPATH=src python -m unittest discover -s tests -v
    python scripts/normalize_monitor.py examples/azure-monitor-results.json
    python scripts/check_compatibility.py examples/legacy-deployment-evidence.json
    python scripts/upgrade_evidence.py examples/legacy-deployment-evidence.json /tmp/normalized-evidence.json
    python scripts/validate_evidence.py /tmp/normalized-evidence.json --expected-version 1.0
    python scripts/validate_evidence.py examples/deployment-evidence.json --expected-version 1.0
    python scripts/check_policy_drift.py examples/deployment-evidence.json --profile production
    python scripts/attest_evidence.py examples/deployment-evidence.json --producer azure-monitor
    python scripts/verify_deployment.py examples/profiled-deployment-evidence.json
    python scripts/verify_deployment.py examples/deployment-evidence.json --profile production
    python scripts/render_metrics.py examples/deployment-evidence.json --profile production --label service=orders --label environment=production
    python scripts/render_slo_burn.py examples/slo-burn-rate-evidence.json --profile staging --label service=orders --label environment=staging
    python scripts/verify_rollback.py examples/deployment-evidence.json examples/rollback-evidence.json --profile production
    python scripts/verify_rollback.py examples/deployment-evidence.json examples/rollback-evidence.json --profile production --format prometheus --label service=orders --label environment=production
    python scripts/triage_incident.py examples/failed-deployment-evidence.json examples/rollback-evidence.json --stable-path examples/deployment-evidence.json --profile production
    python scripts/azure_devops_gate.py examples/deployment-evidence.json
    python scripts/azure_devops_gate.py examples/profiled-deployment-evidence.json --profile staging
    python scripts/azure_devops_gate.py examples/deployment-evidence.json --producer azure-monitor
    python scripts/azure_devops_gate.py examples/deployment-evidence.json --correlation-key "$INCIDENT_CORRELATION_KEY"
    python scripts/azure_devops_gate.py examples/profiled-deployment-evidence.json --profile staging --format json
    python scripts/azure_devops_gate.py examples/profiled-deployment-evidence.json --profile staging --format json --summary-file /tmp/incident-summary.json --correlation-key "$INCIDENT_CORRELATION_KEY"
    python scripts/render_promotion_report.py examples/stable-evidence.json examples/candidate-evidence.json examples/promotion-metadata.json
    python scripts/render_slo_diff.py examples/stable-evidence.json examples/candidate-evidence.json
    python scripts/render_timeline.py examples/deployment-evidence.json examples/incident-context.json examples/incident-timeline-events.json --profile production
    python scripts/render_timeline.py examples/deployment-evidence.json examples/incident-context.json examples/incident-timeline-events.json --profile production --format prometheus --label region=east-2
    python scripts/sanitize_evidence.py examples/deployment-evidence.json examples/retention-policy.json
    python scripts/verify_retention.py /tmp/retention-manifest.json --as-of 2026-12-05T12:00:00Z
    python scripts/render_handoff.py examples/deployment-evidence.json examples/incident-context.json --profile production
    python scripts/compare_canary.py examples/stable-evidence.json examples/candidate-evidence.json
    python scripts/verify_review_bundle.py /tmp/review-bundle --expected-repository AMontagner/azure-release-reliability --expected-commit "$GITHUB_SHA" --expected-ref "$GITHUB_REF" --expected-event "$GITHUB_EVENT_NAME" --expected-workflow "$GITHUB_WORKFLOW" --expected-run-id "$GITHUB_RUN_ID" --expected-run-attempt "$GITHUB_RUN_ATTEMPT"
    python scripts/verify_review_context.py /tmp/review-bundle/index.json /tmp/review-bundle/review-context.json --expected-workflow "$GITHUB_WORKFLOW" --expected-run-id "$GITHUB_RUN_ID" --expected-run-attempt "$GITHUB_RUN_ATTEMPT" --expected-repository "$GITHUB_REPOSITORY" --expected-commit "$GITHUB_SHA" --expected-ref "$GITHUB_REF" --expected-event "$GITHUB_EVENT_NAME" --expected-retention-days "$REVIEW_RETENTION_DAYS"

The example commands normalize monitor results, report producer compatibility, upgrade legacy evidence, validate the evidence schema and producer version, check policy drift before release evaluation, create an evidence provenance digest, evaluate evidence-selected and production release policies, export deployment and SLO burn-rate metrics, verify rollback recovery, classify incident severity and responder action, emit Azure DevOps task commands or a machine-readable incident summary, optionally persist that summary for retention, render promotion and SLO-diff artifacts, render an incident timeline, sanitize evidence with a retention window, verify the retained evidence digest, print an incident-ready handoff with its normalized triage assessment, and compare canary promotion evidence.

## Evidence contract

    {
      "schema_version": "1.0",
      "policy": {
        "profile": "staging"
      },
      "probes": [
        {
          "name": "orders-readiness",
          "status": "pass",
          "latency_ms": 84,
          "threshold_ms": 250,
          "detail": "HTTP 200 from the service readiness endpoint"
        }
      ]
    }

A deployment is healthy only when every probe is healthy, the aggregate success rate meets the policy, and the maximum observed latency stays within the deployment budget. A policy profile in evidence supplies defaults only when thresholds are omitted; an explicit CLI profile overrides the evidence profile, and explicit thresholds remain authoritative. The same verdict is exported as Prometheus gauges for dashboards and alerting. SLO burn rate compares observed error fraction with the allowed error budget: a rate of 2 means the budget is being consumed twice as fast as planned. Rollback verification separately requires both the stable baseline and fallback target to be healthy. Incident triage treats a failed candidate with a verified rollback as a recoverable warning; an absent or failed rollback remains critical and keeps traffic stopped.

Policy drift is checked separately so a production evidence payload cannot silently relax the selected profile: omitted thresholds inherit the profile, while explicit lower success objectives or wider latency budgets are rejected.

The provenance digest is a tamper-evident content hash, not a cryptographic signature. Store it with the deployment record or incident handoff, and verify it before using evidence from an external producer.

## SRE workflow

1. Capture availability-test results from Azure Monitor or a staged Azure environment.
2. Normalize the provider response into the probe contract.
3. Report producer compatibility and identify legacy payloads before release evaluation.
4. Upgrade legacy evidence when a producer has not yet emitted a schema version.
5. Validate the evidence schema and expected producer version before policy evaluation.
6. Select the staging or production policy profile from evidence, or override it at the CLI.
7. Check explicit thresholds against the selected policy profile before release evaluation.
8. Attest the evidence content and retain the digest with the deployment record.
9. Run verify_deployment.py as a release gate.
10. Export the verdict as Prometheus metrics for dashboards and alerts.
11. Export SLO burn-rate metrics and alert severity for dashboards and alerts.
12. Emit the Azure DevOps gate commands so downstream stages can consume deploymentHealth, rollbackRecommended, evidenceSha256, evidenceProducer, evidenceSchemaVersion, evidenceHashAlgorithm, incidentCorrelationKey, incidentCorrelationKeyScheme, incidentHandoffSchemaVersion, deploymentPolicyProfile, incidentSeverity, incidentRecovered, incidentAction, incidentReason, deploymentSuccessRate, deploymentMaxLatencyMs, sloErrorBudgetRemainingFraction, sloBurnRate, sloBurnSeverity, sloBurnReason, and sloGateDecision.

SLO output variables use a stable downstream contract: `sloErrorBudgetRemainingFraction` and finite `sloBurnRate` values have six decimal places; strict-SLO infinite burn is emitted as `infinite`; `sloBurnSeverity` is `healthy`, `warning`, or `critical`; and `sloBurnReason` is sanitized for Azure logging commands. `sloGateDecision` is `hold` only for critical burn and otherwise `allow`, letting later stages enforce a clear promotion policy. JSON incident summaries carry the same decision as `slo_gate_decision` and optional `incident_correlation_key` for release records. Provenance variables identify the evidence schema and digest algorithm used by the gate.
13. Allow manual reruns, serialize verification runs per ref, and cap the CI job runtime, then persist the machine-readable incident summary from the gate, run summary generation, checksum validation, and upload with always-run CI steps, use the tested review-index script and offline bundle verifier to package and validate the promotion, SLO-diff, timeline, handoff, retention metadata, Prometheus health/SLO/rollback metrics, and commit/run metadata and a deterministic review key as a second checksum-verified review artifact, and publish its link, checksum manifest, and structured verifier result in the job summary.
14. Compare candidate evidence with the stable revision before shifting traffic.
15. Render the promotion report with the deployment ID, environment, candidate revision, commit SHA, and both verdicts.
16. Render the SLO diff to quantify success-rate and latency movement.
17. Verify the rollback target against the stable evidence before declaring recovery.
18. Classify the incident severity and responder action from candidate and rollback verdicts.
19. Render the incident timeline with the selected environment policy and expose it for responder review.
20. Export timeline gauges for dashboard alerting on failed phases and incomplete rollback recovery.
21. Redact credential-like fields and attach a retention manifest before storing evidence.
22. Verify the retained evidence digest and retention window before using it during incident response.
23. Normalize incident identifiers to NFC, reject Unicode control and invisible format characters, declare the `sha256-nfc-v1` correlation-key scheme, and emit handoff schema version 1.0 before rendering the handoff with the deployment ID, commit SHA, evidence digest, deterministic correlation key, selected policy profile, and normalized triage assessment.
24. Continue traffic only for a healthy, non-regressing verdict; otherwise trigger the rollback path and link the evidence to the incident.

This repository intentionally uses local fixtures instead of paid Azure resources. The same contract can be populated by Azure Monitor, Application Insights, AKS probes, Container Apps revisions, or an Azure DevOps pipeline task.

## Validation

GitHub Actions runs the standard-library test suite, the Python compilation check, monitor normalization, producer compatibility reporting, legacy evidence upgrade, schema and version validation, policy drift checks, evidence provenance attestation, evidence-selected policy evaluation, the production profile gate, deployment and SLO burn-rate metric rendering, rollback verification, incident triage, the healthy evidence fixture, the Azure DevOps gate, always-run checksum verification, retained healthy/failed incident-summary artifacts with a manifest even after gate failures, and the checksum-verified release-review artifact bundle with strict manifest, filename, duplicate-key, file-count, ordering, whitespace, run-ID, and bundle-root checks, retention metadata, symlink checks, and Prometheus health/SLO/rollback metrics, the promotion report, the SLO diff, the incident timeline and its Prometheus metrics, evidence sanitization, the handoff renderer, and the canary comparison on every push and pull request.

## Next increments

- Add an evidence retention manifest for incident storage providers.
- Add environment-specific profile overrides for service tiers.
- Add signed evidence provenance for release decisions.










