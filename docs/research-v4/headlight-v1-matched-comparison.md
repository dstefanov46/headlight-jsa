# Headlight-v1 matched comparison

This path runs Headlight-v1 with the shared gateway and checks each workload and seed against the retained HPA and KEDA evidence. It accepts only seeds 101–103, the three paper workloads, and capacity C=4. It records the baseline references with each run.

## On the test VM

Run the targeted regression tests:

```bash
python3 -m pytest experiments/tests/test_matched_v1_comparison.py experiments/tests/test_trainticket_gateway.py
```

Set the gateway protocol and point to the existing baseline source manifest:

```bash
export HEADLIGHT_GATEWAY_PROTOCOL_PATH=experiments/configs/gateway-protocols/research-v4-gateway.yaml
BASELINES=results/headlight-v2-live/seed101-103-aggregate-20261005/source-manifest.json
```

First, dry-run each workload into a new output directory. The runner confirms that both baseline traces, gateway, timing and rendered workload manifests match the selected seed and C=4 workload. The live evaluation also validates the frozen v1 release before starting.

```bash
HEADLIGHT_EXPERIMENT_OUTPUT_DIR=results/headlight-v1-matched-comparison/dry-run/gradual-ramp \
python3 experiments/run_experiment.py --run experiments/configs/runs/headlight-gradual-ramp-multi-cluster-headlight.yaml --seeds 101,102,103 --dry-run --matched-baseline-manifest "$BASELINES"

HEADLIGHT_EXPERIMENT_OUTPUT_DIR=results/headlight-v1-matched-comparison/dry-run/flash-crowd \
python3 experiments/run_experiment.py --run experiments/configs/runs/headlight-flash-crowd-multi-cluster-headlight.yaml --seeds 101,102,103 --dry-run --matched-baseline-manifest "$BASELINES"

HEADLIGHT_EXPERIMENT_OUTPUT_DIR=results/headlight-v1-matched-comparison/dry-run/diurnal \
python3 experiments/run_experiment.py --run experiments/configs/runs/headlight-diurnal-multi-cluster-headlight.yaml --seeds 101,102,103 --dry-run --matched-baseline-manifest "$BASELINES"
```

If the dry-runs pass, smoke-test the gateway and v1 controller on the VM. Then run the same three commands without `--dry-run`, using fresh output directories under `results/headlight-v1-matched-comparison/` instead of the `dry-run` paths. Each run refuses an output directory that already contains files.

Review `raw/matched_baseline_comparison.json` for each seed. It records the HPA and KEDA source cells, trace hash, gateway reference and capacity-contract provenance. A missing artifact, changed gateway, mismatched trace, timing or rendered workload manifest stops that cell before its experiment starts.

The local archive is incomplete for this guard: 16 of the 18 referenced HPA/KEDA cells do not retain `raw/workload_manifest_hashes.json`. Only the gradual-ramp seed-101 pair currently has those files. Check the original complete bundles on the VM and restore the missing recorded artifacts before running the nine-cell comparison. Do not generate substitute hashes from today's code and present them as historical deployment evidence.

Matched dry-runs explicitly generate C=4 profiles even if no capacity environment variable is set. The saved `manifest.yaml` includes the matched source manifest, and bundle validation requires the comparison evidence and checks its trace and cell identity. Ordinary workload generation retains its existing capacity selection.

If the VM has a separate gateway-qualified capacity contract, set `HEADLIGHT_CAPACITY_CONTRACT` to it and the runner checks its gateway reference. If it does not, the matched path checks the retained C=4 contract plus the exact completed HPA/KEDA traces at C=4. The output records `gateway_protocol_matches: false` in that case, so the inherited contract is not represented as a gateway-specific capacity qualification.

## Live failure evidence

The runner records `raw/attempt_status.json` and an append-only `raw/attempt_events.jsonl` for live attempts. Phases and workload boundaries are saved while the attempt runs. An exception or interruption marks the attempt `invalid`; an incomplete live attempt is never labeled `dry_run`. `valid` is recorded only after bundle validation.

`environment.json` records hashes of the runner, evidence helper and gateway updater sources alongside the Git commit, so local harness edits are identifiable in later investigations.

Headlight v1 writes proposals to `/artifacts/proposals.jsonl` before actuation and outcomes to `/artifacts/actions.jsonl` after actuation. Both are flushed to stdout for continuous host recording. The runner retains `raw/controller_proposals_live.jsonl`, `raw/controller_actions_live.jsonl`, and `logs/controller-stream.log`, reconnecting after stream exits. Final action collection merges with the host copy without replacing it with an empty API response. Proposals remain separate from outcomes so unconfirmed intentions do not count as applied actions. This recording requires a rebuilt controller image containing the updated runtime.

The runner samples host available memory, shared memory, swap, memory pressure and filesystem space every five seconds into `raw/host_resources.jsonl`. These are diagnostics; they do not change the model, policy, C=4 or replica bounds.

During the workload, gateway updater exit or stale updates terminate the wait and invalidate the attempt. Failure collection collects independent host/kernel, Kubernetes and controller/gateway/Actions Handler diagnostics concurrently within a shared budget. Partial requests are saved before requesting Locust deletion. Available Prometheus data is retained before controller shutdown. `raw/failure_collection.json` distinguishes collected, failed and skipped stages. Cleanup errors are recorded separately and preserve the original failure. Missing API access may prevent additional collection; already streamed host records remain available.

Deadlines are configurable: `HEADLIGHT_API_COMMAND_TIMEOUT_SECONDS` defaults to 60, `HEADLIGHT_GATEWAY_MAX_STALENESS_SECONDS` to 60, `HEADLIGHT_FAILURE_COLLECTION_TIMEOUT_SECONDS` to 30, and the controller's `HEADLIGHT_STATE_READ_TIMEOUT_SECONDS` to 15. Explicit Kubernetes wait timeouts retain their planned workload/readiness duration. A failed cleanup request is recorded and may require operator cleanup after API recovery.

If any member's deployment query times out, fails or returns malformed JSON, the shared v1/LSTM runtime holds scaling decisions using the existing absent-service guard. An unavailable member is not treated as a known zero-replica placement. Healthy-state policy behavior and replica bounds remain unchanged.

## Local verification, 2026-10-09

The audit used isolated test dependencies and a temporary copy with the repository's original LF bytes. Windows checkout conversion otherwise changes frozen protocol hashes. No frozen files in the working checkout were normalized, and no Kubernetes operations or measured experiments were started.

Corrections made during the audit:

- Matched dry-run profiles now use explicit C=4 rather than the ordinary C=10 fallback. The generated trace is checked against the validated baseline hash before cluster operations.
- The matched source setting is saved in the top-level run manifest before seed execution.
- Baseline evidence must include actual measurement timestamps with the expected duration and requests within that window. Header-only request files are rejected.
- Bundle validation requires the matched comparison report and verifies its trace, controller, workload, seed, gateway and baseline identities.
- Repository-relative protocol paths use forward slashes on Windows as well as Linux. Normal workload generation and capacity selection remain unchanged.
- The missing-controller regression test now expects the actual error message.
- Matched preflight rejects shadow mode and conflicting Locust cluster, gateway URL or transaction mode before cluster operations. After installation, the deployed controller must have active actuation configured and an available replica. Its runtime evidence is retained and required by live bundle validation.
- Baseline artifact paths must belong to the referenced run and seed. Their content hashes are recorded, preventing a source row from mixing different runs' artifacts.
- Both sides of a matched comparison require the actual configured warmup and full measurement duration. Ordinary campaigns retain their existing timing tolerances.

Verification results:

- The final matched-comparison and existing gateway test batch passed all 27 tests and ten subtests. This includes 20 matched-comparison tests covering C=4 dry-runs, saved manifests, provenance, fresh-output protection, capacity-fallback restrictions, mixed-artifact rejection, runtime settings, active-controller verification and matched timing.
- The existing gateway, experiment, capacity-qualification and artifact-validation tests produced 96 passes, two skipped optional Torch-dependent tests and two failures. Both failures reproduced with the original runner and capacity code, using only the forward-slash protocol-path fix to permit Windows configuration loading. They concern Windows replacement of read-only capacity files and a platform-sensitive setup-script path assertion. Recheck these tests on the Linux VM.
- A dry-run against the real retained gradual-ramp seed-101 HPA/KEDA pair passed.
- Read-only checks of all 18 baseline cells found matching C=4 trace hashes, actual warmup offsets, measurement durations and gateway hashes.
- Python syntax checks and `git diff --check` passed.
- Two additional existing Locust-mode/controller-setup regression tests passed after the runtime-settings extraction. Independent read-only follow-up confirmed that the four review findings were resolved and found no concrete regression within those fixes.

Temporary audit copies and isolated dependencies were removed after verification. Original experiment archives and frozen working-checkout artifacts were preserved.

Readiness: proceed to VM preflight and smoke tests. The full nine-cell matched campaign still requires the missing historical workload-manifest hashes from the complete original VM bundles. Live v1 model loading, image identity, telemetry, routing and CRP enforcement have not been exercised by this local audit.
