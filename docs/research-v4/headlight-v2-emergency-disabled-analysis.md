# HeadLight v2 emergency-disabled seed-101 result
Evidence note: Dry-run validation is not measured evidence; any measured results here apply only to the run and scope explicitly described.

This is one matched C=4 gradual-ramp cell on 2026-10-04, using the same seed-101 load profile, advanced-ticket application manifests, images, resource templates, readiness probes and gateway setup retained from September 27/28. The profile hash is `b1a3d85fce1cd8a4ce44bef382794c8c12fcb2647f389ae789a284cc19cb00ca`. The run used 480 seconds of warmup and 1,200 seconds of measurement. The model checkpoint, objective weights and policy parameters were frozen; only reactive emergency selection and emergency-priority serialization were disabled.

The request generator uses the seed-controlled user-count shape, while task selection, wait times and station-pair selection remain randomized by the existing Locust harness. Results are therefore aggregate and phase-level comparisons, not request-by-request pairs.

## Request and resource results

| controller | requests | success | p95 ms | p99 ms | over 1 s | violation rate | workload pod-s | workload CPU-s | controller CPU-s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| emergency-disabled, Oct 4 | 6,466 | 100% | 147.09 | 233.44 | 8 | 0.124% | 46,935 | 1,039.97 | 92.64 |
| hybrid HeadLight, Sep 28 | 6,250 | 100% | 163.37 | 267.92 | 21 | 0.336% | 51,480 | 1,428.45 | 81.80 |
| HPA, Sep 27 | 6,449 | 100% | 156.75 | 246.49 | 8 | 0.124% | 47,325 | 1,124.48 | 0 |
| KEDA, Sep 27 | 6,371 | 100% | 160.72 | 240.57 | 15 | 0.235% | 50,415 | 1,334.97 | 0 |

The emergency-disabled run had lower workload CPU and pod-seconds than the historical hybrid run, but it also served a different randomized request mix and is a rebuilt-host comparison. The controller consumed 92.64 CPU-seconds and one controller pod for the 1,200-second measurement. HPA and KEDA controller overhead is not included in their retained namespace telemetry, so those zeroes mean no separate controller series was retained.

All eight over-1-second client requests were successful HTTP 200 responses. Seven matched gateway records; one auth request had no matching gateway line, so its cluster and readiness association remain unresolved. The analysis retains all eight violations. It does not exclude startup-related violations.

## What the diagnostic trace shows

There are 80 measurement intervals and 1,440 service records. Four hundred records had complete model forecasts and 400 exact replay captures; fixed services and stale-input records are retained with explicit statuses. All 1,365 tensor references in the full run resolve to 850 content-addressed artifacts whose hashes, shapes, dtypes and candidate axes verify. Diagnostic storage used about 41.6 MB, below the 128 MiB cap. There are no capture, storage, inference or interval-completeness errors.

The disabled run recorded 127 CPU threshold breaches across 68 intervals, but zero emergency interventions. The model permitted 16 local changed proposals and 13 predictive actions were acknowledged by the actuator. Three additional model changes were held behind interval serialization. The first accepted request was a predictive `ts-route` placement in cluster3. The actuator returned HTTP 202 with an idempotency key; deployment and readiness were recorded separately.

The readiness watch associated 11 deployment target changes with pods. The observed request-to-ready delays ranged from about 175 to 222 seconds in the associations where a complete pod join was possible. These joins use service, cluster, target and timestamp because the experiment did not propagate an action ID into Kubernetes events.

The historical hybrid run recorded 21 changed reactive actions and 36 predictive proposals suppressed by emergency priority across 30 intervals. That is descriptive evidence from the hybrid trace; it is not a paired counterfactual for the disabled run.

Forecast diagnostics point to service-specific model error. For `ts-auth`, 60-second q50 mean error was −0.02 requests/s with 86.8% q90 coverage. For `ts-route`, q50 was about 3.70 requests/s below the future measured rate and q90 coverage was 7.9%. For `ts-travel`, q50 was about 0.37 requests/s above the future rate and q90 coverage was 98.7%. These are overlapping comparisons against future collected 90-second rates from one trace, not independent calibration data. Candidate performance values for unselected placements remain counterfactual estimates without observed outcomes.

The full raw evidence and derived tables are under `results/headlight-v2-live/emergency-disabled-gradual-ramp-c4-seed-101-20261004/` and `results/analysis/emergency-disabled-20261004/`. The timeline is [diagnostic-timeline.png](../../results/analysis/emergency-disabled-20261004/diagnostic-timeline.png). The exact analysis command is:

```bash
.venv/bin/python experiments/scripts/analyze_v2_emergency_disabled.py
```

