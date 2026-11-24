# VM preflight capture

Overall readiness: **PASS**

This report checks normal operation. VM readiness is established only by a capture on the intended VM.

## Readiness checks

| Check | Result |
| --- | --- |
| checkout | passed |
| context:karmada-host | passed |
| inventory:karmada-host:pods | passed |
| inventory:karmada-host:deployments | passed |
| inventory:karmada-host:statefulsets | passed |
| inventory:karmada-host:daemonsets | passed |
| inventory:karmada-host:services | passed |
| context:karmada-apiserver | passed |
| inventory:karmada-apiserver:pods | passed |
| inventory:karmada-apiserver:deployments | passed |
| inventory:karmada-apiserver:statefulsets | passed |
| inventory:karmada-apiserver:daemonsets | passed |
| inventory:karmada-apiserver:services | passed |
| context:cluster1 | passed |
| inventory:cluster1:pods | passed |
| inventory:cluster1:deployments | passed |
| inventory:cluster1:statefulsets | passed |
| inventory:cluster1:daemonsets | passed |
| inventory:cluster1:services | passed |
| context:cluster2 | passed |
| inventory:cluster2:pods | passed |
| inventory:cluster2:deployments | passed |
| inventory:cluster2:statefulsets | passed |
| inventory:cluster2:daemonsets | passed |
| inventory:cluster2:services | passed |
| context:cluster3 | passed |
| inventory:cluster3:pods | passed |
| inventory:cluster3:deployments | passed |
| inventory:cluster3:statefulsets | passed |
| inventory:cluster3:daemonsets | passed |
| inventory:cluster3:services | passed |
| federation-membership | passed |
| application-deployments:cluster2 | passed |
| component:trainticket:cluster2:ts-auth | passed |
| deployment:cluster2:ts-auth | passed |
| component:trainticket:cluster2:ts-auth-mongo | passed |
| deployment:cluster2:ts-auth-mongo | passed |
| component:trainticket:cluster2:ts-basic | passed |
| deployment:cluster2:ts-basic | passed |
| component:trainticket:cluster2:ts-price | passed |
| deployment:cluster2:ts-price | passed |
| component:trainticket:cluster2:ts-price-mongo | passed |
| deployment:cluster2:ts-price-mongo | passed |
| component:trainticket:cluster2:ts-route | passed |
| deployment:cluster2:ts-route | passed |
| component:trainticket:cluster2:ts-route-mongo | passed |
| deployment:cluster2:ts-route-mongo | passed |
| component:trainticket:cluster2:ts-route-plan | passed |
| deployment:cluster2:ts-route-plan | passed |
| component:trainticket:cluster2:ts-station | passed |
| deployment:cluster2:ts-station | passed |
| component:trainticket:cluster2:ts-station-mongo | passed |
| deployment:cluster2:ts-station-mongo | passed |
| component:trainticket:cluster2:ts-ticketinfo | passed |
| deployment:cluster2:ts-ticketinfo | passed |
| component:trainticket:cluster2:ts-train | passed |
| deployment:cluster2:ts-train | passed |
| component:trainticket:cluster2:ts-train-mongo | passed |
| deployment:cluster2:ts-train-mongo | passed |
| component:trainticket:cluster2:ts-travel | passed |
| deployment:cluster2:ts-travel | passed |
| component:trainticket:cluster2:ts-travel-mongo | passed |
| deployment:cluster2:ts-travel-mongo | passed |
| component:trainticket:cluster2:ts-travel-plan | passed |
| deployment:cluster2:ts-travel-plan | passed |
| component:trainticket:cluster2:ts-travel2 | passed |
| deployment:cluster2:ts-travel2 | passed |
| component:trainticket:cluster2:ts-travel2-mongo | passed |
| deployment:cluster2:ts-travel2-mongo | passed |
| application-deployments:cluster3 | passed |
| component:trainticket:cluster3:ts-auth | passed |
| deployment:cluster3:ts-auth | passed |
| component:trainticket:cluster3:ts-auth-mongo | passed |
| deployment:cluster3:ts-auth-mongo | passed |
| component:trainticket:cluster3:ts-basic | passed |
| deployment:cluster3:ts-basic | passed |
| component:trainticket:cluster3:ts-price | passed |
| deployment:cluster3:ts-price | passed |
| component:trainticket:cluster3:ts-price-mongo | passed |
| deployment:cluster3:ts-price-mongo | passed |
| component:trainticket:cluster3:ts-route | passed |
| deployment:cluster3:ts-route | passed |
| component:trainticket:cluster3:ts-route-mongo | passed |
| deployment:cluster3:ts-route-mongo | passed |
| component:trainticket:cluster3:ts-route-plan | passed |
| deployment:cluster3:ts-route-plan | passed |
| component:trainticket:cluster3:ts-station | passed |
| deployment:cluster3:ts-station | passed |
| component:trainticket:cluster3:ts-station-mongo | passed |
| deployment:cluster3:ts-station-mongo | passed |
| component:trainticket:cluster3:ts-ticketinfo | passed |
| deployment:cluster3:ts-ticketinfo | passed |
| component:trainticket:cluster3:ts-train | passed |
| deployment:cluster3:ts-train | passed |
| component:trainticket:cluster3:ts-train-mongo | passed |
| deployment:cluster3:ts-train-mongo | passed |
| component:trainticket:cluster3:ts-travel | passed |
| deployment:cluster3:ts-travel | passed |
| component:trainticket:cluster3:ts-travel-mongo | passed |
| deployment:cluster3:ts-travel-mongo | passed |
| component:trainticket:cluster3:ts-travel-plan | passed |
| deployment:cluster3:ts-travel-plan | passed |
| component:trainticket:cluster3:ts-travel2 | passed |
| deployment:cluster3:ts-travel2 | passed |
| component:trainticket:cluster3:ts-travel2-mongo | passed |
| deployment:cluster3:ts-travel2-mongo | passed |
| component:ai-module | passed |
| component:actions-handler | passed |
| component:crp | passed |
| component:karmada-apiserver | passed |
| component:karmada-controller-manager | passed |
| component:karmada-scheduler | passed |
| component:kube-controller-manager:cluster2 | passed |
| component:kube-controller-manager:cluster3 | passed |
| running-identities | passed |
| gateway | passed |
| component:gateway | passed |
| prometheus-discovery | passed |
| prometheus-endpoint:0 | passed |
| prometheus-endpoint:1 | passed |
| prometheus-endpoint:2 | passed |
| final-inventory:karmada-host:pods | passed |
| final-inventory:karmada-host:deployments | passed |
| final-inventory:karmada-host:statefulsets | passed |
| final-inventory:karmada-host:daemonsets | passed |
| final-inventory:cluster1:pods | passed |
| final-inventory:cluster1:deployments | passed |
| final-inventory:cluster1:statefulsets | passed |
| final-inventory:cluster1:daemonsets | passed |
| final-inventory:cluster2:pods | passed |
| final-inventory:cluster2:deployments | passed |
| final-inventory:cluster2:statefulsets | passed |
| final-inventory:cluster2:daemonsets | passed |
| final-inventory:cluster3:pods | passed |
| final-inventory:cluster3:deployments | passed |
| final-inventory:cluster3:statefulsets | passed |
| final-inventory:cluster3:daemonsets | passed |
| workload-continuity | passed |
| metrics:trainticket:cluster2:ts-ticketinfo | passed |
| metrics:trainticket:cluster2:ts-travel-plan | passed |
| metrics:trainticket:cluster3:ts-price-mongo | passed |
| metrics:trainticket:cluster3:ts-station | passed |
| metrics:crp | passed |
| metrics:trainticket:cluster3:ts-auth | passed |
| metrics:trainticket:cluster3:ts-travel2-mongo | passed |
| metrics:trainticket:cluster3:ts-auth-mongo | passed |
| metrics:trainticket:cluster2:ts-basic | passed |
| metrics:trainticket:cluster3:ts-ticketinfo | passed |
| metrics:trainticket:cluster3:ts-travel | passed |
| metrics:trainticket:cluster3:ts-route-plan | passed |
| metrics:trainticket:cluster2:ts-price | passed |
| metrics:karmada-apiserver | passed |
| metrics:trainticket:cluster3:ts-travel-mongo | passed |
| metrics:trainticket:cluster2:ts-train-mongo | passed |
| metrics:trainticket:cluster3:ts-route-mongo | passed |
| metrics:kube-controller-manager:cluster2 | passed |
| metrics:trainticket:cluster2:ts-travel | passed |
| metrics:trainticket:cluster2:ts-station-mongo | passed |
| metrics:trainticket:cluster3:ts-travel-plan | passed |
| metrics:kube-controller-manager:cluster3 | passed |
| metrics:actions-handler | passed |
| metrics:trainticket:cluster3:ts-price | passed |
| metrics:trainticket:cluster2:ts-train | passed |
| metrics:trainticket:cluster2:ts-travel-mongo | passed |
| metrics:trainticket:cluster2:ts-auth | passed |
| metrics:trainticket:cluster2:ts-route-plan | passed |
| metrics:trainticket:cluster2:ts-travel2 | passed |
| metrics:karmada-scheduler | passed |
| metrics:trainticket:cluster2:ts-price-mongo | passed |
| metrics:trainticket:cluster3:ts-station-mongo | passed |
| metrics:trainticket:cluster3:ts-travel2 | passed |
| metrics:ai-module | passed |
| metrics:trainticket:cluster2:ts-travel2-mongo | passed |
| metrics:trainticket:cluster3:ts-train | passed |
| metrics:trainticket:cluster3:ts-basic | passed |
| metrics:karmada-controller-manager | passed |
| metrics:trainticket:cluster3:ts-route | passed |
| metrics:trainticket:cluster2:ts-station | passed |
| metrics:trainticket:cluster2:ts-auth-mongo | passed |
| metrics:trainticket:cluster3:ts-train-mongo | passed |
| metrics:trainticket:cluster2:ts-route-mongo | passed |
| metrics:trainticket:cluster2:ts-route | passed |
| metrics | passed |
| client-probes | passed |
| deployment-observations | passed |
| capture-completed | passed |

## Missing evidence and next actions

All required checks passed for this capture window.

## Missing resource measurements

| Component | Cluster | Pod / container | Signal | Evidence gap |
| --- | --- | --- | --- | --- |

## Evidence and interpretation

See summary.json for each instance and signal, inventory.jsonl for the safe Kubernetes inventory,
deployments.jsonl for member snapshots, requests.jsonl for token-free probes, and prometheus.jsonl
for original labels, monitoring context and raw scrape timestamps. components.jsonl records images and image IDs.

Checkout hashes are separate from exposed runtime declarations. A matching declared identity does not verify mounted bytes.
Unknown and mismatched identities fail readiness. Zero CPU counters are valid. Missing series remain missing.

provenance.json records Git state and checked files. SHA256SUMS covers every captured file except itself.
