#!/usr/bin/env bash
set -euo pipefail

# Static pilots intentionally install no autoscaler. They do, however, need to
# apply the fixed provisioning plan described by the static controller profile
# instead of leaving the experiment runner's 1/1 bootstrap placements in place.
namespace="${HEADLIGHT_TRAINTICKET_NAMESPACE:-trainticket}"
contexts="${HEADLIGHT_STATIC_CONTEXTS:-cluster2 cluster3}"
repo_root="$(cd "$(dirname "$0")/../.." && pwd)"
python_bin="${HEADLIGHT_PYTHON:-$repo_root/.venv/bin/python}"
if [[ ! -x "$python_bin" ]]; then
  python_bin=python3
fi
trainticket_path="${HEADLIGHT_TRAINTICKET_PATH:-advanced-ticket}"
service_profile="${HEADLIGHT_SERVICE_PROFILE_FILE:-$repo_root/ai-module/configs/service_profiles/${trainticket_path}.json}"
static_plan="${HEADLIGHT_STATIC_PLAN_FILE:-$repo_root/results/capacity-qualification/static-plan.json}"
plan_rows=$("$python_bin" - "$repo_root" "$static_plan" "$service_profile" <<'PY'
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import json
sys.path.insert(0, str(Path(sys.argv[1]) / 'ai-module/ai-module'))
from experiments.lib.static_plan import validate_static_plan

if json.loads(Path(sys.argv[2]).read_text()).get('schema_version') == 'headlight.static-plan/matched-v2':
    from experiments.lib.static_plan_matched import validate_matched_static_plan
    plan = validate_matched_static_plan(Path(sys.argv[2]), Path(sys.argv[3]))
else:
    plan = validate_static_plan(Path(sys.argv[2]))
for service, placement in sorted(plan["assignments"].items()):
    print(f"{service}\t{int(placement['cluster2'])}\t{int(placement['cluster3'])}")
PY
)

matched_plan=$("$python_bin" - "$static_plan" <<'PY'
import json, sys
from pathlib import Path
print(int(json.loads(Path(sys.argv[1]).read_text()).get('schema_version') == 'headlight.static-plan/matched-v2'))
PY
)

if [[ "$matched_plan" == "1" ]]; then
  for context in $contexts; do
    competing=$(kubectl --context="$context" -n "$namespace" get deployment \
      ai-module ai-module-v2 lstm-autoscaler lstm-matched-autoscaler threshold-autoscaler \
      --ignore-not-found -o name)
    for deployment in $competing; do
      pods=$(kubectl --context="$context" -n "$namespace" get pods \
        -l "app=${deployment##*/}" -o name)
      kubectl --context="$context" -n "$namespace" scale "$deployment" --replicas=0
      for pod in $pods; do
        kubectl --context="$context" -n "$namespace" wait --for=delete "$pod" --timeout=300s
      done
    done
  done
fi

for context in $contexts; do
  kubectl --context="$context" -n "$namespace" delete hpa --all --ignore-not-found
  if kubectl --context="$context" api-resources --api-group=keda.sh 2>/dev/null | grep -q '^scaledobjects[[:space:]]'; then
    kubectl --context="$context" -n "$namespace" delete scaledobject --all --ignore-not-found
  fi
done


scalable_workloads=$("$python_bin" - "$service_profile" <<'PY'
import json
import sys
from pathlib import Path

profile = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
for node in profile.get("nodes", []):
    if node.get("scalable", True):
        print(node.get("workload") or node["name"])
PY
)

while IFS=$'\t' read -r workload cluster2_replicas cluster3_replicas; do
  if [[ -z "$workload" ]]; then
    continue
  fi
  kubectl --context=karmada-apiserver -n "$namespace" patch \
    controlledreplicapropagation.policy.nephele-project.eu "$workload" \
    --type=merge \
    -p "{\"spec\":{\"placements\":[{\"clusterName\":\"cluster2\",\"replicas\":$cluster2_replicas},{\"clusterName\":\"cluster3\",\"replicas\":$cluster3_replicas}]}}"
done <<< "$plan_rows"

for context in $contexts; do
  for workload in $scalable_workloads; do
    kubectl --context="$context" -n "$namespace" rollout status deployment/"$workload" --timeout="${HEADLIGHT_STATIC_ROLLOUT_TIMEOUT:-900s}"
  done
done

if [[ "$matched_plan" == "1" ]]; then
  # Rollout completion alone can observe the previous CRP placement. Require
  # both desired and Ready counts to match the frozen plan after propagation.
  while IFS=$'\t' read -r workload left right; do
    for context in cluster2 cluster3; do
      expected="$left"
      if [[ "$context" == "cluster3" ]]; then expected="$right"; fi
      deadline=$((SECONDS + ${HEADLIGHT_STATIC_READY_TIMEOUT_SECONDS:-900}))
      while true; do
        counts=$(kubectl --context="$context" -n "$namespace" get deployment "$workload" \
          -o jsonpath='{.spec.replicas}:{.status.readyReplicas}')
        if [[ "$counts" == "$expected:$expected" ]]; then break; fi
        if (( SECONDS >= deadline )); then
          echo "Frozen static readiness failed: $context/$workload expected $expected, got $counts" >&2
          exit 1
        fi
        sleep 5
      done
    done
  done <<< "$plan_rows"
fi

echo "Static baseline active with frozen calibration-derived plan $static_plan for: $scalable_workloads"
