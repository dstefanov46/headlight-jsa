# Commit the current source changes in logical groups

These commands cover all pending source, tests, and research documentation in this checkout as inspected on 2026-10-10, including changes that predate the HPA/KEDA extension. Generated experiment outputs, logs, model artifacts, and local credentials remain outside these code commits. Historical reports link to local result artifacts; publishing those artifacts is a separate archive operation.

No commit or push has been executed by the assistant. Run these commands from the repository root. The groups are ordered so dependent source files are introduced together. Some existing edits share `run_experiment.py`, `runtime.py`, and their test files, so they are grouped with their related runner/runtime changes rather than split into fragile partial-file commits.

```bash
cd /home/stefanovaleksandar130/headlight-jsa
git status --short -uno
git diff --cached --stat

git add -- \
  ai-module/ai-module/headlight/features.py \
  ai-module/ai-module/headlight/runtime.py \
  ai-module/ai-module/headlight/diagnostics_v1.py \
  ai-module/ai_module_setup.sh \
  ai-module/tests/test_controller.py \
  ai-module/tests/test_v1_diagnostics.py
git diff --cached --check
git commit -m "feat(headlight): record v1 diagnostics and preserve actuation evidence"

git add -- \
  experiments/deploy_minimal_trainticket.sh \
  experiments/lib/run_evidence.py \
  experiments/lib/workloads.py \
  experiments/run_experiment.py \
  experiments/scripts/render_minimal_trainticket.py \
  experiments/scripts/analyze_v1_diagnostics.py \
  experiments/scripts/benchmark_v1_recording.py \
  experiments/scripts/qualification_memory_guard.py \
  experiments/tests/test_experiments.py \
  experiments/tests/test_mongo_storage.py \
  experiments/tests/test_run_evidence.py \
  experiments/tests/test_v1_diagnostics_analysis.py \
  experiments/tests/test_workload_observation_tail.py
git diff --cached --check
git commit -m "feat(experiments): retain failure evidence and support diagnostic qualification"

git add -- \
  .gitignore \
  experiments/lib/baseline_extension.py \
  experiments/scripts/run_seed102_103_campaign.py \
  experiments/scripts/prepare_hpa_keda_campaign.py \
  experiments/scripts/run_hpa_keda_seed104_105.sh \
  experiments/tests/test_baseline_extension.py \
  docs/research-v4/hpa-keda-seed104-105-extension.md
git diff --cached --check
git commit -m "feat(experiments): add HPA and KEDA seed 104-105 extension"

git add -- docs/research-v4
git diff --cached --check
git commit -m "docs(research): record v1 investigations, recovery and revised evaluation"

git status --short -uno
git ls-files --others --exclude-standard -- ai-module experiments docs
git push -u origin "$(git branch --show-current)"
```

The initial staged diff is empty in the inspected checkout. If you have staged additional work since this guide was written, review it before the first commit. The final tracked status and untracked-source listing should be empty. Results and log directories may still appear in a full `git status`; they are intentionally outside these code commits. The inspected branch is `codex/gnn-synthetic-training` and the remote is `origin`.

Source validation and dry-run checks do not establish measured experiment outcomes. For checks before committing:

```bash
make python-tests PYTHON=.venv/bin/python
.venv/bin/python experiments/validate_configs.py
git diff --check
bash -n experiments/scripts/run_hpa_keda_seed104_105.sh
```

Use the [extension run guide](hpa-keda-seed104-105-extension.md) after committing and pushing. Git operations do not launch any experiments.

The repository-wide `make docs-check` currently fails on earlier pending research reports and generated local result Markdown. Its findings include artifact links with editor line suffixes and missing dry-run/measured distinctions. The two new guides pass the applicable checks. These commit commands include the existing reports, so they do not imply that the documentation CI job is clean; generated local evidence remains outside the source commits.
