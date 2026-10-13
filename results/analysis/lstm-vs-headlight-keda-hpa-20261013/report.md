# LSTM versus Headlight v2, KEDA, HPA, and Threshold

Refreshed 2026-10-13T10:14:24.942097+00:00. Includes all 15 completed LSTM runs and the same five workload/seed cells per workload for each comparator (75 valid measured summaries).

Every workload/seed tuple has matching recorded load-trace hashes, gateway references, base protocols, warm-up and measurement durations, rendered data-plane and Karmada manifest hashes, SLA configuration, and CPU/pod-seconds calculation methods. Matching captured configuration does not establish identical physical environments.

Mean per-run p95 latency ± standard error (ms); these are averages of seed-level percentiles, not pooled request percentiles.

| Workload | Seeds (n) | LSTM | Headlight v2 | KEDA | HPA | Threshold* |
|---|---:|---:|---:|---:|---:|---:|
| gradual-ramp | 5 | 169.49 ± 7.34 | 163.03 ± 4.82 | 168.07 ± 4.14 | 158.81 ± 4.25 | 183.02 ± 3.96 |
| flash-crowd | 5 | 155.96 ± 4.85 | 183.34 ± 4.07 | 175.47 ± 6.63 | 181.81 ± 10.07 | 190.52 ± 4.78 |
| diurnal | 5 | 141.42 ± 0.54 | 149.59 ± 1.99 | 179.56 ± 1.84 | 154.30 ± 4.87 | 178.96 ± 6.93 |

Resource and reliability across 15 trials per controller (24,000 measurement seconds each). CPU is measured consumption, not provisioned capacity. SLA violation rates are weighted by successful requests.

| Controller | Requests | Failed | Ready pod-seconds | CPU-seconds | CPU s / successful request | >1 s SLA (%) |
|---|---:|---:|---:|---:|---:|---:|
| LSTM | 109,851 | 0 | 944,955 | 17,410.1 | 0.1585 | 0.0574 |
| Headlight v2 | 109,243 | 1 | 977,820 | 21,633.9 | 0.1980 | 0.1199 |
| KEDA | 107,578 | 1 | 1,038,510 | 29,255.7 | 0.2720 | 0.3123 |
| HPA | 109,161 | 1 | 996,975 | 21,187.4 | 0.1941 | 0.1530 |
| Threshold* | 107,347 | 0 | 1,178,565 | 30,401.0 | 0.2832 | 0.2543 |

Mean p95 latency by workload, excluding seed 101 (ms):

| Workload | LSTM | Headlight v2 | KEDA | HPA | Threshold* |
|---|---:|---:|---:|---:|---:|
| gradual-ramp | 167.49 | 167.01 | 169.91 | 159.33 | 182.23 |
| flash-crowd | 151.89 | 185.33 | 175.56 | 181.97 | 188.24 |
| diurnal | 141.14 | 148.13 | 179.69 | 153.85 | 176.92 |

*Threshold is exploratory and excluded from qualified matched-comparison evidence: capacity qualification and historical gateway-image equivalence were not established.

LSTM remains provisional; the original candidate prediction and boundary holdout gates failed and were waived for this independent-seed evaluation.

Source summary rows and paths: source-metrics.csv. Mean, sample SD, and standard error: aggregates.csv. Per-cell recorded matching evidence and caveats: comparability.json.
