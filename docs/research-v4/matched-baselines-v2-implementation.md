# Matched static/LSTM implementation
Evidence note: Dry-run validation is not measured evidence; any measured results here apply only to the run and scope explicitly described.

This implements the 2026-10-12 offline pre-evaluation handoff. Full preparation
runs and live readiness remain user-launched. Existing historical reports,
weights, legacy baselines, and evaluation results are preserved.

## Run the preparation

From the repository root, use a new output directory. The corpus already exists
under `results/synthetic-headlight-v2` and matches the original identities.

```bash
.venv/bin/python experiments/run_matched_baseline_preparation.py \
  --output-dir results/matched-baselines-v2/preparation-001 \
  --device cpu --workers 2
```

Use `--device cuda` only in an environment where PyTorch exposes CUDA. The local
environment used for implementation contains PyTorch 2.3.1+cpu. Static episodes
use independent CPU processes when `--workers` exceeds one; LSTM training and
inference use one process on the selected device. All candidates retain the
registered episode counts, budget, and ownership. No final evaluation runs are
launched by this command.

`--dry-run` lists stages without running them. `--resume` reuses completed stages
and episodes only when source/config/environment and recorded artifact hashes
match. Each command records its arguments, elapsed time, and exit status in
`status.json` and `logs/`. A failed holdout attempt cannot be silently reassessed.
Every entry point verifies all completed prerequisite artifacts. Recovered
episode files are included in the completed search's hashes. The source identity
and source snapshot include the deployment YAML, image recipe and baseline
configurations. A qualified freeze is published only after final validation.
Partial fitting/calibration stages are preserved and require investigation or a
new run directory; resume does not overwrite their partial artifacts.

For transferred inputs, use `--artifact-root /path/to/recovered-root`. Relative
`results/...` paths resolve there. Historical `/home/dimi/headlight-jsa` paths are
mapped separately. `--archive /path/to/headlight-jsa-and-chat.zip` first reuses
matching existing inputs, otherwise selectively extracts into the run's
`recovered-inputs/` directory. It rejects traversal, symlinks, and mismatched
existing bytes. The original report bytes are never rewritten.

## Individual stages

Each entry point accepts the same `--comparison`, `--output-dir`, `--device`,
`--workers`, and `--resume` options. Use the same output directory and arguments
for successive stages. After the first stage, specify `--resume`.

1. `prepare_matched_baseline_inputs.py`: verification, frozen contract, training
   chain audit, source snapshot, and checkpoint equivalence.
2. `calibrate_matched_static.py`: eight fixed plans, 96 episodes, independent
   selection, and a hashed static plan.
3. `train_matched_lstm.py`: fitting-only smoke and three bounded fresh
   initializations, selecting by complete calibration loss.
4. `calibrate_matched_lstm.py`: fitting telemetry capacity coverage, 300 scorer
   calibration steps, bundle construction, and one holdout assessment.
5. `tune_matched_lstm_policy.py`: eight policy candidates and 96 episodes.
6. `replay_matched_headlight_reference.py`: twelve historical reference
   development episodes and explicit source/reproduction findings.
7. `verify_matched_lstm_bundle.py`: strict bundle inference and focused
   implementation/runtime/regression checks. Live readiness is recorded pending.
8. `freeze_matched_baselines.py`: requires all acceptance evidence, validates
   episode counts, selection aggregates, trace parity and artifacts, then freezes
   identities and validates the future matrix without executing it.

```bash
.venv/bin/python experiments/run_matched_baseline_matrix.py \
  --freeze-dir results/matched-baselines-v2/preparation-001 --dry-run
```

## Implementation decisions

The forecaster shares a 48-wide projection and two 48-wide LSTM layers across
services. It reuses the archived causal request derivatives, lag encoding and
service/type embeddings. Neither edges nor proposed actions reach the learned
forecaster. The compatibility adapter accepts edge tensors solely to fit the
existing controller interface.

The scorer estimates tenth-percentile per-Ready-replica capacities exclusively
from eligible fitting telemetry. It aggregates load/readiness bottlenecks along
fixed endpoint paths. SLA and success have separate logistic expressions;
success is not the complement of SLA violation. Only scorer parameters update
during calibration. Historical `MetricTotals` defines holdout normalization.

Static begins with its full desired vector before warmup and pods initially
pending. Scheduling reserves database capacity, respects startup delays, and
admits application pods in stable node order. Desired provisioning never changes.
The historical dynamic environment, objective and guard remain in use for LSTM
and Headlight replay. Static scheduling is explicitly marked in episode records.

Live packaging strips authoritative buffers and serializes learned weights
again, so source and packaged checkpoint file hashes differ. Input audit compares
all restored tensors when the retained live bundle is available and records both
identities. Reference replay compares current sources with `2b544d3` and reports
metric differences at the specified tolerances; it never retunes the reference.

## Live adapter and readiness

`runtime_lstm_matched.py` reuses v2 observation assembly and `HeadlightPolicyV2`.
It forecasts once per interval and then scores candidate sets analytically.
Missing/stale required telemetry, invalid demand, missing predictions and scorer
failures force a hold before reactive emergency behavior. Shadow mode makes no
actuator calls. The shared full-model runtime retains its default registration.
Dependency-service telemetry must also be fresh because endpoint scores consume
it. Forecaster and analytic scorer timings are recorded separately in inference
CSV rows (`:forecaster` and `:scorer`); both contribute to inference work.

`experiments/configs/models/lstm-matched-live-policy.json` records every fixed
live setting. Emergency behavior is explicitly disabled in this preparation
configuration. Selected offline weights map to `resource_weight`,
`sla_risk_weight`, `churn_weight`, and `reliability_weight`; the live settings and
mapping are captured separately from offline policy settings.

Build the image with:

```bash
docker build -f ai-module/baselines/Dockerfile.lstm-matched \
  -t headlight-lstm-matched:preparation .
```

`experiments/scripts/deploy_lstm_matched.sh` validates a qualified freeze and
deploys shadow mode. It requires the freeze directory, image, controller-reachable
Prometheus URLs, a readiness run ID and non-evaluation seed through the documented
`HEADLIGHT_MATCHED_*` variables in the script. The hostPath bundle/profile/config
paths must exist on the Kubernetes node hosting the pod. The bundle is read-only.
The pod uses UID/group 1000 and volume group 1000 so the non-root process can
write its action log to the artifacts volume.

Static installation uses the existing `setup_static_baseline.sh` with the new
schema, verifies profile/plan hashes, removes competing autoscalers, provisions
the frozen vector and waits for exact desired/Ready counts. The experiment runner
captures the matched freeze, model/policy provenance, actions and timings.

These adapters and mocked checks do not establish live readiness. The optional
`--live-readiness` flag records the requested check as pending; assigned testbed
access and executed static/shadow evidence are still required. The deployment
template remains shadow-only. Final live actuation/evaluation needs the later
evaluation instruction and its readiness evidence.

## Provisional static-14 amendment (2026-10-12)

### Preparing separate evaluation VMs

Run each controller on its own Linux VM with the repository Python environment
and Docker, kind, kubectl, karmadactl, Helm, istioctl, jq, curl, and envsubst
installed. Raise host inotify limits with
`sudo bash experiments/install_host_inotify_limits.sh` before preparation.

`experiments/scripts/prepare_matched_evaluation_testbed.py` reuses the repository
Kind/Karmada rebuild, monitoring, gateway, and infrastructure preflight helpers.
It **deletes and recreates** karmada-host, cluster1, cluster2, and cluster3 on the
current VM. Use an idle VM with no experiments to preserve on those clusters.
It holds the existing shared campaign lock and refuses an existing preparation
directory. Generated kubeconfigs and environment files remain untracked.

For static, run:

```bash
STATIC_SETUP="results/matched-baselines-v2/testbeds/static-$(date -u +%Y%m%dT%H%M%SZ)"
.venv/bin/python experiments/scripts/prepare_matched_evaluation_testbed.py static --state-dir "$STATIC_SETUP"
source "$STATIC_SETUP/campaign-env.sh"
```

For LSTM on the other VM, run:

```bash
LSTM_SETUP="results/matched-baselines-v2/testbeds/lstm-$(date -u +%Y%m%dT%H%M%SZ)"
.venv/bin/python experiments/scripts/prepare_matched_evaluation_testbed.py lstm --state-dir "$LSTM_SETUP"
source "$LSTM_SETUP/campaign-env.sh"
```

The helper uses advanced-ticket, capacity-vm resources, image-defined MongoDB
storage, the shared gateway, and C=4 on both VMs. This preserves the registered
workload settings; it does not establish equivalent VM performance. It discovers
VM and node reachable Prometheus endpoints. For LSTM it also builds/loads the
runtime image, creates the controller kubeconfig secret, exposes actions-handler
to the member node, and mounts the checkout read-only at the same path inside
every Kind node so the bundle/profile/policy hostPaths resolve.

Preparation does not run policy search or evaluation. Its marker establishes
infrastructure checks only; selected-controller readiness is still checked
during installation. Preview its plan without writes or testbed access with
`--dry-run`. Then prepare the respective amendment and execute the workload
manifests below. Do not rebuild during those runs or reuse the environment after
another rebuild. Previously generated amendments are bound to their checkout
paths; generate them on the destination VM.

The original four-case protocol and its preparation artifacts are preserved.
Because the capacity-readiness stress case uses unvalidated replica-slot caps,
the post-hoc amendment at
`experiments/configs/protocols/matched-baselines-v2-static-3case-amendment.json`
retains that case as secondary and selects static plans on gradual-ramp,
flash-crowd, and diurnal only. Applying the original relative acceptance rule
to those three development cases selects `static-14`; its result is explicitly
**provisional** pending independent variation-seed evaluation and live
readiness. This does not qualify LSTM or the full matched controller comparison.

The append-only selection and static plan are written to
`results/matched-baselines-v2/static-14-three-case-amendment-001/`. On a new
VM, generate them from the versioned 96-episode source, then validate the
record and preview its 15 cells:

```bash
.venv/bin/python experiments/prepare_static_three_case_amendment.py
.venv/bin/python experiments/run_matched_baseline_matrix.py \
  --static-amendment-dir results/matched-baselines-v2/static-14-three-case-amendment-001 \
  --dry-run
```

To regenerate the selection from the unchanged 96-episode source, use
`prepare_static_three_case_amendment.py` with a **new** `--output-dir`; it will
refuse to overwrite an existing amendment directory.

The three run manifests under `experiments/configs/runs/` define the next
variation-seed matrix (seeds 101–105 for each primary workload). Validate them
with `experiments/validate_configs.py` and preview the runner before execution,
for example:

```bash
.venv/bin/python experiments/run_experiment.py \
  --run experiments/configs/runs/static-matched__gradual-ramp__multi-cluster-static.yaml \
  --seeds 101 --dry-run
```

When the testbed is ready, run each manifest with all five seeds and the
explicit `--allow-provisional-static-amendment` flag:

```bash
.venv/bin/python experiments/run_experiment.py \
  --run experiments/configs/runs/static-matched__gradual-ramp__multi-cluster-static.yaml \
  --allow-provisional-static-amendment
.venv/bin/python experiments/run_experiment.py \
  --run experiments/configs/runs/static-matched__flash-crowd__multi-cluster-static.yaml \
  --allow-provisional-static-amendment
.venv/bin/python experiments/run_experiment.py \
  --run experiments/configs/runs/static-matched__diurnal__multi-cluster-static.yaml \
  --allow-provisional-static-amendment
```

This records that the
operator knowingly ran a provisional static-only evaluation; it does not
change its qualification status. Preserve the amendment directory and use the
manifests' reset/capture settings across seeds. The capacity stress case is not
part of this 15-cell variation matrix.

## Provisional LSTM evaluation amendment (2026-10-12)

The original LSTM holdout report remains unchanged: candidate-p95 normalized
MAE was 0.7518 against 0.35 and boundary p95 MAE was 307.0 ms against 300 ms.
The amendment at
`experiments/configs/protocols/matched-baselines-v2-lstm-amendment.json`
records both as failed and waived post hoc for **entry to an independent-seed,
provisional system evaluation**. It retains the demand-error, q90-coverage, and
SLA-Brier gates, which passed. This does not qualify the model under the
original protocol or establish that its controller is competitive.

Before evaluation, prepare the amended release on the VM that will run the
development policy grid. The source `holdout-report.json` and `lstm-bundle/`
are versioned under `experiments/assets/matched-baselines-v2/`, alongside the
original static development episodes and their checksums. Pulling this branch
supplies those inputs, the unchanged protocol, service profile, and live policy;
no separate transfer or LSTM retraining is needed.
This runs eight policy candidates on the three primary development workloads
and seeds 711–713; it does not use evaluation seeds. The command is append-only
and preserves the source holdout report and model bundle:

```bash
.venv/bin/python experiments/prepare_matched_lstm_amendment.py --dry-run
.venv/bin/python experiments/prepare_matched_lstm_amendment.py
.venv/bin/python experiments/run_matched_baseline_matrix.py \
  --lstm-amendment-dir results/matched-baselines-v2/lstm-provisional-three-case-001 \
  --dry-run
```

The three manifests under `experiments/configs/runs/` cover gradual-ramp,
flash-crowd, and diurnal, each with seeds 101–105. They use the same per-run
SLOs as the other evaluation manifests: p95 latency at most 1,000 ms, success
rate at least 99%, and a 60-second maximum violation window. They require the
explicit `--allow-provisional-lstm-amendment` flag for real execution. Run each
only after the amended release has been prepared and the testbed is ready:

```bash
.venv/bin/python experiments/run_experiment.py \
  --run experiments/configs/runs/lstm-matched__gradual-ramp__multi-cluster-static.yaml \
  --dry-run
.venv/bin/python experiments/run_experiment.py \
  --run experiments/configs/runs/lstm-matched__flash-crowd__multi-cluster-static.yaml \
  --dry-run
.venv/bin/python experiments/run_experiment.py \
  --run experiments/configs/runs/lstm-matched__diurnal__multi-cluster-static.yaml \
  --dry-run
```

Build the matched runtime image on that VM and set the controller-reachable
Prometheus endpoints before real runs:

```bash
docker build -f ai-module/baselines/Dockerfile.lstm-matched \
  -t headlight-lstm-matched:preparation .
export HEADLIGHT_MATCHED_LSTM_IMAGE=headlight-lstm-matched:preparation
export HEADLIGHT_CONTROLLER_PROMETHEUS_URL='http://<cluster2-prometheus>,http://<cluster3-prometheus>'
export HEADLIGHT_V2_PROMETHEUS_CLUSTERS=cluster2,cluster3
```

The runner validates amendment artifacts in dry-run mode. Real execution also
requires the explicit `--allow-provisional-lstm-amendment` flag. It selects the
actuation-enabled deployment template only for these amended evaluation runs;
the separate readiness deployment remains shadow-only. Run each workload only
after all three dry-runs pass and the testbed is ready:

```bash
.venv/bin/python experiments/run_experiment.py \
  --run experiments/configs/runs/lstm-matched__gradual-ramp__multi-cluster-static.yaml \
  --allow-provisional-lstm-amendment
.venv/bin/python experiments/run_experiment.py \
  --run experiments/configs/runs/lstm-matched__flash-crowd__multi-cluster-static.yaml \
  --allow-provisional-lstm-amendment
.venv/bin/python experiments/run_experiment.py \
  --run experiments/configs/runs/lstm-matched__diurnal__multi-cluster-static.yaml \
  --allow-provisional-lstm-amendment
```

The evaluation reports paired workload/seed results against Headlight and
static-14. This amendment declares no superiority or non-inferiority margin;
those comparisons remain descriptive. It labels the LSTM result provisional
and keeps both original holdout gate failures visible.
