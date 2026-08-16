# Remaining Repository Bugs and Experiment Blockers

Audit date: 2026-08-16  
Audited commit: `a42c95e` (`restore experiment source and configurations`)

This document records defects still present after restoring the Python source
tree. A **repository bug** is a broken, inconsistent, or missing tracked input.
An **execution blocker** is an expected artifact or machine dependency that must
be supplied before a measured campaign, but is not itself a source-code defect.

## Summary

| ID | Severity | Type | Status | Finding |
|---|---|---|---|---|
| BUG-001 | Critical | Repository | Fixed | Required Actions Handler, CRP, documentation, CI, and root build files were absent |
| BUG-002 | High | Repository | Fixed | All 18 checked-in resolved experiment YAML files were invalid |
| BUG-003 | High | Repository | Fixed | The tracked matrix plan had a stale protocol hash |
| BUG-004 | Medium | Repository | Fixed | The normal config validator did not detect invalid checked-in resolved YAML |
| BLOCK-001 | Critical | Pre-execution | Open | Research-v3 freeze manifest is pending external artifacts |
| BLOCK-002 | Critical | Pre-execution | Open | Capacity contract and static baseline plan are absent |
| BLOCK-003 | Critical | Pre-execution | Open | Frozen Headlight and LSTM-P model bundles are absent |
| BLOCK-004 | High | Machine | Open | Live-test and model dependencies are unavailable on this machine |
| BLOCK-005 | High | Machine | Open | Available disk space is below the campaign requirement |

## Confirmed repository bugs

### BUG-001: required repository components were absent — fixed

The pre-fix commit was missing 110 non-result files that were present in the last
complete source commit (`33152c5`). The missing files included:

- `actions-handler/`, including Go source and the host/Karmada installation
  manifests;
- `controlled-replica-propagation/`, including the CRD, controller source, and
  installation manifests;
- `docs/`, although the restored READMEs link into it;
- `.github/workflows/ci.yml`, the root `Makefile`, root `README.md`,
  `requirements-dev.txt`, and `scripts/check_docs.py`.

This was a live-experiment blocker, not merely missing documentation.
`experiments/rebuild_local_testbed.sh` directly applies manifests from the two
missing controller directories, and Headlight, LSTM-P, and Threshold all depend
on the Actions Handler/CRP actuation path.

Resolution: restored and reconciled the missing non-result tree, including both
controller directories, their `dist/` manifests, the root build files, CI, and
documentation. Go and deployment-manifest tests remain pending because Go is not
installed on this machine.

Verification:

```bash
test -f actions-handler/dist/karmada-install.yaml
test -f controlled-replica-propagation/dist/karmada-install.yaml
test -f Makefile
test -f .github/workflows/ci.yml
```

### BUG-002: all checked-in resolved YAML manifests were invalid — fixed

`python3 experiments/validate_yaml_files.py` fails on all 18 files under
`experiments/resolved/`. In every file, `spec.run.protocol.hash` is indented at
the wrong level:

```yaml
protocol:
  version: research-v3
hash: 833d85432bb646181a173d8991bd9fbfec3558dbb72dda4191891d7e55748545
  path: experiments/configs/protocols/research-v3.yaml
```

The intended structure is:

```yaml
protocol:
  version: research-v3
  hash: 833d85432bb646181a173d8991bd9fbfec3558dbb72dda4191891d7e55748545
  path: experiments/configs/protocols/research-v3.yaml
```

Impact before the fix: any workflow that read a checked-in resolved manifest failed during YAML
parsing. These files also cannot serve as trustworthy frozen records of the
experiment configuration.

Resolution: regenerated all 18 resolved files from the canonical run configs.
The YAML validator now passes across the repository.

Verification:

```bash
python3 experiments/validate_yaml_files.py
```

### BUG-003: tracked matrix plan was stale — fixed

`results/socc26/matrix-plan.json` records protocol hash:

```text
d3fcaf453caabc33ac69e005c0e3d6b3c208b272b686303f652a80c2aa277f43
```

The restored protocol and a fresh matrix dry-run use:

```text
833d85432bb646181a173d8991bd9fbfec3558dbb72dda4191891d7e55748545
```

The cell order and count were still correct (45 cells), but the tracked plan did
not describe the current protocol and could not be used as the execution record.

Resolution: regenerated the matrix plan. It now contains the current protocol
hash and reports zero validation issues. Its environment snapshot will be
updated again at the final commit so its recorded commit matches the committed
source tree.

Verification:

```bash
python3 experiments/check_protocol_integrity.py --json
python3 experiments/orchestrate_research_v3_matrix.py \
  --output-dir /tmp/headlight-matrix-audit --json
```

### BUG-004: validation coverage missed invalid resolved artifacts — fixed

`python3 experiments/validate_configs.py` passes even while
`experiments/validate_yaml_files.py` reports 18 syntax errors. The config
validator checks canonical profiles and run files, but not the checked-in
resolved manifests. In addition, the CI workflow that would normally compose
these checks is absent under BUG-001.

Impact before the fix: a developer could receive a successful
configuration-validation result
from a repository containing unusable resolved artifacts.

Resolution: `validate_configs.py` now validates every checked-in resolved
manifest semantically against the canonical run configuration. A regression test
was added, and the restored CI workflow runs both configuration and YAML
validation.

## Pre-execution blockers that are not source-code bugs

### BLOCK-001: protocol freeze is intentionally pending

`experiments/configs/protocols/research-v3-freeze.json` has status
`pending-external-artifacts`. Live evaluation is designed to refuse this state.
Run `experiments/freeze_research_v3.py` only after capacity qualification,
calibration, bundle validation, and image selection are complete.

### BLOCK-002: capacity and static-plan artifacts are absent

The required files do not exist:

- `results/capacity-qualification/capacity-contract.json`
- `results/capacity-qualification/static-plan.json`

The capacity contract must be generated with capacity seed 11 and frozen before
evaluation. It must not be recalculated after seeing evaluation results.

### BLOCK-003: predictive-controller bundles are absent

No frozen Headlight or LSTM-P bundle is available at the expected calibration
locations. Live predictive-controller runs require validated immutable bundles
whose hashes are recorded in the freeze manifest.

### BLOCK-004: this machine lacks live-test dependencies

At audit time the machine did not have Docker, `kubectl`, Kind, `karmadactl`,
Helm, Go, or PyTorch. Consequently:

- local Kubernetes/Karmada smoke tests cannot run;
- Go controller tests cannot run;
- model training and bundle validation cannot run;
- AI-module tests are discovered but all four are skipped.

These are machine limitations. They should be resolved on the experiment server
or on a prepared smoke-test VM, not by weakening preflight checks.

### BLOCK-005: insufficient local artifact storage

Approximately 1.7 GiB was free on the root filesystem at audit time. The prior
campaign estimate requires at least 20 GiB free for raw metrics, logs, retries,
capacity qualification, and generated paper artifacts.

## Audit results

The following checks passed:

- Python source compilation;
- canonical experiment configuration validation;
- checked-in resolved-manifest validation: 18 manifests;
- YAML validation: 131 files;
- public documentation validation;
- protocol integrity: 45 primary cells and 40 offline-ablation cells;
- one Headlight gradual-ramp dry-run;
- complete 45-cell matrix planning dry-run, with expected sequential runtime of
  26.75 hours;
- artifact tests: 14 passed;
- CRP trace tests: 2 passed;
- main experiment tests: 41 passed, 3 skipped;
- SoftwareX reproduction tests: 2 passed.

The following checks did not fully pass:

- AI-module tests: 4 skipped because optional runtime/model dependencies are
  unavailable (BLOCK-004);
- full experiment-test discovery: exceeded a 90-second audit timeout, so this test
  group remains inconclusive rather than failed.

## Recommended resolution order

1. Restore the missing Actions Handler, CRP, root build, documentation, and CI
   files (BUG-001).
2. Regenerate and validate the resolved YAML manifests (BUG-002), then enforce
   complete validation in CI (BUG-004).
3. Run capacity qualification and create the static baseline plan (BLOCK-002).
4. Train or import, validate, and hash the Headlight and LSTM-P bundles
   (BLOCK-003).
5. Freeze the protocol and external artifacts (BLOCK-001).
6. Regenerate the matrix plan and confirm one protocol hash throughout
   (BUG-003).
7. Run a short live smoke test on a properly provisioned machine before starting
   the sequential paper campaign.
