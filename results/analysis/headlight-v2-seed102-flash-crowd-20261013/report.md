# HeadLight v2 rerun versus controllers: flash-crowd seed 102

This snapshot compares the valid Headlight v2 rerun from 2026-10-13 with the latest valid measured run available for each other controller on the same workload and seed. It is a single-cell descriptive comparison, not a multi-seed result or a controlled significance test.

| Controller | Result date | Requests | p50 (ms) | p95 (ms) | p99 (ms) | SLA violations | CPU seconds | Mean ready pods |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| LSTM | Oct 12 | 4,273 | 90.51 | 155.61 | 244.69 | 0.094% | 841.0 | 38.58 |
| Headlight v2 (rerun) | Oct 13 | 4,153 | 94.93 | 176.79 | 278.34 | 0.217% | 1,196.9 | 40.20 |
| KEDA | Oct 4 | 4,126 | 108.01 | 192.33 | 369.34 | 0.606% | 1,903.0 | 42.31 |
| Threshold | Oct 11 | 4,111 | 107.66 | 203.50 | 308.42 | 0.341% | 1,625.2 | 47.23 |
| HPA | Oct 4 | 3,994 | 108.00 | 213.22 | 343.92 | 0.325% | 1,496.2 | 43.89 |

The rerun’s p95 is 176.79 ms, compared with 155.61 ms for LSTM. Those are individual run results; the earlier Headlight v2 seed-102 result remains separately archived and is not substituted here. The rerun uses the same recorded flash-crowd profile and gateway protocol, but it was conducted at a different time. Physical-environment equivalence is not established.

LSTM remains provisional: its evaluation record states that original prediction and boundary holdout gates were waived. Threshold remains exploratory and is not capacity qualified. Do not read this table as qualification evidence or a causal ranking.

Sources and exact paths are recorded in `source-metrics.csv` and `comparability.json`. The controller archive index includes the run inputs and checksums.
