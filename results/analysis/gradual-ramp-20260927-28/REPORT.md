# September 27/28 gradual-ramp retrospective

Prepared 2026-10-03. This is an analysis of retained artifacts. Seed 101 remains held out; no experiments were launched and no controller, policy, model, or deployment was changed. Acting on these findings is a separate goal.

The largest HeadLight regression occurs during the four-user portion. Its extra SLA violations are tightly associated with pods becoming Ready, rather than a sustained latency or gateway queue problem. The evidence supports investigating application readiness and the frequency of scale-out first. It does not establish that the GNN's forecasts or ranking are inaccurate.

## Inputs and alignment

- HeadLight-v2: `results/headlight-v2-live/guarded-gradual-ramp-c4-seed-101-20260928/seed-101`.
- HPA: `results/headlight-v2-live/paper-grid-candidate-gradual-ramp-seed-101-20260927/hpa/seed-101`.
- KEDA: `results/headlight-v2-live/paper-grid-candidate-gradual-ramp-seed-101-20260927/keda/seed-101`.

All three measured runs use seed 101, 480 seconds of warmup, and 1,200 seconds of measurement. Their retained load profiles are byte-identical (SHA-256 `b1a3d85fce1cd8a4ce44bef382794c8c12fcb2647f389ae789a284cc19cb00ca`), and their workload/resource manifest hashes match. The user confirmed the same host resources and application setup. The runs occurred separately, so incidental host state and request sequences are not guaranteed identical.

Time zero here is the start of measurement, eight minutes after Locust started. The actual load trace, rather than the fallback `capacity_users: 10` in the manifests, establishes C=4. Users rise at measurement seconds 150, 465, and 750. Timestamped request records contain request **start** times; HAProxy also timestamps request arrival. Pod Ready times below come from Kubernetes condition transitions, not the later 15-second Prometheus observation or gateway weight-log timestamp.

## Performance by actual load phase

SLA violations are requests exceeding 1,000 ms. Every measured request returned HTTP 200 with no exception. Percentiles use the same linear interpolation as the repository summaries.

| Measurement time | Users | HeadLight p95 | HPA p95 | KEDA p95 | HeadLight slow / requests | HPA slow / requests | KEDA slow / requests |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0:00–2:30 | 1 | 149.4 ms | 143.2 ms | 178.2 ms | 1 / 284 (0.352%) | 0 / 289 (0%) | 1 / 252 (0.397%) |
| 2:30–7:45 | 2 | 161.9 ms | 154.5 ms | 172.5 ms | 5 / 1,192 (0.419%) | 2 / 1,178 (0.170%) | 2 / 1,165 (0.172%) |
| 7:45–12:30 | 3 | 156.5 ms | 168.1 ms | 158.6 ms | 3 / 1,558 (0.193%) | 2 / 1,631 (0.123%) | 5 / 1,608 (0.311%) |
| 12:30–20:00 | 4 | 175.3 ms | 153.7 ms | 158.1 ms | 12 / 3,216 (0.373%) | 4 / 3,351 (0.119%) | 7 / 3,346 (0.209%) |

HeadLight has lower p95 than both comparators at three users and fewer violations than KEDA there. Its disadvantage grows at four users: p95 is 14.1% above HPA and 10.9% above KEDA; its violation rate is 3.13 times HPA's. Eight of the 13 additional slow requests relative to HPA occur in this last phase. These are descriptive single-run comparisons, not estimates of population effects.

HeadLight's four-user throughput is 7.15 requests/s versus HPA's 7.45 and KEDA's 7.44. This is a closed-loop user workload: longer responses affect completed requests and endpoint mix. The request-count difference is not evidence that the controllers received different user schedules.

## Where the HeadLight spikes occur

| Request start, seconds from measurement | Slow requests | Endpoint(s) | Related Ready transition on receiving cluster |
| --- | ---: | --- | --- |
| 53.8 | 1 | auth | auth cluster3 at 52 s |
| 238.8 | 1 | travel | ticketinfo cluster3 at 237 s |
| 412.4–420.0 | 4 | travel, auth | ticketinfo cluster3 at 411 s; auth cluster2 at 412 s; auth cluster3 at 413 s |
| 472.3–476.4 | 2 | travel | travel cluster2 at 469 s; travel cluster3 at 474 s |
| 595.2 | 1 | auth | auth cluster3 at 593 s |
| 777.7 | 1 | auth | auth cluster2 at 775 s |
| 832.9–837.2 | 6 | auth, route, travel | auth cluster3 at 832 s; route cluster3 at 834 s; route cluster2 at 836 s |
| 1010.9–1013.0 | 3 | auth, route | auth cluster2 at 1008 s; route cluster2 at 1011 s |
| 1078.5 | 1 | auth | auth cluster3 at 1076 s |
| 1141.7 | 1 | travel | travel cluster3 at 1133 s |

HeadLight has 12 auth, 7 travel, and 2 route violations. At 832.9 seconds its longest request is 4,195.6 ms. The group at 832.9–837.2 seconds straddles several services and both clusters. The travel associations with ticketinfo/route are consistent with dependency startup, but the archive does not identify the individual downstream pod serving each call.

## Timing evidence across all controllers

| Controller | Total slow requests | Slow requests within 10 s after a retained Ready transition on receiving cluster | All requests in these 10 s windows | Slow rate inside windows |
| --- | ---: | ---: | ---: | ---: |
| HeadLight-v2 | 21 | 21 | 319 / 6,250 (5.10%) | 6.58% |
| HPA | 8 | 8 | 233 / 6,449 (3.61%) | 3.43% |
| KEDA | 15 | 12 | 287 / 6,371 (4.50%) | 4.18% |

This association is not just a broad overlap with the ramp: only 5.10% of HeadLight requests fall in those windows, and all 21 violations do. With a five-second window, 18 of 21 HeadLight violations and all 8 HPA violations still match. The windows are retrospective diagnostic choices, not selected controller settings or an independent statistical test.

For every slow request in every run, HAProxy reports zero queue time and 0–1 ms connection time. Most latency is in HAProxy's backend response timer. This locates the delay beyond the gateway connection, including the application, sidecar, and downstream calls. It does not distinguish lazy initialization, downstream cold connections, garbage collection, or host CPU contention.

The application readiness probes are TCP probes. A pod can satisfy a TCP probe before its first real transaction and dependency connections are warm. These observations strongly support a startup/readiness explanation; direct per-pod request and application traces are still needed to identify the exact mechanism.

KEDA's three unmatched violations are at 29.3, 497.9, and 502.5 seconds. Before/after pod snapshots are not a complete pod lifecycle history: deleted intermediate pods may be absent. Their cause remains unresolved; the analysis does not assign them to startup by assumption.

## What each controller actually did

HeadLight's measured action file contains **24 changed recommendation records**, comprising 21 reactive-emergency records and 3 predictive scale-out records. There are 18 unique `(service, changed cluster, requested count)` updates. Six records repeat an absolute target before it is observed on member deployments. The previously reported 25 includes one warmup recommendation. Those numbers do not establish 24 or 25 physical placement changes.

Its three predictive records target ticketinfo at 42 seconds and route at 477 and 1,137 seconds. Auth has **no predictive scale-out** in the measurement window: its growth is entirely through the reactive CPU guard. Therefore the auth regression should not be attributed directly to poor GNN forecasts. Candidate risk scores and demand predictions are not retained in the controller log, so model ranking quality cannot be reconstructed from these artifacts.

HeadLight has 16 retained pod Ready transitions during measurement: 8 auth, 3 route, 3 travel, and 2 ticketinfo. HPA has 9; KEDA has 11 retained transitions, with the snapshot limitation above. More transitions expose more requests to the startup latency pattern. HeadLight's transition windows also have a higher slow-request fraction than HPA's; event count alone does not explain the full difference.

HPA and KEDA's action JSONL files are empty. Their reported `action_churn: 0` is an instrumentation artifact: pod counts and gateway weights clearly show scaling. Native HPA metadata reports a 90% CPU target and a 600-second downscale stabilization window. The KEDA controller metadata file is empty. We can describe their observed replica trajectories, but cannot reliably compare their actuation counts with HeadLight's action-log count.

Repeated HeadLight requests reflect an observation gap between HTTP 202 acceptance, the Actions Handler batch, and member deployment changes. Its runtime reads member deployment desired counts, and the handler logs batches at minute boundaries. The handler applies only changed clusters, so the retained trace does not prove that an action overwrote another cluster's desired count. Pending readiness holds are present and should not be mistaken for actuator failures.

## Resource costs with consistent scope

| Controller | Mean Ready workload pods, time weighted | Workload pod-seconds | Workload CPU-seconds | Reported mean pods |
| --- | ---: | ---: | ---: | ---: |
| HeadLight-v2 | 42.90 | 51,480 | 1,428.4 | 44.01 |
| HPA | 39.44 | 47,325 | 1,124.5 | 39.51 |
| KEDA | 42.01 | 50,415 | 1,335.0 | 42.10 |

The original HeadLight namespace totals include its AI controller: 1,200 pod-seconds and 81.8 CPU-seconds. The workload columns remove that deployment; HPA/KEDA controller overhead outside the workload namespace is not measured. Reported mean pods are sampled arithmetic means; the normalized means divide the exact stepwise gauge integral by 1,200 seconds. These metrics count Ready pods, not every pending pod or requested resource allocation.

With workload-only scope, HeadLight uses 8.8% more pod-seconds and 27.0% more CPU-seconds than HPA; versus KEDA, the increases are 2.1% and 7.0%. The resource difference remains after removing the AI controller, but workload CPU data do not by themselves prove resource contention caused the slow requests.

## Recommendations for the next goal

1. Investigate application warmup before traffic admission, using per-pod request traces and startup logs on development seeds. Auth and the travel dependencies are the first places to inspect. Apply any readiness change consistently to all controllers when comparing them.
2. Separate predictive model decisions from reactive guard decisions. Capture model demand/risk scores, candidate choices, observed CPU, ready/pending replicas, and action origin before deciding whether forecasting, guard behavior, or candidate cost is responsible for unnecessary growth.
3. Reconstruct submission → CRP update → member desired count → pod Ready → first real request. The repeated absolute requests and route's 477-second predictive recommendation need this chain to explain their propagation delays. Do not count HTTP 202 as readiness or duplicates as replica growth.
4. Select and validate changes on development seeds 401/403/407, preserving seed 101 as held out. Do not fit thresholds, delays, or objective weights to the spike times above.

No controller change is selected by this report, and no new experiment was run. These recommendations identify what to establish in the separate action goal.

## Reproduction and derived data

Run `python3 results/analysis/gradual-ramp-20260927-28/analyze.py` from this checkout. The script reads retained artifacts and writes derived CSV/JSON files only. It imports metric formulas from `experiments/lib/metrics.py` and requires no third-party packages.

- `phase_metrics.csv`: metrics for the four actual user-count phases.
- `minute_metrics.csv`: 60-second request metrics and workload resource integrals.
- `slow_requests.csv`: all slow backend responses and nearby pod Ready transitions.
- `pod_ready_events.csv`: exact retained Ready condition timestamps.
- `headlight_requests.csv`: changed recommendation records, including the warmup record.
- `readiness_association.csv`: five-, ten-, fifteen-, and thirty-second sensitivity windows.
- `summary.csv`: aggregate metrics with workload-only resource scope.
- `provenance.json`: source hashes and checks. Recalculated totals, p95, and SLA match the original summaries; gateway request and slow-response counts reconcile; all source hashes stayed unchanged.
