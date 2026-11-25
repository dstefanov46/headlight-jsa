# Evaluation artifacts

The [controller archive](controller-archive/README.md) indexes the exact 60 valid
measured runs. It covers Headlight, HPA, KEDA and Threshold, three workloads and
seeds 101–105.

```bash
python experiments/validate_softwarex_evaluation.py --output results/controller-archive/validation.json
```

Successful validation returns `validation_status=validated` and reproduces the
controller/workload aggregates from the selected summaries.

Frozen HeadLight bundles, calibration inputs, capacity records and source/image
provenance support reproduction. Dry-run outputs describe execution plans and
are separate from measured artifacts. See [evaluation scope](../docs/evaluation.md).

<span style="color: #0000FF">The [VM preflight capture from 24 November 2026](preflight-capture/20261124-host-monitoring-installed-150s/report.md)
records passing normal-operation readiness checks, application probes and
component resource coverage. It establishes the repaired testbed baseline for
subsequent experiments. It is separate from the measured controller comparison.
The [repair handoff](preflight-ai-restoration/README.txt) documents the monitoring
configuration and VM-specific repair patches.</span>

<span style="color: #0000FF">`predictive-readiness/` contains short read-only AI input/dependency inspections from `experiments/scripts/predictive_readiness.py`. Each unique directory contains a compact report and JSON summary, not a measured workload result or interruption qualification.</span>
