# Results Directory Classification

Selected experiment outputs are committed on this branch so measurements can be
cloned and analyzed elsewhere. The [controller archive](controller-archive/README.md)
indexes the HeadLight v2/HPA/KEDA seed 101–103 measurements, HeadLight v2/HPA/KEDA
seed 104–105 follow-up measurements, exploratory Threshold seed 101–105 measurements, and the provisional corrected-
telemetry LSTM seed 101–105 evaluation. The LSTM cohort retains its failed holdout
gates and is not model qualification. It includes checksums, analysis instructions, cohort distinctions,
and comparison limitations. The older paper matrix is described in
[ARCHIVE_MANIFEST.md](ARCHIVE_MANIFEST.md).

Retained local result files in this checkout are not automatically validated by
Git. For the paper comparison bundles, use `experiments/validate_artifacts.py`
against a complete measured matrix. For the controller archive, preserve each
cohort's recorded qualification and comparison limits. Treat other local outputs
as follows:

- `results/calibration/`: measured or partially measured calibration/debug
  material, depending on the subdirectory. Use the bundle metadata and raw logs
  to determine provenance before citing it.
- `results/calibration/headlight-bundle/` and `results/calibration/lstm-bundle/`:
  frozen model bundles if their `metadata.json` hash validation passes.
- `results/socc26/`: expected location for validated SoftwareX/paper
  comparison bundles. Generated CSVs are valid only when accompanied by
  `artifact_validation_manifest.json`.
- Dry-run outputs under `results/softwarex-reproduction/dry-run/` are
  illustrative contract checks, not measurements.

Large artifacts that should be deposited in Zenodo for release validation:

- raw request traces;
- Prometheus range exports;
- Kubernetes event and CRP transition snapshots;
- model bundles and training metrics;
- generated paper/SoftwareX artifact CSVs and plots;
- version-capture JSON files.
