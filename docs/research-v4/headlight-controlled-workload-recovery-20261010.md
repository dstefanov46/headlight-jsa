# Controlled workload recovery attempt — 2026-10-10
Evidence note: Dry-run validation is not measured evidence; any measured results here apply only to the run and scope explicitly described.

## Outcome

The controlled recovery did **not** reach TrainTicket deployment, Mongo startup, seeding, or Headlight qualification. `experiments/start_paper_testbed.sh` exited 1 during Karmada endpoint repair, before its workload stages. No experiment data was collected.

All four Kind control-plane containers and `headlight-karmada-api-proxy` are stopped. Their `docker inspect` state was `exited`, exit code 137, `OOMKilled=false`; exit 137 followed the operator's bounded stop and is not evidence of a kernel OOM kill. The qualification memory guard stopped cleanly and did not issue an abort.

## Failure evidence

1. The first Karmada API-server incarnation started at 08:08:22 UTC and fatally exited at 08:08:43 with `Error creating leases ... context deadline exceeded`. Before exiting it logged DNS lookup failures for `etcd-0.etcd.karmada-system.svc.cluster.local` against `10.96.0.10:53`, including connection refused. A subsequent API-server incarnation started at 08:08:57.
2. During the same cold start, both host-cluster CoreDNS pods logged that their Kubernetes plugin was waiting for API synchronization. At 08:08:52 they reported 30-second timeouts listing Services, Namespaces, and EndpointSlices from the host Kubernetes API ClusterIP `10.96.0.1:443`.
3. With the Karmada API not stable, the controller-manager and aggregated API server failed to connect to `karmada-apiserver.karmada-system.svc.cluster.local:5443` and restarted. This is consistent with the API-server startup failure; it does not establish why the host API ClusterIP was timing out.
4. The endpoint repair then failed on a distinct access error: `kubernetes-admin` was forbidden from getting Service `karmada-apiserver` in namespace `karmada-system` while the script attempted `kubectl port-forward svc/karmada-apiserver`. Its later requests to `localhost:18443` were refused because the bootstrap tunnel never became usable.

The directly evidenced blockers are **Karmada API startup failure and unsuccessful endpoint repair**, with cascading Karmada component restarts. The underlying reason the host API ClusterIP timed out during cold start is not isolated yet (service dataplane vs. API startup timing). The service-get authorization denial blocked the tunnel, but its persistence after API startup has not been established; this observation alone does not justify changing RBAC.

The recovery path starts all four nodes without waiting for host API/DNS readiness before endpoint repair. Its tunnel loop waits up to 30 seconds for a forwarding message without detecting early process failure, then issues requests to the unavailable tunnel. This produces additional connection-refused errors from the original tunnel failure. In contrast, the rebuild path waits for node and CoreDNS readiness before installing Karmada.

Existing pods reconcile and their applications start as soon as their nodes restart. Consequently, failure before the script's deployment stage does not mean the existing TrainTicket workloads remained idle. The new MongoDB storage templates were not applied during this attempt; existing pods still use their prior storage configuration. This prevents treating this attempt as a live validation of the new lifecycle implementation.

## Resource observations

- Host MemAvailable fell below the configured 6 GiB threshold at 08:09:27 UTC and reached about 5.0 GiB at 08:09:45 UTC, remaining below threshold for about 18 seconds. The guard's configured grace was 30 seconds, so it did not auto-abort; the operator stopped the testbed while Karmada was failing.
- At the minimum, memory PSI remained 0.00% and the kernel OOM-kill counter remained 0. `OOMKilled=false` for all stopped containers. This run therefore shows low available memory, but no observed OOM event or sustained memory pressure.
- `/tmp` was mounted at 32 GiB for the run; it retained about 25.23 GB of Docker tmpfs data, with about 9.13 GB available after stop. Do not shrink `/tmp` while this Docker state remains there.
- Root filesystem had about 23.16 GB available after stop.

## Next resolution sequence

1. Keep this attempt marked failed/incomplete; do not count it as a workload recovery or qualification result.
2. Establish host API readiness before checking endpoint-repair authorization. Once the API is stable, check `kubectl auth can-i get services -n karmada-system --context=karmada-host` and the corresponding port-forward permissions. Change credentials/RBAC only if the denial persists and its source is identified. Detect tunnel process exit before issuing requests to its port.
3. Add a staged Karmada-host bootstrap check before starting dependent controller workloads: verify the host API `/readyz`, CoreDNS synchronization, kube-proxy service programming, host API access through `10.96.0.1:443` from a pod, Karmada etcd DNS/TCP/health, then Karmada API `/readyz`. Record these checks with timestamps. The evidence currently points to a cold-start dependency race, but the service-IP timeout must be reproduced and localized before changing dataplane configuration.
4. Once the two bootstrap blockers are repaired, perform a short infrastructure-only recovery with the existing 6 GiB / 30-second guard and 2 GiB `/tmp` free-space guard. Do not deploy TrainTicket until all readiness checks pass and MemAvailable has a safe margin above the threshold.
5. Only then run workload deployment and seeding as a separate measured phase, preserving the same guards and capturing container-level memory, tmpfs growth, pod events, and controller/action artifacts.

## Evidence files

The run-specific monitor, command log, final state, and preserved component logs are under `results/analysis/controlled-workload-recovery-20261010T0808Z/`. The endpoint-forwarding denial is also preserved in `results/local-24gb-feasibility/endpoint-migration-20261010T080816Z/karmada-bootstrap-port-forward.log`.
