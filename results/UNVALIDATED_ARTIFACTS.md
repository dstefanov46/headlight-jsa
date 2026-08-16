# Unvalidated Local Artifacts

The repository snapshot contains ignored local files under `results/`. They are
retained for provenance and debugging, but they are not release evidence until
the artifact validator reports `validation_status=validated`.

Do not infer missing measurements from these files. Do not manually complete or
estimate result tables. Regenerate paper-facing artifacts only from measured
bundles that pass. A dry-run is never measured evidence:

```bash
python3 experiments/validate_artifacts.py --results-root results/socc26
python3 experiments/generate_paper_artifacts.py --replace-stale-artifacts
```
