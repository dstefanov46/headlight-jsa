# Research-v3 Pre-Execution Readiness

Date: 2026-08-15T11:10Z UTC

Final recommendation: **NOT READY**

This audit did not run the 45-cell live campaign, did not push, did not tag, did not publish, and did not create a release.

## 1. Environment

- Repository: `/home/stefanovaleksandar130/headlight-research`
- Applicable agent-instructions file: none inside this checkout. A sibling `../headlight/` instructions file was read but is not applicable to this repository.
- Branch: `main`
- HEAD: `367e833458312fd2021e02ebbc3f70e9fca02ecc`
- Upstream base: `367e833458312fd2021e02ebbc3f70e9fca02ecc`
- Protocol: `research-v3`
- Protocol hash: `833d85432bb646181a173d8991bd9fbfec3558dbb72dda4191891d7e55748545`
- Remotes:
  - `origin`: `git@github.com:stefanovaleksandar130/headlight-research.git`
  - `upstream`: `https://github.com/dstefanov46/headlight.git`
- Remote checks:
  - `upstream/main` is publicly readable and resolves to `367e833458312fd2021e02ebbc3f70e9fca02ecc`.
  - Unauthenticated HTTPS access to `origin` prompts for GitHub credentials; SSH access was denied because this session has no key. This verifies it is not anonymously readable here, but authenticated private-repo access was not available in the session.
- Working tree:
  - Dirty.
  - Non-`results/` changed entries: `90`.
  - `results/` tracked deletion entries: `7374`.
- Disk:
  - `/`: 9.7G total, 7.4G used, 1.8G available, 82% used.
  - `/tmp`: 3.9G available.
- OS: Debian GNU/Linux 13 `trixie`, kernel `6.12.100+deb13-cloud-amd64`.
- CPU: 2 vCPU, Intel Xeon @ 2.20GHz.
- Memory: 7.8Gi total, 7.0Gi available, no swap.
- Python: 3.13.5.
- PyTorch: not installed (`ModuleNotFoundError: No module named 'torch'`).
- Docker: not installed.
- Kubernetes tools:
  - `kubectl`: not installed.
  - `kind`: not installed.
  - `karmadactl`: not installed.
  - `helm`: not installed.
- Go: not installed.

## 2. Commands Executed

Repository and environment:

```bash
find .. -name '*agent-instructions*' -print
sed -n '1,220p' ../headlight/agent-instructions
git remote -v
GIT_TERMINAL_PROMPT=0 git ls-remote --heads upstream main
GIT_TERMINAL_PROMPT=0 git ls-remote --heads https://github.com/stefanovaleksandar130/headlight-research.git main
GIT_TERMINAL_PROMPT=0 git ls-remote --heads origin main
git rev-parse HEAD
git rev-parse --abbrev-ref HEAD
git status --short --branch
df -h . /tmp
df -i . /tmp
uname -a
lsb_release -a
nproc
lscpu
free -h
python3 --version
python3 -c 'import torch'
docker --version
kubectl version --client=true --output=yaml
kind version
karmadactl version
helm version --short
go version
```

Contract and config checks:

```bash
python3 experiments/validate_configs.py
python3 experiments/check_protocol_integrity.py --json
python3 - <<'PY'
from experiments.lib.capacity_contract import validate_capacity_contract
validate_capacity_contract(expected_trainticket_path='advanced-ticket', expected_resource_profile='capacity-vm')
PY
PYTHONPATH=ai-module/ai-module python3 - <<'PY'
from headlight.policy import PolicyConfig
PolicyConfig.load('ai-module/configs/policies/research-v3-forecast-policy.json')
PY
find . -path './.git' -prune -o \( -name bundle.json -o -name metadata.json -o -name '*.pt' -o -name '*.pth' \) -print
```

Lightweight tests:

```bash
python3 -m py_compile experiments/lib/research_v3_matrix.py experiments/orchestrate_research_v3_matrix.py experiments/run_offline_ablations.py experiments/check_protocol_integrity.py experiments/generate_paper_artifacts.py experiments/lib/protocol.py experiments/validate_artifacts.py experiments/run_experiment.py experiments/run_capacity_qualification.py
python3 -m unittest discover -s experiments/tests
python3 -m unittest discover -s ai-module/tests -p 'test_*.py'
python3 -m unittest experiments.tests.test_artifact_validation
python3 - <<'PY'
from pathlib import Path
import yaml
for path in sorted(Path('.').rglob('*.yaml')):
    text = path.read_text(encoding='utf-8')
    if '{{' in text or '{%' in text:
        continue
    list(yaml.safe_load_all(path.open()))
PY
git diff --check -- . ':!results'
```

Non-paper smoke checks:

```bash
smoke=/tmp/headlight-research-v3-preexecution-smoke-20260808222252
mkdir -p "$smoke"
HEADLIGHT_EXPERIMENT_OUTPUT_DIR="$smoke/headlight-smoke" python3 experiments/run_experiment.py --run experiments/configs/runs/headlight-gradual-ramp-multi-cluster-headlight.yaml --seeds 31 --dry-run
HEADLIGHT_EXPERIMENT_OUTPUT_DIR="$smoke/hpa-smoke" python3 experiments/run_experiment.py --run experiments/configs/runs/hpa-flash-crowd-multi-cluster-headlight.yaml --seeds 31 --dry-run
HEADLIGHT_EXPERIMENT_OUTPUT_DIR="$smoke/lstm-smoke" python3 experiments/run_experiment.py --run experiments/configs/runs/lstm-diurnal-multi-cluster-headlight.yaml --seeds 31 --dry-run
HEADLIGHT_EXPERIMENT_OUTPUT_DIR="$smoke/static-smoke" python3 experiments/run_experiment.py --run experiments/configs/runs/static-gradual-ramp-multi-cluster-static.yaml --seeds 31 --dry-run
python3 experiments/run_capacity_qualification.py --output-dir "$smoke/capacity-smoke" --dry-run --smoke --seed 11 --controllers headlight,lstm,threshold
python3 experiments/record_attempt.py --registry "$smoke/attempt-registry.jsonl" append --run experiments/configs/runs/headlight-gradual-ramp-multi-cluster-headlight.yaml --seed 31 --attempt-id nonpaper-headlight-smoke-invalid-1 --seed-dir "$smoke/headlight-smoke/seed-31" --started-at-unix 1 --finished-at-unix 2 --technical-status invalid --failure-category prometheus_empty
python3 experiments/record_attempt.py --registry "$smoke/attempt-registry.jsonl" validate
python3 experiments/generate_paper_artifacts.py --results-root "$smoke" --output-dir "$smoke/artifact-smoke" --allow-incomplete-matrix --replace-stale-artifacts
python3 experiments/orchestrate_research_v3_matrix.py --output-dir /tmp/headlight-research-v3-matrix-preexecution-dry-run --json
```

## 3. Test And Smoke Results

- Config validation: passed.
- Protocol integrity: passed.
  - Primary matrix cells: `45`.
  - Diurnal cycle: `2400s / 1200s = 2` complete measured cycles.
  - Offline ablation cells: `40`.
- Python compile check: passed.
- Experiment unit tests: `85` passed, `3` skipped.
- ai-module tests: `4` skipped because dependencies/runtime are unavailable.
- Artifact tests: `14` passed.
- YAML parse check: `131` non-templated YAML files parsed. `4` Helm/Kustomize-templated YAML files skipped.
- Go tests: not run, `go` is not installed.
- `git diff --check -- . ':!results'`: passed.
- Matrix dry run: passed, `45` cells, expected sequential runtime `96300s` / `26.75h`.
- Offline ablation dry run from prior validation: passed, `40` cells, expected runtime `36000s` / `10.0h`.
- Non-paper controller smoke dry-runs:
  - Headlight: seed `31`, gradual-ramp, dry-run bundle written.
  - HPA: seed `31`, flash-crowd, dry-run bundle written.
  - LSTM-P: seed `31`, diurnal, dry-run bundle written.
  - Static: seed `31`, gradual-ramp, dry-run bundle written.
  - Threshold: shared Actions Handler/CRP runtime registered as the third primary controller.
- Capacity smoke:
  - Dry-run smoke completed with registered capacity seed `11`.
  - Selected capacity in smoke contract: `C=10`.
  - Headroom check: `C=10` is below the 20%-reserved safe limit of `11` for aggregate capacity `14`.
- Attempt registry smoke:
  - Appended `nonpaper-headlight-smoke-invalid-1`.
  - Technical status: `invalid`.
  - Failure category: `prometheus_empty`.
  - Retry decision: `retry_same_cell`.
  - Retry rule: `technical_invalidity_retry`.
- Artifact-generation smoke:
  - Passed after fixing absolute output path printing.
  - Placeholder artifact manifest status: `pending_measurements`.
  - Invalid-attempt accounting retained the smoke registry record.

Smoke output root: `/tmp/headlight-research-v3-preexecution-smoke-20260808222252`

## 4. Protocol Compliance Checklist

- Common data-plane topology: pass by protocol/config dry-run validation.
  - TrainTicket path: `advanced-ticket`.
  - Resource profile: `capacity-vm`.
  - Namespace: `trainticket`.
  - Active clusters: `cluster2`, `cluster3`.
  - Ingress and load generator cluster: `cluster2`.
- Controller placement: pass by protocol inspection.
  - Headlight: `cluster3`.
  - LSTM-P: `cluster3`.
  - HPA: native member control planes.
  - Static: no controller pod.
- HPA native actuation documented: pass.
- Identical workload manifests/resources: pass in matrix validation.
  - Data-plane hash: `0c752bcc700389e1f84b80795a7f2a3e8323a147f6dda0a037938ee09fbc6899`.
  - Karmada-with-policies hash: `134a0ae9078b6833961ef9cd6d83ca0659789ccc2e66b7348c2e8eb2fbe27985`.
- Capacity contract consumed: not ready.
  - Default contract path is absent: `results/capacity-qualification/capacity-contract.json`.
  - Smoke contract was generated under `/tmp`, not accepted as the frozen evaluation contract.
- Replica ceilings equivalent: pass by protocol/config validation.
  - `cluster2=6`, `cluster3=8`, aggregate `14`; evaluation C must retain 20% peak headroom.
- Warm-up excluded from measurement: pass by unit tests and dry-run phase metadata.
  - Warm-up: `480s`.
  - Gradual/flash measurement: `1200s`.
  - Diurnal measurement: `2400s`.
- Success rate and throughput recorded: pass by smoke summary schema.
- Failed requests excluded from latency calculations: pass by unit tests.
- CPU core-seconds corrected method: pass by tests and smoke metadata.
  - Method: `counter_delta_with_reset_handling`.
- Pod-seconds exact-window method: pass by tests and smoke metadata.
  - Method: `stepwise_gauge_integral_exact_window`.
- Poor performance remains technically valid: pass by unit tests.
- Technical failures enter attempt registry: pass by smoke registry.
- Frozen bundles and policy hashes recorded: partial.
  - Policy config validates and hash is `897483a50cb10b73be0d64a0106cc7328cf44f1add9f86147c0b895c24fe0b3f`.
  - No frozen Headlight/LSTM model bundles were found in the checkout.
  - Dry-run smoke bundle provenance has empty model bundle hashes.
  - Tracked freeze manifest is pending; live execution refuses to start until the external release bundle is restored and hashed.
- No evaluation result already exists in working tree: pass.
  - `find results/socc26 -path '*seed-10[1-5]*' -type f` returned `0`.
  - Note: Git records many deleted historical `results/` files; those files are absent in the working tree.
- Matrix dry run exactly 45 cells: pass.
- Diurnal measurement complete cycles: pass, `2` cycles.

## 5. Remaining Blockers

1. Default immutable capacity contract is absent at `results/capacity-qualification/capacity-contract.json`.
2. No frozen Headlight/LSTM-P model bundles were found.
3. PyTorch is not installed, so offline model training and bundle validation cannot run on this VM.
4. Docker is not installed, so image digest capture and image-dependent live preparation cannot run.
5. `kubectl`, Kind, Karmada CLI, and Helm are not installed, so live Kubernetes smoke cannot run.
6. Go is not installed, so Go unit tests cannot run.
7. Working tree is dirty. Live matrix execution correctly refuses a dirty tree unless an override reason is recorded.
8. Only 1.8G is free on `/`; this is below the recommended raw-artifact capacity.
9. Capacity smoke selected `C=10`; the registered 20%-headroom rule permits up to `C=11` with aggregate capacity `14`.
10. Origin SSH authentication was unavailable in this session, so private remote write access could not be verified.

## 6. Estimated Campaign Runtime

- Primary registered live matrix: `96300s` / `26.75h`, sequential only.
- Offline ablations: `36000s` / `10.0h` at the default dry-run estimate of `900s` per training job.
- Capacity qualification runtime depends on selected live durations and cluster state.

## 7. Required Disk Capacity For Raw Artifacts

Historical tracked `results/socc26` seed-101 artifacts in `HEAD` total about `374.6 MiB`. Scaling that to five evaluation seeds gives about `1.83 GiB` before accounting for retry attempts, Prometheus/log variability, capacity qualification, artifacts, and offline training outputs.

Required pre-freeze minimum: **20 GiB free** on the result filesystem.

Current `/` free space: **1.8 GiB**, which is not sufficient.

## 8. Exact Full-Campaign Command

Do not run until the blockers above are resolved and the protocol is frozen.

```bash
python3 experiments/run_capacity_qualification.py \
  --output-dir results/capacity-qualification \
  --seed 11 \
  --controllers headlight,lstm,threshold

python3 experiments/scripts/build_static_baseline_plan.py \
  --capacity-contract results/capacity-qualification/capacity-contract.json \
  --output results/capacity-qualification/static-plan.json

python3 experiments/freeze_research_v3.py

python3 experiments/orchestrate_research_v3_matrix.py \
  --output-dir results/socc26 \
  --execute

python3 experiments/run_offline_ablations.py \
  --output-dir results/offline-ablations/research-v3 \
  --execute
```

If the worktree is deliberately dirty at live execution time, the matrix command must include a recorded reason:

```bash
python3 experiments/orchestrate_research_v3_matrix.py \
  --output-dir results/socc26 \
  --execute \
  --allow-dirty-with-reason "approved protocol-freeze working tree"
```

## 9. Exact Verification And Artifact-Generation Commands

```bash
python3 experiments/validate_configs.py
python3 experiments/check_protocol_integrity.py --json
python3 -m unittest discover -s experiments/tests
python3 -m unittest discover -s ai-module/tests -p 'test_*.py'
git diff --check -- . ':!results'

python3 experiments/orchestrate_research_v3_matrix.py \
  --output-dir /tmp/headlight-research-v3-matrix-preexecution-dry-run \
  --json

python3 experiments/validate_artifacts.py \
  --results-root results/socc26

python3 experiments/generate_paper_artifacts.py \
  --results-root results/socc26 \
  --output-dir results/socc26/artifacts \
  --replace-stale-artifacts
```

## 10. Final Recommendation

**NOT READY**

Do not freeze or start the live campaign yet. Resolve the missing toolchain, disk-capacity, frozen capacity-contract, and frozen model-bundle blockers first. Because the repository is not ready, no commit or annotated protocol-freeze tag commands are recommended in this report.
