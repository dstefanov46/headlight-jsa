# Headlight

Headlight is an experimental orchestration stack for predictive autoscaling and
availability-aware replica placement across Kubernetes clusters managed by
Karmada. It combines a frozen-bundle forecasting runtime with a placement API
and a controller that applies replica distributions while respecting readiness
constraints.

The public architecture and data flow are described in the
[architecture guide](docs/architecture.md). The implementation is divided into
the [Actions Handler](docs/components/actions-handler.md), [Controlled Replica
Propagation](docs/components/controlled-replica-propagation.md), and [AI
Module](docs/components/ai-module.md).

Validation status: configuration validation, unit tests, YAML checks, and the
deterministic reproduction dry run are available. A dry run is a contract check,
not a performance measurement. No comparative performance claim is released;
measured evidence must come from a complete bundle accepted by
`experiments/validate_artifacts.py`.

## Repository layout

- `actions-handler/`: Go REST service that batches placement updates.
- `controlled-replica-propagation/`: Kubernetes controller and CRD for safe
  multi-cluster replica changes.
- `ai-module/`: metric collection, frozen inference, training, and baselines.
- `experiments/`: configs, workloads, runners, validators, and testbed scripts.
- `docs/`: canonical user, architecture, reproduction, experiment, and release
  documentation.
- `results/`: local artifacts and their validation policy; see
  [results/README.md](results/README.md).

## Quick checks

These commands do not start a Kubernetes experiment:

```bash
make validate-config
make python-tests
make yaml-validate
make reproduction-dry-run
make crp-dry-run
make docs-check
```

If Go is installed, run `make go-tests`. The complete dry-run and strong-VM
procedures are in [Reproduction](docs/reproduction.md). Experiment inputs and
artifact rules are in [Experiments](docs/experiments.md), and SoftwareX evidence
boundaries are in [SoftwareX readiness](docs/softwarex.md).

## Citation, license, and release status

Headlight is licensed under Apache-2.0. Cite the repository using
[CITATION.cff](CITATION.cff). The version and Zenodo metadata are explicitly
`unreleased`; no DOI, tag, or publication is claimed by this checkout. See the
[release checklist](docs/release.md) before creating a real release.
