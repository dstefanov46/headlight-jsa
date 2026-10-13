# HeadLight v2 diagnostics and one emergency-disabled run

## Scope and authorization

Implement and verify diagnostics first, then the emergency-disabled switch, then rebuild this host's Kind/Karmada testbed, verify the deployed image and a short development canary, and run one complete emergency-disabled cell. The user's October 4 clarification replaces the initial six-cell design with one cell and explicitly selects seed 101 to match September 27/28. Do not retrain or tune. Preserve unrelated outputs.

The full run uses the retained C=4 gradual-ramp load profile and advanced-ticket mix, the same application images, resources, TCP readiness probes and shared gateway, 480 seconds warmup and 1,200 seconds measurement. Historical comparisons are descriptive; a rebuilt host is not a newly paired hybrid run.

## Implementation and gates

1. **Diagnostics:** reuse candidate scores from actual control, independently score skipped emergency services, and evaluate local model actions on an isolated copy of the interval's initial policy memory. Reuse the strict decision-record helper. Log forecasts, objective scores, observed freshness, guard interventions, action acceptance and provenance. Store content-addressed exact tensors with an explicit storage limit. Failures must not affect control. Tests compare identical state sequences with diagnostics on/off, including inference and storage failures and interval suppression.
2. **Ablation:** hybrid remains default. One explicit configuration/CLI switch bypasses only emergency selection and emergency priority. Candidate generation, model, objectives, bounds, readiness, missingness, cooldown, scale-in checks and predictive serialization remain unchanged. Tests pin these invariants.
3. **Deployment:** rebuild the local testbed using the existing procedure; retain previous local state directories. Build the actual runtime image, capture source revision/content hashes and image ID, load it into Kind, and inspect deployed pod image IDs. Capture complete effective policy and runtime configuration. Run and inspect a short development canary before the full run.
4. **Execution:** reset using the existing procedure, run exactly one cell, archive diagnostics/tensors, telemetry, readiness/events and actuator outcomes under a unique ID. Check exact load-profile hashes, duration, seed, images and configuration. Do not retry for poor performance or tune after the canary.
5. **Analysis:** reproduce request-level success, latency percentiles, >1,000 ms violations, throughput, workload/controller resource costs and load phases. Distinguish forecasts from unexecuted candidate counterfactuals and recommendations from confirmed deployment/readiness. Report unresolved causes; no graph-free comparison exists.

## Evidence to retain

Red/green regressions, default-mode equivalence, sample strict records, replay tensor/hash checks, measured overhead, image/deployment verification, canary results, full-run original data, effective configuration, source provenance, exact run and analysis commands. Dry-run validation is not measured evidence.

## Current state

- Base implementation: `2bba204` on `codex/gnn-synthetic-training`.
- No repository agent guidance file was found in this checkout or its parent directories.
- Kind/Karmada, monitoring, gateway and the original TrainTicket workload have been rebuilt on this host. All 18 workload pod templates and 19 shared deployed container image IDs match the retained September evidence.
- The seed-401 shadow canary passed: 45 replayable scored records, zero emergency interventions and zero capture/inference/storage errors. Replay reproduced all five model outputs.
- The one seed-101 full cell completed after the existing reset procedure. It produced 6,466 successful requests with p95 147.09 ms and eight requests above 1,000 ms. Its actual trace matches the September C=4 trace byte-for-byte. No model or policy parameters were tuned.
- All 85 AI-module tests and 153 experiment tests pass. Offline capture overhead and replay evidence are retained under `results/headlight-v2-live/diagnostic-verification-20261004`. The deployed controller source hashes match the built source, and the node container image configuration digest matches the Docker build ID.
- The derived comparison is in `docs/research-v4/headlight-v2-emergency-disabled-analysis.md` and `results/analysis/emergency-disabled-20261004/`. Three commits preserve implementation, workflow documentation, and selected evidence; unrelated historical result directories remain untouched.

## Commands used on this host

The host environment file `/tmp/headlight-ablation-env.sh` points at the rebuilt kubeconfigs and the pinned controller image. Its non-secret `HEADLIGHT_*` settings are also retained in the full run's `provenance/execution-env.json`; kubeconfig credentials remain outside the archive.

Verification:

```bash
.venv/bin/python -m unittest discover -s ai-module/tests
.venv/bin/python -m unittest discover -s experiments/tests
.venv/bin/python experiments/scripts/benchmark_v2_diagnostics.py \
  --output results/headlight-v2-live/diagnostic-verification-20261004
.venv/bin/python experiments/scripts/replay_v2_diagnostics.py \
  --records results/headlight-v2-live/emergency-disabled-canary-seed-401-20261004/seed-401/raw/diagnostics/decisions.jsonl \
  --bundle results/headlight-v2-live/bundle-full-seed-601 --service ts-auth
```

The benchmark refuses an existing output directory. Its overhead measurements use synthetic input windows and the actual frozen checkpoint; they are not a live workload overhead comparison.

Canary and the single full cell:

```bash
source /tmp/headlight-ablation-env.sh
.venv/bin/python experiments/run_emergency_disabled_canary.py \
  --output-dir results/headlight-v2-live/emergency-disabled-canary-seed-401-20261004
export HEADLIGHT_V2_SHADOW_EVIDENCE="$PWD/results/headlight-v2-live/emergency-disabled-canary-seed-401-20261004/shadow-smoke.ok"
.venv/bin/python /tmp/headlight-full-cell.py
```

The full-cell wrapper is retained as `readiness-watch/capture-command.py` in the output. It records timestamped Kubernetes watch events and executes:

```bash
.venv/bin/python experiments/run_headlight_v2_live.py \
  --run experiments/configs/qualification/headlight-v2-emergency-disabled-gradual-ramp-seed-101-20261004.yaml \
  --output-dir results/headlight-v2-live/emergency-disabled-gradual-ramp-c4-seed-101-20261004
```

The config retains the runner's reserved legacy `output_dir`; the actual gateway output is selected explicitly by `--output-dir` and recorded as `gateway_output_dir` in the requested config. The initial path-validation failure occurred before reset, deployment or load generation and is retained under `emergency-disabled-launch-validation-failure-20261004`. The subsequent launch is the sole full cell.

After collection:

```bash
.venv/bin/python experiments/scripts/analyze_v2_emergency_disabled.py
.venv/bin/python experiments/scripts/replay_v2_diagnostics.py \
  --records results/headlight-v2-live/emergency-disabled-gradual-ramp-c4-seed-101-20261004/seed-101/raw/diagnostics/decisions.jsonl \
  --bundle results/headlight-v2-live/bundle-full-seed-601 --service ts-auth
```

Analysis writes a separate directory, `results/analysis/emergency-disabled-20261004`, and preserves the September interpretation and original evidence. All request-level violations remain in aggregate metrics. Forecast comparisons use future collected 90-second rate estimates, so samples overlap and cannot establish independent quantile calibration. Unselected candidate performance estimates have no observed counterfactual outcome.

The seed controls the retained concurrency trace. The existing Locust harness uses randomized task selection and wait times, and `secrets.choice` for station pairs, so this is not an identical request-by-request replay. The travel date is fixed at `2021-07-15` in the existing harness. Compare the observed endpoint mix as well as the load phases.

Diagnostic verbosity can rotate Kubernetes stdout logs during a full cell. The exact diagnostic records and tensors are separately retained under `/artifacts/diagnostics`. For this cell, retained CRI log segments are also recovered from the Kind node and reconstructed with `experiments/scripts/recover_v2_controller_logs.py`, including partial lines crossing segment boundaries. The analysis prefers that complete stream when it is present.

```bash
.venv/bin/python experiments/scripts/verify_v2_diagnostic_artifacts.py \
  --records results/headlight-v2-live/emergency-disabled-gradual-ramp-c4-seed-101-20261004/seed-101/raw/diagnostics/decisions.jsonl
.venv/bin/python experiments/scripts/recover_v2_controller_logs.py \
  --pod-json results/headlight-v2-live/emergency-disabled-gradual-ramp-c4-seed-101-20261004/provenance/full-deployed-controller-verification.json \
  --output-dir results/headlight-v2-live/emergency-disabled-gradual-ramp-c4-seed-101-20261004/provenance/controller-log-recovery
```

The recovery command is scheduled for workload completion while the node still retains the controller pod logs. It preserves the source CRI files and their hashes.
