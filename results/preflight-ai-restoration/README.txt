VM preflight repair and validation — 2026-11-24

Final evidence: ../preflight-capture/20261124-host-monitoring-installed-150s/
Result: passed=true, exit_code=0; 186 checks passed; 22/22 application probes.
All SHA256SUMS entries verified. This is normal-operation readiness evidence,
not a measured experiment campaign or evidence of model forecast quality.

Installed host monitoring:
  proposed-host-monitoring.json (filename retained from reviewed proposal)
  proposed-capture-config.json (explicit existing member and new host Services)

Apply monitoring on the prepared host:
  kubectl --kubeconfig .kube/headlight-testbed.config --context karmada-host apply -f results/preflight-ai-restoration/proposed-host-monitoring.json
  kubectl --kubeconfig .kube/headlight-testbed.config --context karmada-host -n headlight-monitoring rollout status deployment/headlight-host-prometheus --timeout=120s
Then capture to a NEW output directory:
  HEADLIGHT_KUBECONFIG="$PWD/.kube/headlight-testbed.config" bash experiments/scripts/preflight_headlight_v2_vm.sh --capture --config results/preflight-ai-restoration/proposed-capture-config.json --output results/preflight-capture/NEW-UNIQUE-DIRECTORY

The collector requests 100m CPU/256Mi RAM; limits 500m CPU/512Mi RAM and 1Gi
local ephemeral storage. It uses 6h/512MB retention, a ClusterIP Service and
TLS-authenticated node-proxy scraping. RBAC allows GET on the host node proxy.
It collects container CPU counters and memory working-set gauges for the
Actions Handler, CRP and Karmada API server/controller/scheduler.

Live repair patches (VM-SPECIFIC, inspect endpoints before reuse):
  ../preflight-diagnosis/gateway-repair-patch.json updates the gateway ConfigMap
  data to current member IPs and weights=100. Restart gateway after applying.
  deployment-repair-patch.json restores one AI replica and corrects Prometheus
  and Actions Handler endpoints. Existing image, args, policy and actuation
  settings were retained. Bundle and policy bytes matched frozen checkout inputs.
  The deployment kubeconfig Secret was refreshed from the existing internal
  kubeconfig using deploy_headlight_v2_shadow.sh's secret creation procedure.
  Credentials and kubeconfig files are intentionally excluded from this commit.

AI had desired replicas=0, consistent with run_experiment.py stop_controller
campaign cleanup; retained events did not prove the last scaling actor.
Restoration was explicitly authorized. Its original actuation setting remains
enabled, reactive emergency disabled, and the prior run ID/seed remain present.
No campaign was launched during these repairs.

Only portable monitoring manifests/configuration, VM repair patches and final
passing evidence are committed. Earlier failed/partial captures, local backups
and unrelated experiment outputs remain local. No preflight checks were weakened.
