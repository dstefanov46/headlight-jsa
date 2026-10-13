# Controller measurements for seeds 101–105

This archive continues the existing HeadLight v2, HPA, and KEDA measurements for
seeds 101–103, adds HeadLight v2/HPA/KEDA follow-up measurements for seeds 104–105,
includes exploratory Threshold measurements for seeds 101–105, and adds 15
provisional corrected-telemetry LSTM runs for seeds 101–105. All paths are relative
to the repository root. The index covers 75 measured runs across gradual-ramp,
diurnal, and flash-crowd workloads.

| Controller | Seeds | Runs | Cohort |
| --- | --- | ---: | --- |
| HeadLight v2 | 101–103 | 9 | Historical qualification |
| HeadLight v2 | 104–105 | 6 | Follow-up measurements |
| HeadLight v2 | 102 | 1 | Supplemental flash-crowd repeat; separate cohort |
| HPA | 101–103 | 9 | Historical qualification |
| HPA | 104–105 | 6 | Follow-up measurements |
| KEDA | 101–103 | 9 | Historical qualification |
| KEDA | 104–105 | 6 | Follow-up measurements |
| Threshold | 101–105 | 15 | Exploratory measurements |
| LSTM matched | 101–105 | 15 | Provisional corrected-telemetry evaluation |

A supplemental single-cell comparison using the HeadLight v2 seed-102 rerun is available in [the comparison report](../analysis/headlight-v2-seed102-flash-crowd-20261013/report.md), with source metrics and comparability details alongside it.

LSTM matched seeds 101–105 form a separate provisional evaluation cohort. Its amendment
retains failed prediction and boundary holdout gates and sets full matched-comparison
eligibility to false. These runs are technically valid measurements, not model
qualification. Threshold is also exploratory and is not capacity qualified.

HeadLight v2 seeds 104–105 are a separate follow-up cohort. Its archived
provenance records `environment_equivalence_established=false`; do not treat it
as a matched comparison with the historical cohort. The older
HeadLight/LSTM/Threshold paper matrix under `results/socc26/matrix-v2` is a
separate archive.

## Files and provenance

- [run-index.csv](run-index.csv) has one row per available run and paths to its
  summary, raw requests, Prometheus export, action log, measurement window, load
  profile, resource calculation metadata, environment, and resolved manifest.
- [run-index.json](run-index.json) includes the same runs, SHA-256 hashes and sizes
  for every indexed artifact, campaign provenance, cohort notes, and missing cells.
  Optional artifacts include native controller metadata, Kubernetes events,
  action-handler batches, CRP transitions, model-bundle provenance, and controller
  resource samples where they were captured and archived.
- [SHA256SUMS](SHA256SUMS) checks all indexed run inputs, campaign provenance, the
  index files, this documentation, and the metric implementation.

The HPA/KEDA campaign status selects 12 valid outputs. Gradual-ramp HPA seed 104
uses `hpa-attempt-2`. The HeadLight v2 extension selects all six valid outputs;
gradual-ramp seed 104 uses `headlight-v2-attempt-2`. The Threshold campaigns select
nine runs for seeds 101–103 and five for seeds 104–105; diurnal seed 104 uses
`attempt-2`. Threshold gradual-ramp seed 104 comes from the separate completed trial at
`results/threshold-exploratory/gradual-ramp-seed104-20261011T083355Z/cell`.
Use the index to select runs rather than recursively discovering `summary.csv`
files, which can include dry runs and unsuccessful attempts retained locally.

## Verify and recalculate metrics

Run from the repository root. The following commands use Python 3 and its
standard library; a live Kubernetes testbed is unnecessary.

Verify the committed inputs:

```bash
sha256sum --quiet -c results/controller-archive/SHA256SUMS
```

Recalculate all indexed run summaries using the repository's recorded formulas.
This writes JSON lines to `/tmp/controller-archive-metrics.jsonl`:

```bash
python3 - <<'PY' > /tmp/controller-archive-metrics.jsonl
import json
from pathlib import Path
from experiments.lib.metrics import compute_summary_metrics

index = json.loads(Path("results/controller-archive/run-index.json").read_text())
for run in index["runs"]:
    paths = {role: Path(artifact["path"])
             for role, artifact in run["artifacts"].items()}
    window = json.loads(paths["measurement_window"].read_text())
    metrics = compute_summary_metrics(
        paths["requests"], paths["prometheus"], run["sla_latency_ms"],
        paths["controller_actions"],
        started_at=window["started_at_unix"],
        finished_at=window["finished_at_unix"],
    )
    print(json.dumps({
        "controller": run["controller"], "workload": run["workload"],
        "seed": run["seed"], "cohort": run["cohort"], **metrics,
    }, sort_keys=True))
PY
```

The calculation includes request counts, success and failure rates, throughput,
latency percentiles, SLA violation rates, timeout and exception counts, HTTP
status counts, excess response time, CPU-seconds, mean pods, pod-seconds, and
recorded action churn. Request and resource calculations use the recorded
measurement window; requests during warmup are excluded. Latency percentiles
and SLA violations use successful requests with recorded latency. Throughput
uses the full measurement duration. CPU counters handle resets, and pod-seconds
use a stepwise gauge integral. The per-run `resource_calculation.json` records
the resource queries and window.

To evaluate a different latency SLA, replace `run["sla_latency_ms"]` in the
example with the desired threshold in milliseconds. For other percentiles,
use `request_latencies_ms` with the recorded window and `percentile` from
`experiments.lib.metrics`. Keep the controller, workload, seed, and cohort
attached to each calculated result when aggregating.

The saved `action_churn` formula counts successful replica changes in the
archived action log, including any recorded warmup actions. Filter dated action
records explicitly when calculating measurement-only churn. Native HPA/KEDA
action logs can be empty: a recorded zero does not establish that native scaling
was absent. Kubernetes event captures can support further analysis where present,
but they are not a complete continuous history of native scaling or migration.

## Interpretation

All 76 indexed run records are technically `valid` and `measured`; the supplemental repeat is not an additional campaign cell.
These fields describe the captured runs; they do not establish environment
equivalence or a validated matched controller comparison.

The historical seed 101–103 source manifest records older September 27 HPA/KEDA
gradual-ramp measurements and October measurements for the other cells. Seed-101
HeadLight v2 gateway runs are labeled exploratory and carry a direct-comparison
limitation. Preserve these notes from
`results/headlight-v2-live/seed101-103-aggregate-20261005/source-manifest.json`.

For HPA/KEDA seeds 104–105, Docker storage changed from tmpfs to persistent disk.
The campaign records `environment_equivalence_established=false`. Matching load
trace hashes do not establish host or storage equivalence. Report this follow-up
cohort separately when interpreting results across dates; any pooled descriptive
statistics must retain the cohort distinction and its limitation.

The HeadLight v2 seed 104–105 extension uses the emergency-disabled policy and a
frozen model bundle. Its provenance records
`environment_equivalence_established=false`; keep it separate from the historical
HeadLight v2 runs and do not interpret it as a matched controller comparison.

All Threshold runs explicitly record `capacity_qualified=false` and
`matched_comparison_eligible=false`; the historical gateway image was not
verified. Their raw data supports metric calculation and exploratory analysis.
It cannot establish a matched performance advantage against the other cohorts.
Unknown qualification flags in historical summaries remain `null` in the JSON
index and blank in the CSV instead of being inferred.

Captured inputs are preserved as recorded. The archive checksums establish file
integrity, not new experimental qualification. The request, resource, and action
metrics were recalculated for all 60 runs before archiving: 1,260 comparisons
against recorded summary fields matched within floating-point tolerance.
