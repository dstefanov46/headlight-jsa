# Paper results archive

This branch archives the local experiment state captured on 2026-09-23 so the
campaign can be cloned and analyzed on another machine. It includes calibration
data and model bundles, capacity qualification, smoke runs, the earlier matrix,
the current `matrix-v2` campaign, raw telemetry, logs, summaries, and generated
paper-facing CSV files.

Local Kubernetes and Karmada state, credentials, private keys, virtual
environments, and Python caches are excluded.

## Current paper matrix

`results/socc26/matrix-v2` contains 43 registered, technically valid cells from
the planned 45-cell matrix. The remaining cells are:

- Headlight / flash-crowd / seed 105
- LSTM / diurnal / seed 105

The interrupted Headlight / flash-crowd / seed 105 directory is retained for
provenance, but it is not a registered measured result.

`results/socc26/matrix-v2/paper-artifacts-43-of-45` was generated with
`--allow-incomplete-matrix`. Its manifest validates the 43 included rows; it
does not assert that the planned matrix is complete.

## Analysis commands

Run these commands from the repository root after cloning this branch:

```bash
python3 experiments/validate_artifacts.py \
  --results-root results/socc26/matrix-v2 \
  --allow-incomplete-matrix

python3 experiments/generate_paper_artifacts.py \
  --results-root results/socc26/matrix-v2 \
  --output-dir results/socc26/matrix-v2/paper-artifacts-43-of-45 \
  --allow-incomplete-matrix \
  --replace-stale-artifacts
```

After both missing cells have been completed and registered, omit
`--allow-incomplete-matrix` and write the final artifacts to a new directory.

