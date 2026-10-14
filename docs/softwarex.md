# SoftwareX scope and validation

Code version 2.0.0 accompanies `Headlight_SoftwareX_v0.23`: HeadLight v2, HPA,
KEDA and Threshold across three workloads and seeds 101–105. All selected
summaries are valid. The evaluation validator
checks matrix completeness, artifact hashes, summary identity and status, and
finite metric values before returning `validation_status=validated`.

```bash
python experiments/validate_softwarex_evaluation.py
```

The manuscript's Table 1 reports mean ± sample SD across five seed-level runs.
The comparison assumes those seeds are comparable. The shared-host Kind testbed
evaluates one Train Ticket service slice and supports descriptive comparisons.
It does not establish geographic edge–cloud performance, causal controller
effects, production scalability or an availability guarantee.

The retained seed-101 HeadLight gradual-ramp diagnostics describe one measured
run. Independent live forecast calibration, matched controller overhead and
action churn, complete retry accounting and controlled CRP failures remain
outside the reported evaluation, as stated in the manuscript.

Source, deployment configuration, raw measurements, frozen model files and
provenance are supplied with the repository. Dry-run output exercises contracts
and planning. It is distinct from the measured evaluation.
