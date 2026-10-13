# Headlight v1 recording verification — October 10, 2026
Evidence note: Dry-run validation is not measured evidence; any measured results here apply only to the run and scope explicitly described.

## Scope

This verifies the additive recording implementation offline. It does not qualify live deployment, data collection, forecast accuracy or revised capacities. The frozen model, scaler, capacity values and policy remain unchanged. Synthetic observations and simulated Kubernetes/action services are used with the **real frozen v1 checkpoint**; these inputs are functional fixtures, not new calibration data.

## Behavioral checks

Eight new checks passed:

1. Across 48 intervals, recording on/off produced exactly identical recorded policy predictions, policy decisions, proposal/action files, submitted placement batches and idempotency keys. The scenario includes warmup, reactive triggers, missing/fill/stale telemetry, incomplete state, failed requests and readiness lag. Recorded scaled input values match the actual runtime tensor exactly; window timestamps and phase ordering are checked. Every recorded interval has observation, decision and actuation evidence.
2. Reaching the recording byte limit disables recording without changing predictions or actions.
3. An unwritable diagnostic file disables recording without changing predictions or actions.
4. Broken stdout while reporting a recording error does not propagate into controller behavior.
5. The real `run_forever` scheduling loop, with a simulated clock advanced by measured execution cost, produces the same 40 timestamps at 15-second intervals with recording off/on. This does not test live scheduling jitter or catch-up after an API stall.
6. Enabling per-endpoint capture leaves collector values, masks, ages, staleness and the 14 query requests identical.
7. Offline outcome analysis deduplicates copies, joins exact future timestamps, produces SLA scores and distinguishes complete member evidence.
8. The host stdout follower retains diagnostic/error records without counting them as controller actions.

The dedicated file contains eight test functions. The targeted controller/recording/run-evidence suite passed **44 tests**. The full project suite then passed **285 tests in 115.31 seconds**. Full test log (`results/analysis/headlight-v1-recording-verification-20261010/pytest.log`).

Evidence: [tests](../../ai-module/tests/test_v1_diagnostics.py).

## Regression found and fixed

The non-executable draft was initially placed under `experiments/configs/protocols`. The existing validator scans every protocol file there, so the draft's intentionally separate schema broke resolution of existing v3 runs. The broader checks exposed five failures.

The draft was moved to [the research documentation directory](protocols/headlight-v1-revised-draft.yaml). The executable config validator was not weakened or changed. The 44 targeted tests then all passed. The v3 frozen-release check reports `valid: true`, with unchanged protocol hash `833d85432bb646181a173d8991bd9fbfec3558dbb72dda4191891d7e55748545`.

## Local overhead benchmark

Three off/on repetitions ran in six isolated processes, alternating execution order. Each process executed 120 intervals with the same real checkpoint, two Torch threads, simulated telemetry/state/actions, real diagnostic/action fsyncs, and stdout redirected to a real flushed file. Each mode contributes 291 intervals after lookback warmup.

| Measurement | Recording off | Recording on |
|---|---:|---:|
| Median interval duration | 12.85 ms | 35.44 ms |
| p95 interval duration | 14.08 ms | 37.71 ms |
| Maximum steady interval duration | 15.47 ms | 86.09 ms |
| Mean maximum sampled process RSS across repetitions | 393.92 MiB | 394.87 MiB |

Incremental median elapsed time was **22.59 ms**. Enabled p95 consumed approximately **0.251% of the 15-second interval**. Every process made 13 simulated placement requests, and no enabled recorder hit its byte limit or disabled itself.

Diagnostic data averaged approximately **90,243 bytes per interval**. At this fixture's payload cardinality, 720 intervals would produce approximately **62 MiB** in three hours. This is a descriptive projection, not a storage guarantee: real per-pod metric series and replica counts can increase payload size. Host copies and stdout logs add storage beyond the pod diagnostic file.

RSS is a descriptive independent-process measurement, not an exact allocation delta or a guarantee of fitting inside live memory limits. Recorded/source/model dependencies in this local Python environment may differ from the deployed image.

Evidence: benchmark JSON (`results/analysis/headlight-v1-recording-verification-20261010/benchmark.json`), [benchmark script](../../experiments/scripts/benchmark_v1_recording.py), freeze check (`results/analysis/headlight-v1-recording-verification-20261010/freeze-check.json`).

## Reproduction

```bash
.venv/bin/python -m pytest -q ai-module/tests/test_v1_diagnostics.py
.venv/bin/python -m pytest -q ai-module/tests/test_controller.py ai-module/tests/test_v1_diagnostics.py experiments/tests/test_run_evidence.py
.venv/bin/python experiments/scripts/benchmark_v1_recording.py --output /path/to/new-benchmark.json
.venv/bin/python experiments/freeze_research_v3.py --check
```

The benchmark creates temporary local files, performs no external requests and deletes those files after measuring them. Its retained output records source hashes and measurement limitations.

## What remains before collecting development data

- Finalize numerical acceptance/profiling criteria and lock the revised development protocol.
- Implement the versioned collector/seed enforcement, outcome tail, and evidence-completeness gate.
- Rebuild the controller image and qualify the actual pod filesystem, stdout transport, host follower and recording volume under representative service/replica cardinality.
- Measure cadence, prediction/action parity, logging overhead, CPU throttling, and sustained host-memory feasibility in the live environment using authorized readiness data.
- Begin independent development collection only after those checks pass; retain at least 180 seconds of outcome telemetry after the last assessed prediction.

The future new bundle/capacity configuration remains a material methods revision and must be frozen separately before paired evaluation. This verification does not select replacement model or capacity values.
