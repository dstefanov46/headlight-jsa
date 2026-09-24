# HeadLight-v2 synthetic recovery benchmark

This benchmark is engineering evidence for recovering and testing HeadLight-v2.
It is not research-v3 or research-v4 evaluation evidence, and its outputs must
not be copied into paper result tables.

## Dataset

The generator creates deterministic, run-owned fitting, calibration, and
holdout partitions. The default large dataset contains 192 runs and 62,400
causal windows: 128 fitting runs, 32 calibration runs, and 32 holdout runs.
Each run contains 18 TrainTicket services, a directed call graph, three workload
families, six fault/capacity scenarios, three prediction horizons, and eight
counterfactual replica/placement/readiness candidates per sample.

The paper aggregate is used only to bound broad workload priors. It is never
used as a label. Generated files are hash-addressed, split by run and seed, and
ignored by Git under `results/synthetic-headlight-v2/`.

Generate and validate the default dataset:

```bash
PYTHONPATH=ai-module/ai-module python experiments/generate_headlight_v2_synthetic.py
```

The validated local dataset has hash
`a05f999d8b4a33f957412a7a35157bea90ae7037fcef7c2dbe2767f3c58aaea8`,
548,786 SLA-boundary labels, and 2,888,931 positive SLA labels.

## Training and gates

The trainer uses the production HeadLight-v2 model, normalized multitask loss,
endpoint-specific candidate attention, run-level partitions, early stopping,
and a graph-free ablation. Calibration selects checkpoints; holdout is evaluated
only after selection. The default fitting loop samples two shuffled batches per
fitting run per epoch but always evaluates every calibration and holdout window.

```bash
python experiments/train_headlight_v2_synthetic.py --require-acceptance
```

For a faster deterministic engineering check, use one initialization seed:

```bash
python experiments/train_headlight_v2_synthetic.py \
  --initialization-seeds 601 \
  --output-dir results/synthetic-headlight-v2/training-seed601 \
  --require-acceptance
```

The acceptance gates require bounded demand and latency error, calibrated q90
coverage and SLA probability, accurate near-SLA latency, a measurable graph
gain over the graph-free control, policy safety no worse than the threshold
heuristic, and fewer than 10% whole-system ceiling events.

## Validated result

Initialization seed 601 selected epoch 11 and passed all eight gates on 10,400
holdout windows:

| Metric | HeadLight-v2 | Graph-free |
| --- | ---: | ---: |
| Demand q50 normalized MAE | 0.1205 | 0.1284 |
| Candidate p95 relative MAE | 0.3340 | 0.3618 |
| SLA-boundary p95 MAE | 282.3 ms | 304.7 ms |
| SLA Brier score | 0.0826 | 0.0800 |
| q90 empirical coverage | 0.8380 | 0.8629 |
| Policy-selected SLA rate | 0.8015 | 0.7927 |
| Policy ceiling-run rate | 0.0001 | 0.0000 |

The threshold heuristic's SLA rate was 0.8030 and it used 4.34 replicas per
service on average. HeadLight-v2 used 3.55 while remaining marginally safer.
This is a single-initialization engineering result; run the default seeds
601–603 before making a robustness claim, and do not treat synthetic success as
a substitute for closed-loop Kubernetes or frozen research-v4 evaluation.
