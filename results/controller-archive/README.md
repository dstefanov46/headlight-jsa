# Validated SoftwareX evaluation

Code version: **2.0.0**.

The evaluation contains 60 valid measured runs: four controllers, three workloads
and five seeds. It is the matrix reported in `Headlight_SoftwareX_v0.23`.

| Controller | Workloads | Seeds | Runs |
| --- | --- | --- | ---: |
| HeadLight v2 | gradual-ramp, flash-crowd, diurnal | 101–105 | 15 |
| HPA | gradual-ramp, flash-crowd, diurnal | 101–105 | 15 |
| KEDA | gradual-ramp, flash-crowd, diurnal | 101–105 | 15 |
| Threshold | gradual-ramp, flash-crowd, diurnal | 101–105 | 15 |

[run-index.csv](run-index.csv) and [run-index.json](run-index.json) identify the
selected runs, raw traces, measurement windows, configuration and provenance.
Use this selection when reproducing the manuscript's tables and figures.

```bash
python experiments/validate_softwarex_evaluation.py --output results/controller-archive/validation.json
```

The validator requires exactly these 60 cells, valid summaries, consistent run
identities and intact artifact checksums. It returns `validation_status=validated`
and the twelve controller/workload aggregates. [validation.json](validation.json)
records the checked artifacts and mean ± sample SD. `sla_violation_rate` is a
fraction; multiply by 100 for the percentage shown in the manuscript.

Raw request latency and resource measurements are preserved. A change to metadata
wording does not change the observations. Original artifact hashes are retained
as `source_sha256` for metadata files whose descriptive labels were normalized.

The manuscript assumes comparability across the five seeds. Results describe one
Train Ticket service slice on a shared-host Kind federation. Its remaining
interpretation limits are documented in [SoftwareX scope](../../docs/softwarex.md).
Dry-run records are separate from these measured runs.
