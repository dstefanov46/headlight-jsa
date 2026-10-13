# TrainTicket shared-gateway experiment path
Evidence note: Dry-run validation is not measured evidence; any measured results here apply only to the run and scope explicitly described.

This is an opt-in, exploratory topology (`research-v4-gateway-v1`), not a continuation of the frozen research-v3 paper matrix. The old cells entered cluster2 directly; results from those cells are not directly comparable to this topology.

## Request path

Locust runs in cluster1 and sends the unchanged advanced-ticket transaction mix to `http://trainticket-gateway.trainticket.svc.cluster.local:8080`. The cluster1 HAProxy gateway maps each entry path (`auth`, `route`, `travel`) to the corresponding local Istio ingress in cluster2 or cluster3. Each workload cluster's Istio Gateway and VirtualService route that request to its local TrainTicket Service. `X-Headlight-Cluster` and HAProxy logs record the chosen cluster.

The VM-side updater counts distinct ready Pod addresses in each entry Service's EndpointSlices every 10 seconds and sets that cluster's HAProxy backend weight to the count. A zero-ready cluster gets weight zero. The gateway's health checks independently require a ready Istio ingress. All controller comparisons in this topology must use the same gateway, updater, Locust placement, workload, and rule.

This distributes **entry requests**, not every downstream TrainTicket service-to-service request. Downstream calls continue through the local cluster's Services. A controller that adds replicas of an internal-only service in the other cluster does not automatically move existing workflows there. We must inspect service-level traffic/placement before claiming that every scale-out is useful.

## Reproduce the gateway validation

Set `HEADLIGHT_KUBECONFIG` to the current testbed kubeconfig, then run:

```bash
experiments/scripts/deploy_trainticket_gateway.sh
experiments/scripts/smoke_trainticket_gateway.sh
```

The deploy script discovers the workload-cluster ingress Node IPs and ports, validates the HAProxy config, deploys the cluster1 gateway, and initializes weights. The smoke script runs an advanced-ticket Locust Job in cluster1, keeps the updater alive, and requires successful auth, route, and travel requests through both clusters. It saves request events, gateway logs, and weight updates under `results/headlight-v2-live/gateway-smoke-*`.

On this VM, the 45-second post-redeploy smoke in `gateway-smoke-20260926T095613Z` recorded auth 45/44, route 24/23, and travel 21/21 successful requests in cluster2/cluster3. A separate 60-second unequal-capacity check added two temporary ready route replicas in cluster3 (route weights 1:3) and recorded 14/44 successful route requests in `gateway-smoke-20260926T095910Z`. The temporary deployment was deleted and the original 1:1 weights restored afterward.

To generate a dry-run experiment bundle using the overlay without touching Kubernetes:

```bash
HEADLIGHT_GATEWAY_PROTOCOL_PATH=experiments/configs/gateway-protocols/research-v4-gateway.yaml \
  HEADLIGHT_EXPERIMENT_OUTPUT_DIR=/tmp/headlight-gateway-dry-run \
  python3 experiments/run_experiment.py \
  --run experiments/configs/runs/headlight-diurnal-multi-cluster-headlight.yaml \
  --seeds 11 --dry-run
```

The normal research-v3 runner remains unchanged unless the overlay is explicitly enabled. The overlay writes its hash and resolved topology into each bundle. Evaluation seeds are intentionally rejected for this exploratory protocol: its changed ingress requires a newly qualified capacity contract and a separate freeze manifest before a fair, preregistered multi-controller matrix can run. Do not reuse the research-v3 C=4 capacity result or frozen cell metrics as if they had this ingress topology.

The HeadLight-v2 seed-101 live wrapper can use the overlay only with an explicit output directory different from the frozen v2 result path. It labels the run `headlight-v2-gateway-exploratory` and records that the old comparator traces are not directly comparable. This makes an exploratory v2 run possible after the gateway is qualified without replacing the earlier validation artifacts or treating them as a matched comparator.

Gateway capacity qualification must set `HEADLIGHT_CAPACITY_CONTRACT` to a separate path, for example `results/capacity-qualification-gateway/capacity-contract.json`; the campaign refuses to overwrite the frozen research-v3 contract. The gateway reference and effective ingress/load-generator topology are recorded in that contract, and the runner rejects a contract from the other topology. The gateway campaign also checks for prior gateway evaluation outputs separately from research-v3 outputs.

A dry-run contract check (no Kubernetes changes) is:

```bash
HEADLIGHT_GATEWAY_PROTOCOL_PATH=experiments/configs/gateway-protocols/research-v4-gateway.yaml \
HEADLIGHT_CAPACITY_CONTRACT=/tmp/headlight-gateway-capacity-dry-run-contract.json \
python3 experiments/run_capacity_qualification.py --dry-run --skip-pilots \
  --selected-capacity 4 --controllers threshold \
  --output-dir /tmp/headlight-gateway-capacity-dry-run
```

This dry-run contract is not a qualified capacity result. Live qualification must rerun the pilot ladder on the gateway topology using capacity seed 11 and write its contract outside the frozen research-v3 path. Only then should a separate gateway freeze manifest and comparator campaign be prepared.
