# Frozen matched-baseline preparation inputs

These files are byte-for-byte copies from the completed portions of
`results/matched-baselines-v2/preparation-001/` on 2026-10-12. Checksums and the
source implementation commit are recorded in `archive-manifest.json`.

- `static-episodes.jsonl`: all 96 original static development episodes,
  including the capacity-readiness stress case retained as secondary by the
  static amendment.
- `holdout-report.json`: the single original LSTM holdout assessment. Its
  latency and boundary gates remain failed; `qualified` remains false.
- `lstm-bundle/`: the selected trained forecaster and calibrated scorer, with
  their original component hashes, metadata, and bundle identity.

The amendment preparation scripts read these versioned inputs by default.
On a new VM, run `experiments/prepare_static_three_case_amendment.py` to
recreate static-14 selection and path bindings. Run
`experiments/prepare_matched_lstm_amendment.py` to search the registered policy
grid on development seeds 711–713 using the preserved bundle. The latter runs
72 offline development episodes and does not retrain or reassess holdout.

Generated amendments and evaluation outputs belong under `results/`. They are
not part of this input archive. Generate amendments on the destination VM so
their absolute provenance paths refer to that checkout. Evaluation uses seeds
101–105 after preparation and testbed readiness; the original protocol is not
retroactively qualified.
