#!/usr/bin/env bash
set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
context=${HEADLIGHT_CONTROLLER_CONTEXT:-cluster3}
namespace=${HEADLIGHT_NAMESPACE:-trainticket}
bundle=${HEADLIGHT_V2_BUNDLE_DIR:-$repo_root/results/headlight-v2-live/bundle-full-seed-601}
policy=${HEADLIGHT_V2_POLICY_CONFIG:-$repo_root/experiments/configs/models/headlight-v2-closed-loop-policy.json}
profile=${HEADLIGHT_SERVICE_PROFILE_FILE:-$repo_root/ai-module/configs/service_profiles/advanced-ticket.json}
lock=${HEADLIGHT_V2_RUNTIME_LOCK:-$repo_root/experiments/configs/live-v2/runtime-lock.json}
image=${HEADLIGHT_V2_IMAGE:-headlight-ai:v2-live}

bundle_id=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["bundle"]["bundle_id"])' "$lock")
policy_sha=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["policy"]["sha256"])' "$lock")
actual_policy_sha=$(sha256sum "$policy" | cut -d' ' -f1)
[[ "$actual_policy_sha" == "$policy_sha" ]] || { echo "policy checksum mismatch" >&2; exit 1; }
actual_bundle_id=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["bundle_id"])' "$bundle/metadata.json")
[[ "$actual_bundle_id" == "$bundle_id" ]] || { echo "bundle ID mismatch" >&2; exit 1; }

kubectl --context="$context" create namespace "$namespace" --dry-run=client -o yaml | kubectl --context="$context" apply -f -
kubectl --context="$context" -n "$namespace" create secret generic headlight-v2-model-bundle \
  --from-file="$bundle" --dry-run=client -o yaml | kubectl --context="$context" apply -f -
kubectl --context="$context" -n "$namespace" create configmap headlight-v2-policy-config \
  --from-file=policy.json="$policy" --dry-run=client -o yaml | kubectl --context="$context" apply -f -
kubectl --context="$context" -n "$namespace" create configmap headlight-service-profile \
  --from-file=profile.json="$profile" --dry-run=client -o yaml | kubectl --context="$context" apply -f -
kubectl --context="$context" -n "$namespace" create configmap headlight-v2-runtime-lock \
  --from-literal=bundle_id="$bundle_id" \
  --from-literal=policy_sha256="$policy_sha" \
  --dry-run=client -o yaml | kubectl --context="$context" apply -f -
kubectl --context="$context" -n "$namespace" apply -f "$repo_root/ai-module/deployments/ai-module-v2-deployment.yaml"
kubectl --context="$context" -n "$namespace" set image deployment/ai-module-v2 ai-module-v2="$image"
if [[ "${HEADLIGHT_V2_ENABLE_ACTUATION:-0}" == "1" ]]; then
  evidence=${HEADLIGHT_V2_SHADOW_EVIDENCE:-$repo_root/results/headlight-v2-live/shadow-smoke/shadow-smoke.ok}
  grep -q "bundle_id=$bundle_id" "$evidence" || {
    echo "refusing actuation: missing matching shadow-smoke evidence at $evidence" >&2
    exit 1
  }
  kubectl --context="$context" -n "$namespace" patch deployment/ai-module-v2 --type=json \
    -p='[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--enable-actuation"}]'
fi
if [[ -n "${HEADLIGHT_PROMETHEUS_URL:-}" ]]; then
  kubectl --context="$context" -n "$namespace" set env deployment/ai-module-v2 \
    HEADLIGHT_PROMETHEUS_URL="$HEADLIGHT_PROMETHEUS_URL"
fi
if [[ -n "${HEADLIGHT_ACTION_HANDLER_URL:-}" ]]; then
  kubectl --context="$context" -n "$namespace" set env deployment/ai-module-v2 \
    HEADLIGHT_ACTION_HANDLER_URL="$HEADLIGHT_ACTION_HANDLER_URL"
fi
kubectl --context="$context" -n "$namespace" rollout status deployment/ai-module-v2 --timeout=600s

echo "HEADLIGHT_V2_DEPLOYED context=$context image=$image bundle_id=$bundle_id actuation=${HEADLIGHT_V2_ENABLE_ACTUATION:-0}"
