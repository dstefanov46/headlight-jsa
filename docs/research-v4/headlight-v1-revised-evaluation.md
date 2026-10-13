# Revised Headlight v1 evaluation — draft methods and recording contract
Evidence note: Dry-run validation is not measured evidence; any measured results here apply only to the run and scope explicitly described.

## Status and intent

This is a material revision of the v1 evaluation methods. The proposed protocol is [headlight-v1-revised-draft.yaml](protocols/headlight-v1-revised-draft.yaml). It lives outside the executable configuration tree and is deliberately non-executable and not frozen. It is not accepted by the existing research-v3 runner. No development collection, retraining, capacity replacement, baseline rerun or evaluation has been performed for this revision.

The model remains v1: its graph forecasting architecture, 24 observations at 15-second intervals, 180-second single-point forecast, forecast-to-capacity sizing, largest-remainder placement, reactive guards, readiness checks and scale-step logic remain the technical design. New training data or new capacity values may nevertheless change behavior and must be identified by a new immutable configuration.

### Separate workstreams

1. **Instrumentation:** an opt-in observer records the current runtime's inputs, predictions, sizing diagnostics, proposals, request results and subsequent observed state. It does not supply new values to inference or policy.
2. **Methods revision:** new deployment-specific data, complete-run fitting/calibration/holdout partitions, explicit acceptance criteria, and sustainable-throughput profiling require new provenance, methods text and a new campaign. This document does not authorize an undeclared CPU budget or capacity replacement.

## Existing campaign and provenance

Preserve the calibration directory, frozen v3 bundle/policy/protocol/release, baseline archives and interrupted campaign. Existing invalid statuses and the interruption timeline are documented in [the investigation](headlight-v1-seed101-blocker-investigation-20261009.md); do not overwrite its historical evidence or mark the failed attempt valid.

The original collection manifest records seed 101, and its retained load profile reproduces seed 101. The protocol reserved calibration seeds 12–15 and evaluation seeds 101–105. The paper calibration script already defaulted to 101 before collection. This is a confirmed seed-role deviation; it is not proof of evaluation-result reuse. The original invocation and any documented exception remain unresolved. The original bundle remains identifiable and reproducible, but cannot be called demonstrated seed-compliant.

The retained single-run training report also does not establish the entire manuscript-described grid and seeds-41/43 tuning lineage. Preserve this uncertainty rather than manufacturing a retrospective selection record. See the audit (`results/analysis/headlight-v1-forecast-capacity-audit-20261009/REPORT.md`).

## Development design to lock before collection

The YAML proposes new, disjoint seed roles. These are reservations for review, not a claim that every seed has been checked against every external run. Every collection command must require an explicit allowed seed, validate its role, hash the trace and record the invocation. Historical evaluation traces, including the inspected October runs, are diagnosis-only inputs.

Freeze the exact deployment manifest, image digests, injected sidecar resources, gateway routing, cluster placement, metrics/query definitions and host/storage configuration. The latest retained manifest used 50m application CPU requests and 500m limits, versus 10m/150m in the original calibration. Those historical values do not prove what is deployed now.

Use complete runs as the independent unit. Fit scalers and weights on fitting runs; select checkpoints on calibration runs; assess the selected checkpoint on independent holdout runs. Lock initialization candidates, optimizer/epoch settings, loss weights, candidate selection/tie breaking and acceptance rules before collecting the data used to make those decisions. A failed holdout stops that revision; changing choices afterward requires declaring another development revision and reserving new holdout data.

The draft proposes comparison with persistence using paired q50 MAE and q90 pinball loss, plus per-service/workload quantile coverage and SLA probability reliability. Minimum service/load-boundary coverage and numerical coverage tolerances are **not locked yet**. They must be specified before collection; this draft cannot be used to move those thresholds after results are inspected. Overlapping windows do not supply independent sample counts.

## Revised capacity design to lock before profiling

The original 10th-percentile healthy-consumption estimator must not be relabelled sustainable capacity. If replaced, write a new artifact and disclose the estimator change.

Profile controlled replica/placement allocations with all required replicas Ready and no pending rollout. Use bounded load plateaus of at least 300 seconds, measuring complete per-member service throughput, CPU usage, latency, errors and offered-load behavior. Downstream request rates must be measured directly; endpoint offered load is not automatically each service's throughput.

Before profiling, lock load increments, plateau repetitions, safe stop conditions, latency/error constraints, estimator uncertainty rule and conservative margin. Select a conservative sustainable per-pod request-throughput bound from authorized profiling data and verify it on independent development runs. Reject insufficiently supported service estimates rather than silently substituting 1 rps or 1 core.

**CPU budget boundary:** initially report budgets as diagnostics. If an explicit CPU operating budget replaces the observed-consumption divisor and determines targets, define which containers/resources it includes, why it is justified, and its units. Treat it as a changed policy input, amend the methods, and freeze it in the new capacity artifact. This implementation does not do that replacement.

Keep global workload normalization capacity `C` distinct from per-service per-pod sizing capacities. Qualify and freeze `C` against the revised deployment/gateway rather than assuming the historical C=4 contract remains equivalent.

## Implemented recording flow

Set these environment variables when starting an instrumented v1 development run:

```bash
export HEADLIGHT_V1_DIAGNOSTIC_LOG=/artifacts/diagnostics-v1.jsonl
export HEADLIGHT_V1_DIAGNOSTIC_MAX_BYTES=134217728
export HEADLIGHT_V1_PROMETHEUS_CLUSTERS=cluster2,cluster3
```

The cluster mapping must follow the order of the supplied Prometheus URLs and cover the profile's members exactly. Unlabelled endpoints cannot produce primary accuracy labels. The runner supplies explicit run ID and seed to setup. Setup passes diagnostics and source/image revision fields into the controller pod. Recording is disabled unless a diagnostic log path is supplied. A rebuilt controller image containing the changes is required.

Each interval can produce three records:

| Phase | Evidence |
|---|---|
| observation | Service order; collector values, original missing masks, ages, stale nodes, raw labelled per-endpoint query results/errors, exact queries and fill bound. Written before deployment-state reads. |
| decision | Runtime-adjusted values/masks/ages; desired and Ready placement; exact scaled model window and its timestamps; all available forecasts; request/CPU divisor terms, latency adjustment and clipping; actual final proposals/reasons. Written before actuation. |
| actuation | Submitted placement batch, shadow status, attempted/successful flags, response status and idempotency key. A successful request is not proof of deployment or readiness. Later decision records provide observed state. |

The runtime currently overrides its replica feature with desired deployment replicas when deployment state is complete. The diagnostic records retain both the original collector observation and that existing override; recording does not silently substitute Ready replicas or alter feature semantics.

Sizing components are recomputed for observation only. They do not replace the policy's calculation. A record can contain a hypothetical sizing value even when the service is fixed or predictive actuation is held; scalable, freshness, readiness and actual reason fields distinguish those cases.

Nonfinite observations become JSON null with masks retained. Records are flushed and fsynced locally, then emitted to stdout. The experiment host follows stdout and fsyncs a separate `controller_diagnostics_live.jsonl` alongside proposal/action evidence. At final collection, the pod file is copied to `raw/controller_diagnostics.jsonl`; host records survive when final pod collection fails.

The local recording limit is 128 MiB by default. On a serialization/storage/limit failure, recording disables itself and emits `HEADLIGHT_V1_DIAGNOSTIC_ERROR`; it does not change an action. A qualification run with missing evidence must be rejected by the revised qualification workflow. The existing research-v3 runner does not yet enforce this new qualification rule. Recorder filesystem/stdout costs can affect timing and must be measured before live qualification.

Each diagnostic record includes hashes of the actual recorder/runtime/features/model/policy source files in the pod and the immutable bundle's component hashes. Optional source/image revision labels supplement those hashes; final pod provenance records the deployed image identity. A source revision label alone is insufficient when the working tree contains uncommitted changes.

## Offline outcomes

The outcome tool reads pod and/or host copies and joins predictions to collector observations at exactly the recorded horizon. It neither trains nor changes a controller:

```bash
.venv/bin/python experiments/scripts/analyze_v1_diagnostics.py \
  --diagnostics /path/to/seed/raw/controller_diagnostics_live.jsonl \
  --diagnostics /path/to/seed/raw/controller_diagnostics.jsonl \
  --output-dir /path/to/new-analysis-directory
```

It requires explicit run/seed identity, deduplicates identical records, rejects conflicting copies, and records missing outcomes rather than interpolating. It exports per-service request/CPU/latency outcome rows, coverage, bias, MAE and pinball summaries, plus SLA Brier score and classification accuracy. Primary summaries require a fresh prediction and finite service observations from every explicitly labelled cluster endpoint. Partial observations remain visible in the CSV. These descriptive summaries alone are not the final forecast acceptance gate.

Continue collection at least 180 seconds after the last prediction being assessed. The existing runner does not automatically add this tail or alter workload duration; the revised development collector must implement the tail explicitly. Observation runs under one controller do not establish counterfactual outcomes for another allocation.

## Paired comparison and freeze

The draft reserves five fresh evaluation seeds for three workloads and three controllers: Headlight v1, HPA and KEDA, yielding 45 paired cells. All three replay the same hashed offered trace for each workload/seed. Freeze baseline configurations, gateway, deployment, `C`, timing, metrics and invalid/rerun rules before evaluation.

Historical baseline results remain context unless full equivalence is established. Do not merge the revised campaign with the old campaign or use historical performance to select revision parameters. Disclose that the revision followed retrospective inspection of the interrupted campaign.

The revised bundle, policy parameters, capacity artifact, scaler, source revisions, complete run/split membership, seed roles and candidate-selection record must all be frozen before evaluation. Any later behavioral change is a further configuration revision.

## Manuscript amendment draft

The referenced `C:\Users\dimit\softwarex\Headlight_SoftwareX_v0.15.docx` is not accessible in this Linux workspace. The following is proposed replacement-methods text, not a claim that the submitted document was edited or that the experiments have occurred:

> For the revised evaluation, we retain Headlight v1's forecasting architecture and placement logic and use a separately versioned configuration. We collect development traces under the frozen deployment and gateway configuration, with explicit disjoint seed roles and complete-run fitting, calibration and holdout partitions. We fit preprocessing and model weights only on fitting runs, select a checkpoint using the preregistered calibration criterion, and assess the selected checkpoint on independent holdout runs. We document the candidate set, selection rule and any policy development separately. Per-service forecast assessment compares predictions with measurements at the 180-second target and reports quantile coverage, pinball loss and probability reliability. Revised per-pod capacities, if adopted, are estimated from controlled sustainable-throughput profiling under stated latency, error and resource constraints; any CPU budget used in replica sizing is explicitly included in that estimator. We freeze the resulting bundle, capacity and policy before evaluation. Headlight, HPA and KEDA replay identical offered-load traces on the same fresh workload seeds and deployment configuration. Historical results are reported separately. The original v1 calibration recorded seed 101 despite protocol reservations; its provenance is preserved and this discrepancy is disclosed without asserting that evaluation outcomes were used for training.

Before submission, replace conditional wording with the exact procedure actually completed, include numerical acceptance/profiling settings, and update the workflow figure and artifact references. Keep the v1 architectural claims only where the implementation remains unchanged.

## Remaining work before any development experiment

- Finalize and lock the draft development design and numerical acceptance criteria.
- Implement a versioned collector and seed/provenance validator that rejects evaluation inputs and enforces the outcome tail.
- Implement complete-member evidence validation and recording-error/completeness checks.
- Rebuild the image; assess instrumentation overhead and sustained host-memory feasibility on the readiness seed.
- Collect independent traces, implement and evaluate the declared revised capacity estimator, select/freeze a new bundle, then prepare paired baseline/evaluation runs.

No claim of deployment, runtime validation, forecast repair or campaign readiness follows from this code-only change.

## Code-only completion record

The protocol draft, methods amendment, opt-in recorder, endpoint evidence capture, host stream, final pod-file collection and offline outcome join are implemented. Initial static checks confirmed Python syntax, shell syntax, YAML readability, disjoint proposed seed roles and a 45-cell paired matrix. Nineteen original frozen/calibration inputs matched their pre-change audit hashes. Functional tests and live overhead/behavior qualification had not been performed at that initial code-only checkpoint. The draft remains non-executable and acceptance values remain unlocked.

### October 10 verification follow-up

[Offline verification](headlight-v1-recording-verification-20261010.md) now covers recorder-on/off prediction/action parity, simulated cadence, recording failures, exact outcome joins, endpoint capture and host evidence. Local overhead was measured with real weights and filesystem writes. A config-discovery regression was fixed by moving the documentation-only protocol draft outside the executable configuration tree. Live container/transport/cadence/memory qualification remains pending.
