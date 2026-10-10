# Headlight v1/v2 memory comparison, 2026-10-09

## Finding

The shared host/storage setup does not explain the version difference by itself. The retained evidence shows that v1 creates substantially more application capacity than the latest v2 configuration. V1's forecast-to-replica conversion, reactive guard and simultaneous service changes are the leading explanation for exhausting the same host's memory headroom. The failed seed-101 controller trace is missing, so the exact contribution of each policy path in that attempt remains unconfirmed.

This comparison covers the nine completed v2 cells from October 4–5, including the emergency-disabled gradual-ramp seed-101 run, the v1 development smoke from October 9, and the failed v1 gradual-ramp seed-101 attempt. No live experiment, deployment, test or policy change was performed for this investigation. Derived values, source paths, file hashes and accounting caveats are retained in [comparison evidence](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v1-matched-comparison/investigation-20261009T2205Z/v1-v2-memory-comparison.json).

## What matches

- The v2 host snapshot records 16 CPUs and `MemTotal: 49333824 kB`, consistent with the v1 investigation's host. V2 already had about 20.17 GiB of shared memory and no swap. The first v1 OOM dump shows about 19.97 GiB of shared memory. These are snapshots, not continuous host traces, but they do not support a new shared-memory increase as the distinguishing cause. [V2 host snapshot](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v2-live/emergency-disabled-gradual-ramp-c4-seed-101-20261004/provenance/host.json), [v1 OOM dump](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v1-matched-comparison/investigation-20261009T2205Z/first-oom.log:45).
- V1 and v2 seed-101 gradual-ramp load-profile bytes match: SHA-256 `b1a3d85fce1cd8a4ce44bef382794c8c12fcb2647f389ae789a284cc19cb00ca`. Both use C=4, 480-second warmup and 1,200-second measurement.
- The rendered advanced-ticket YAML bytes match: SHA-256 `6283b88c36e5f514264fc43e254b9f1890338129204b12ec505fbae5e0c0c0d0`. Application images, resources and readiness probes therefore match at the rendered-manifest level.
- Both controllers use the 6+8 per-service bounds. Neither has a hard aggregate physical-host memory budget. V2's resource objective is a selection cost, not a memory reservation system.

## Controller differences

| Behavior | Frozen v1 | Latest deployed v2 |
| --- | --- | --- |
| Replica selection | Divide forecast request rate and CPU by calibrated per-pod capacities; choose the larger requirement | Score complete placements using action-conditioned SLA/reliability predictions, resource cost and churn |
| Reactive scale-out | Enabled; fresh CPU utilization above 0.8 or p95 above 1,000 ms can add capacity even before forecasts are ready | Explicitly disabled by `HEADLIGHT_V2_DISABLE_REACTIVE_EMERGENCY=1` in all nine cells |
| Total increase per service decision | Up to 2 | Up to 1 |
| Service changes per interval | Independent decisions can change multiple services together | One model-selected service change retained; other proposals become holds |
| Scale-in conditions | 12 healthy windows and 180-second cooldown; forecast target must be below current count | 3 healthy windows and 60-second cooldown with candidate/telemetry safety checks |
| CPU rate window | 60 seconds | 90 seconds |

Both have readiness/pending-actuation guards; v1 does not simply ignore pending replicas. V2's additional 240-second reactive pending guard is present in the deployed revision, but emergency scaling was disabled in these cells. Likewise, faster scale-in is a policy difference, not evidence that scale-in caused v2's lower footprint: the latest action records contain no reductions in total service replicas.

Source: [v1 policy](/home/stefanovaleksandar130/headlight-jsa/ai-module/ai-module/headlight/policy.py:260), [v2 policy](/home/stefanovaleksandar130/headlight-jsa/ai-module/ai-module/headlight/policy_v2.py:850), [v2 execution settings](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v2-live/emergency-disabled-gradual-ramp-c4-seed-101-20261004/provenance/execution-env.json).

## Concrete v1 scaling pressure

The frozen capacity file's SHA-256 is `2083d30301bcafe6f56e49ce20a629aaed760c7cb65a506366e27c9fac5dd43f`, matching the v1 bundle metadata. Its estimator uses the 10th percentile of positive per-pod request rate and CPU consumption in healthy calibration windows. This measures a conservative observed workload level; it does not establish the maximum sustainable per-pod throughput. [Estimator](/home/stefanovaleksandar130/headlight-jsa/ai-module/ai-module/headlight/features.py:316), [frozen capacities](/home/stefanovaleksandar130/headlight-jsa/results/calibration/headlight-bundle/capacity.json).

Actual forecasts retained in the v1 smoke produce these requirements under the deployed formula:

| Service | Example forecast / capacity | Uncapped requirement | Forecast target after ceiling |
| --- | --- | ---: | ---: |
| ts-travel | 2.896 requests/s / 0.04444 requests/s per pod | 66 | 14 |
| ts-station | 3.701 requests/s / 0.09524 requests/s per pod | 39 | 14 |
| ts-ticketinfo | 3.700 requests/s / 0.13382 requests/s per pod | 28 | 14 |
| ts-route | 0.519 CPU cores / 0.00518 cores per pod | 101 | 14 |

The step limit prevents immediate jumps to 14; these recorded actions move, for example, from 6 to 8 replicas. The calculated target remains 14, so subsequent eligible decisions can continue increasing replicas. These are actual smoke forecasts, not invented inputs or a replay of the missing seed-101 trace.

V1's reactive threshold also uses CPU consumption divided by CPU *requests*. For Java pods the request is 50m plus the sidecar's 20m. A utilization of 0.8 is therefore approximately 56m across that pod's containers, not 80% of the VM or CPU limit. The v2 diagnostic trace contains `ts-auth` utilization 1.174 with p95 latency 244.5 ms; its CPU trigger is recorded but does not cause emergency scaling because that path is disabled. Low request-normalized thresholds and forecast capacity conversion can both increase v1 replicas without client SLA failure. [CPU query](/home/stefanovaleksandar130/headlight-jsa/ai-module/ai-module/headlight/features.py:502).

## Observed footprint

| Retained run | Maximum complete application/database targets | Maximum sampled Ready application/database pods | Maximum sampled application/database working set |
| --- | ---: | ---: | ---: |
| V1 seed-17 smoke, 600 seconds | 66 | 54 | 25.48 GiB |
| V2 gradual-ramp seed 101, 1,200-second measurement | 45 | 45 | 16.80 GiB |
| All nine latest v2 cells | 42–49 | 41–48 | 15.52–18.40 GiB |

Targets include all 18 services and fixed databases. Ready pods use retained Prometheus Ready series; memory sums `ts-*` pod working-set series, including their containers. Targets and sampled maxima are different quantities. The v1 smoke and v2 cells are different workloads/seeds/timing, so this table is footprint evidence rather than a paired performance benchmark. Shared mappings can appear in RSS/working-set accounting; do not add these aggregates to host shared memory as an exact memory balance.

The v1 smoke recorded 15 changed service decisions: nine `reactive-guard`, two `forecast-and-reactive-guard`, and four `forecast-capacity`. Eight changed decisions had no forecast yet. Up to four services changed at the same timestamp; v2 changed at most one per timestamp. V1 controller working set peaked near 0.30 GiB in the smoke, while the application/database footprint was much larger.

At the first seed-101 OOM, the kernel lists 52 Java processes and 14 MongoDB processes, compared with 22 Java containers plus 14 database pods in the v1 pre-workload snapshot. This is consistent with substantial application scaling and a footprint near 66 app/database processes. It is not an exact service-to-pod mapping. Just before OOM, gateway ready endpoints had grown from 1+1 to auth 3+3, route 2+2 and travel 3+5. [OOM process summary](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v1-matched-comparison/investigation-20261009T2205Z/journal-summary.json), [gateway evidence](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v1-matched-comparison/investigation-20261009T2205Z/attempt-evidence-summary.json).

## Next diagnostic step

### Forecast error versus capacity conversion

A follow-up calculation substituted measured calibration request rate and CPU consumption for model outputs to isolate the conversion. Among 404 aligned `ts-travel` frames satisfying the capacity estimator's healthy criteria, 400 would calculate the 14-replica ceiling from those observations alone. For example, at timestamp `1787151542`, three observed replicas handled 0.68889 requests/s with p95 916.67 ms and CPU utilization 0.301. The request-rate conversion alone calculates `ceil(0.68889 / 0.04444) = 16`, clipped to 14. No forecast, reactive guard or probability adjustment is involved in this calculation. This establishes scaling pressure from the conversion independently of forecast error.

These are descriptive aligned calibration frames, including the loader's existing bounded forward fill. Substituting present observations is a diagnostic calculation, not a backtest against future demand. Forecast overprediction may also contribute, but the retained seed-101 data cannot establish its contribution. A forecast accuracy check must compare the correct future horizon and request/CPU units with per-service observations; the smoke's retained request-rate export is namespace-wide, so it cannot provide a direct per-service request forecast backtest. [Calculation and source hashes](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v1-matched-comparison/investigation-20261009T2205Z/ts-travel-observed-capacity-conversion.json).

Audit the frozen v1 capacity conversion against calibration coverage and retained development forecasts before another evaluation run. Use a development canary with the improved action/host recording to distinguish forecast-driven maximum targets from reactive-driven growth and verify sustained memory headroom. Preserve the frozen v1 policy/model for the registered comparison; changing calibration, guards, serialization or replica bounds creates a separate variant. Persistent storage remains a way to reclaim host headroom and survive reboot, but the v1-specific scaling behavior now deserves equal attention in the recovery plan.
