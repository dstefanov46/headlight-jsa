# Reproduction

## Deterministic dry run

Run from the repository root:

```bash
make validate-config
make python-tests
make yaml-validate
make reproduction-dry-run
make go-tests
```

The reproduction command is equivalent to:

```bash
python3 experiments/softwarex_reproduction.py \
  --config experiments/config/softwarex_reproduction.yaml \
  --stage all --dry-run --run-id dry-run
```

Dry-run output is labelled `dry-run-unvalidated`. It checks the reproducibility
contract but is not measured evidence.

## Strong-VM procedure

For measured evidence, use a clean VM with the versions recorded by
`experiments/record_versions.py`. Build or provide the immutable model bundles,
prepare the Karmada/Kind testbed, run the configured workload/controller matrix,
capture raw metrics and CRP traces, and then run:

```bash
python3 experiments/validate_crp_trace.py --results-root <run-directory>
python3 experiments/validate_artifacts.py --results-root results/socc26
```

Only bundles that report `validation_status=validated` may feed tables or plots.
Record the exact config, seed order, commit, images, model bundle hashes, and
environment in the result bundle. Strong-VM execution is intentionally opt-in;
the dry-run commands never provision clusters or claim measurements.
