# Experiments and artifacts

Experiment files under `experiments/configs/` are repository-root-relative and
compose one controller profile, topology, workload, and run definition. The
schema and inheritance rules are documented in
[`experiments/configs/schema.md`](../experiments/configs/schema.md).

Baselines include HPA, KEDA, LSTM, static, and threshold controllers. The
workloads are diurnal, flash-crowd, gradual-ramp, and bursty. Run files define
the duration, warmup, SLA thresholds, output directory, and seeds; the current
paper-facing examples use five explicit seeds. The seed list, workload shape,
sampling interval, controller variant, and topology must be preserved in the
resolved `manifest.yaml`.

Every measured run should retain raw metrics, logs, events, CRP transitions,
summaries, figures, `environment.json`, and model/training metadata where
applicable. Validate the bundle before interpreting it:

```bash
python3 experiments/validate_artifacts.py --results-root results/socc26
```

The reproduction `dry-run` validates configuration and output planning only.
It does not validate latency, energy, fairness, availability, or comparative
performance. `results/UNVALIDATED_ARTIFACTS.md` records this evidence boundary.
