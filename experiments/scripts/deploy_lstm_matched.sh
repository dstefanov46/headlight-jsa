#!/usr/bin/env bash
set -euo pipefail
repo_root="$(cd "$(dirname "$0")/../.." && pwd)"
python_bin="${HEADLIGHT_PYTHON:-$repo_root/.venv/bin/python}"
: "${HEADLIGHT_MATCHED_FREEZE_DIR:?Set the qualified preparation or amended LSTM release directory}"
: "${HEADLIGHT_MATCHED_LSTM_IMAGE:?Set the built matched LSTM image}"
: "${HEADLIGHT_CONTROLLER_PROMETHEUS_URL:?Set two controller-reachable URLs}"
: "${HEADLIGHT_MATCHED_RUN_ID:?Set the operational readiness run ID}"
: "${HEADLIGHT_MATCHED_SEED:?Set the readiness or evaluation seed}"
export HEADLIGHT_MATCHED_LSTM_BUNDLE_DIR="$HEADLIGHT_MATCHED_FREEZE_DIR/lstm-bundle"
export HEADLIGHT_MATCHED_SERVICE_PROFILE="${HEADLIGHT_SERVICE_PROFILE_FILE:-$repo_root/ai-module/configs/service_profiles/advanced-ticket.json}"
export HEADLIGHT_MATCHED_LIVE_POLICY="${HEADLIGHT_MATCHED_LIVE_POLICY:-$repo_root/experiments/configs/models/lstm-matched-live-policy.json}"
export HEADLIGHT_MATCHED_SELECTION="$HEADLIGHT_MATCHED_FREEZE_DIR/lstm-selection.json"
export HEADLIGHT_MATCHED_CLUSTERS="${HEADLIGHT_V2_PROMETHEUS_CLUSTERS:-cluster2,cluster3}"
export HEADLIGHT_MATCHED_ACTIONS_URL="${HEADLIGHT_ACTION_HANDLER_URL:-http://actions-handler.actions-handler-system.svc.cluster.local:8080/placements}"
export HEADLIGHT_MATCHED_NAMESPACE="${HEADLIGHT_TRAINTICKET_NAMESPACE:-trainticket}"
context="${HEADLIGHT_CONTROLLER_CONTEXT:-cluster3}"
if [[ "${HEADLIGHT_MATCHED_EVALUATION_MODE:-0}" == "1" ]]; then
  "$python_bin" "$repo_root/experiments/run_matched_baseline_matrix.py" --lstm-amendment-dir "$HEADLIGHT_MATCHED_FREEZE_DIR" --dry-run >/dev/null
  "$python_bin" - "$HEADLIGHT_MATCHED_SEED" <<'PY'
import sys
if int(sys.argv[1]) not in range(101, 106):
    raise SystemExit('Amended LSTM evaluation deployment requires a registered evaluation seed')
PY
  deployment_template="$repo_root/ai-module/deployments/lstm-matched-evaluation-deployment.yaml"
else
  "$python_bin" "$repo_root/experiments/run_matched_baseline_matrix.py" --freeze-dir "$HEADLIGHT_MATCHED_FREEZE_DIR" --dry-run >/dev/null
  "$python_bin" - "$repo_root" "$HEADLIGHT_MATCHED_FREEZE_DIR" "$HEADLIGHT_MATCHED_SERVICE_PROFILE" "$HEADLIGHT_MATCHED_LIVE_POLICY" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from experiments.lib.matched_baselines import read_json, sha256
expected = read_json(Path(sys.argv[2]) / 'input-verification.json')
if sha256(Path(sys.argv[3])) != expected['profile_file_hash'] or sha256(Path(sys.argv[4])) != expected['live_policy_hash']:
    raise SystemExit('Live profile/policy differs from frozen comparison')
PY
  "$python_bin" - "$HEADLIGHT_MATCHED_SEED" <<'PY'
import sys
seed = int(sys.argv[1])
if seed in {*range(101,106), *range(701,706)}:
    raise SystemExit('Readiness deployment cannot use evaluation seeds')
PY
  deployment_template="$repo_root/ai-module/deployments/lstm-matched-deployment.yaml"
fi
# Readiness uses the shadow template; amended evaluation explicitly enables
# actuation. Model files are mounted read-only from explicit host paths.
envsubst < "$deployment_template" | kubectl --context="$context" apply -f -
kubectl --context="$context" -n "$HEADLIGHT_MATCHED_NAMESPACE" rollout status deployment/lstm-matched-autoscaler --timeout=300s
