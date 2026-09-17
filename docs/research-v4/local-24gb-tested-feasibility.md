# Local TrainTicket feasibility profile: `local-24gb-tested`

**Status:** prepared on 2026-09-16 and live-qualified on 2026-09-17. The
advanced-ticket slice is Ready in both workload clusters, the Karmada/CRP and
Prometheus paths have been exercised without profiling or training, and the
measured admission guard is active. No v1 or research-v3 artifact was changed.
The original machine snapshot time was `2026-09-16T22:31:55+02:00`.

## Profile and source verification

The profile is implemented in
`experiments/scripts/render_minimal_trainticket.py` and is intended for the
`advanced-ticket` slice: 11 application Deployments and seven MongoDB
Deployments. The slice retains its 18 Services, 18
`ControlledReplicaPropagation` objects, 18 Karmada `PropagationPolicy`
objects, application dependencies, and Istio injection behavior.

Before this addition, the renderer exposed three profiles:

- `source` retains the resources in the checked-in deployment manifests and
  is the deployment script's default only for the full TrainTicket graph.
- `capacity-vm` requests `50m`/`128Mi` for applications and
  `25m`/`512Mi` for databases, with `500m`/`512Mi` application and
  `200m`/`1Gi` database limits. Its proxy requests `20m`/`64Mi` and limits
  `200m`/`192Mi`.
- `local-tiny`, the previous default for every non-full slice including
  `advanced-ticket`, requests `10m`/`96Mi` for applications and `10m`/`64Mi`
  for databases, with `150m`/`512Mi` application and `200m`/`384Mi` database
  limits. Its proxy values are the ones retained below.

Those two overriding profiles also set ephemeral-storage resources; the new
profile intentionally follows the verified upstream CPU/memory contract and
does not invent ephemeral-storage values. Independently of profile, rendering
forces Deployment `replicas: 1`, disables service-account token automount,
converts a LoadBalancer Service to ClusterIP, injects Istio only into
applications, targets policies at `cluster2` and `cluster3`, and sets each CRP
placement to one replica in each cluster. Deployment-time selection is exposed
through `HEADLIGHT_TRAINTICKET_RESOURCE_PROFILE`; no existing default changed.

The supplied GitLab source was accessible on 2026-09-16. `git ls-remote` mapped
`refs/heads/main` to revision
`2d1ae2c3e255f464c993b980b207e88dced7f796`. The raw source files at that exact
revision were also fetched and parsed:

- [upstream deployment directory](https://gitlab.eclipse.org/eclipse-research-labs/nephele-project/opencall-2/headlight/ai-module/-/tree/2d1ae2c3e255f464c993b980b207e88dced7f796/deployments)
- `application-services-deployment.yaml` raw SHA-256:
  `926cf5700b61b5544d9bcd0e7ebc72b61a7cf84846c25467f804170a1bd0fd96`
- `db-services-deployment.yaml` raw SHA-256:
  `876e78d731f77cea9a005c0ccfc7d7424b4b09ce1abd5623f9d0014746b9e2ad`

All 11 selected upstream application Deployments have a `25m` CPU and `80Mi`
memory request and a `200m` CPU and `500Mi` memory limit. All seven selected
upstream database Deployments have a `25m` CPU and `50Mi` memory request and no
CPU or memory limit. These are freshly verified source values, not merely
supplied settings. The repository's complete checked-in source-manifest hashes
differ from the upstream raw-file hashes, but the selected resources were
checked by object name rather than inferred from the local files.

The pre-existing local sidecar override is deliberately retained and exposed:

| Container | CPU request | Memory request | CPU limit | Memory limit |
| --- | ---: | ---: | ---: | ---: |
| TrainTicket application | 25m | 80Mi | 200m | 500Mi |
| Istio proxy sidecar | 10m | 64Mi | 100m | 128Mi |
| Combined application pod | 35m | 144Mi | 300m | 628Mi |
| MongoDB pod | 25m | 50Mi | **unbounded** | **unbounded** |

The sidecar values are the former `local-tiny` annotations:
`sidecar.istio.io/proxyCPU=10m`, `proxyMemory=64Mi`, `proxyCPULimit=100m`, and
`proxyMemoryLimit=128Mi`. Live `ts-auth` pods in both workload clusters confirm
that the installed Istio injector honors those exact values. Databases retain
`sidecar.istio.io/inject=false`.

No `LimitRange` or `ResourceQuota` exists in any inspected namespace on any of
the four kind clusters. Namespace defaults therefore do not add database
limits or otherwise change the profile's effective CPU or memory resources.
Unspecified database limits remain unbounded. The profile does not use the
`local-tiny` 384Mi database limit or add an eight-extra-pod cap.

## Machine and runtime snapshot

| Item | Observed value |
| --- | --- |
| Host | Native Ubuntu 24.04 Linux, kernel 6.14; no WSL, VM, or outer-container marker |
| CPU | AMD Ryzen 7 7435HS, 8 physical cores, 16 threads |
| RAM | 24,865,394,688 bytes (23.16GiB) total; 6,859,378,688 bytes (6.39GiB) available at snapshot |
| Swap | 4,294,963,200 bytes total; 3,623,755,776 bytes free |
| Workspace disk | ext4 on `/dev/nvme0n1p2`; 1,005,867,986,944 bytes total, 193,442,959,360 bytes (180.16GiB) available |
| Docker | Native Linux Docker daemon, overlay2; reports 16 CPUs and 24,865,394,688 bytes |
| kind nodes | Four `kindest/node:v1.32.0` containers; no Docker memory, CPU quota, NanoCPU, or cpuset constraint |
| Per-node report | Each kind node reports 16 CPUs and 24,282,612Ki allocatable memory; these are the same shared host resources, not four independent machines |
| Native k3s | A separate host k3s server is running alongside kind |

At the snapshot, host memory use was 18,006,016,000 bytes (16.77GiB). Docker
reported approximately 0.81GiB, 0.62GiB, 4.57GiB, and 4.53GiB consumed by the
Karmada-host, cluster1, cluster2, and cluster3 node containers respectively.
Those are instantaneous consumption measurements and include current
workloads; they are not Kubernetes reservations and must not be compared as if
they were resource requests.

Three unrelated `sonarsource/sonarqube-mcp` containers were also running with
no published ports.

## Existing clusters, workloads, and ports

Four kind clusters exist: `karmada-host`, `cluster1`, `cluster2`, and
`cluster3`. The ambient kubeconfig points at a protected native k3s config and
is unusable to this user; repository commands must use
`.kube/headlight-testbed.config` explicitly.

At the original snapshot, the testbed was not ready for deployment:

- The Karmada API endpoint in the repository kubeconfig (`172.22.0.2:32443`)
  refuses connections. Five of seven `karmada-system` application pods are not
  Ready, although the CRP and Actions Handler controller pods report Ready.
- `cluster2` and `cluster3` each have 18 active TrainTicket pods: all seven
  database pods are 1/1 Ready, four application pods are 1/2 Ready, and seven
  application pods are 0/2 Ready. Istio, metrics-server, and some Prometheus
  components are also unready or crash-looping.
- `cluster1` has only nine Kubernetes/local-storage infrastructure pods and no
  TrainTicket, Istio, monitoring, or other application workload. It is created
  and registered by the testbed rebuild path, while workload propagation and
  monitoring target only `cluster2` and `cluster3`. That demonstrates it is
  currently idle, not that it is unnecessary; it was not removed.
- `karmada-host` is not unused: it hosts Karmada, CRP, and Actions Handler
  control-plane components.

Published kind API ports are `127.0.0.1:45761` (Karmada host), `:36315`
(`cluster1`), `:35915` (`cluster2`), and `:38585` (`cluster3`). Native k3s also
occupies `6443`, `6444`, `10010`, `10248`, `10249`, `10250`, and
`10256`-`10259`; PostgreSQL occupies `5432` and CUPS occupies `631`. The
deployment seeding ports `11178`, `11179`, `12340`, and `12341`, and the smoke
Prometheus port `39090`, were free at the snapshot.

## Configured resource totals

The initial placement is one replica of every application and database in
each workload cluster: 22 application pods with 22 Istio sidecars and 14
database pods across `cluster2` and `cluster3`. The existing service profile's
unchanged maxima are six replicas per scalable application in `cluster2` and
eight in `cluster3`; databases remain fixed at one per cluster. Thus the
configured maximum is 154 application pods/sidecars plus 14 database pods.

Workload-only totals:

| Placement | CPU requests | Memory requests | Finite CPU-limit subtotal | Finite memory-limit subtotal | Effective maximum |
| --- | ---: | ---: | ---: | ---: | --- |
| Initial, cluster2 | 560m | 1,934Mi | 3,300m | 6,908Mi | Unbounded because DB limits are absent |
| Initial, cluster3 | 560m | 1,934Mi | 3,300m | 6,908Mi | Unbounded because DB limits are absent |
| Initial, both | 1,120m | 3,868Mi (3.78GiB) | 6,600m | 13,816Mi | Unbounded |
| Configured max, cluster2 | 2,485m | 9,854Mi | 19,800m | 41,448Mi | Unbounded |
| Configured max, cluster3 | 3,255m | 13,022Mi | 26,400m | 55,264Mi | Unbounded |
| Configured max, both | 5,740m | 22,876Mi (22.34GiB) | 46,200m | 96,712Mi | Unbounded |

Infrastructure totals below are calculated from active, nonterminal pod specs
at the snapshot, excluding the `trainticket` namespace. Kubernetes scheduling
semantics were used for init containers. A finite-limit subtotal is shown for
visibility, but an aggregate containing any unbounded container is itself
unbounded.

| Cluster | Active infra pods | CPU requests | Memory requests | Finite CPU-limit subtotal | Finite memory-limit subtotal | Pods with unbounded CPU / memory |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| karmada-host | 18 | 1,070m | 418Mi | 850m | 774Mi | 15 / 13 |
| cluster1 | 9 | 950m | 290Mi | 100m | 390Mi | 8 / 6 |
| cluster2 | 16 | 1,825m | 3,882Mi | 2,900m | 5,894Mi | 12 / 10 |
| cluster3 | 16 | 1,825m | 3,882Mi | 2,900m | 5,894Mi | 12 / 10 |
| Total | 59 | 5,670m | 8,472Mi (8.27GiB) | 6,750m | 12,952Mi | aggregate unbounded |

Combining the target workload with all currently configured infrastructure:

| State | CPU requests | Memory requests | Finite CPU-limit subtotal | Finite memory-limit subtotal | Effective maximum |
| --- | ---: | ---: | ---: | ---: | --- |
| Initial | 6,790m | 12,340Mi (12.05GiB) | 13,350m | 26,768Mi | Unbounded |
| Configured max | 11,410m | 31,348Mi (30.61GiB) | 52,950m | 109,664Mi | Unbounded |

Requests are scheduler reservations, not predicted or measured consumption.
Limits are ceilings only where specified. The maximum configured memory
requests alone exceed physical RAM by about 7.45GiB. Because the two kind
member nodes each advertise the full shared host capacity, their independent
schedulers can admit that cross-cluster overcommit. Initial reservations fit
on paper, but the 6.39GiB available-memory snapshot leaves limited transient
headroom for image pulls, JVM startup, page cache, MongoDB, Istio, and broken
pods restarting.

## Render, validate, and eventual deployment commands

Render without contacting or changing a cluster:

```bash
cd /home/dimi/headlight-jsa
python3 experiments/scripts/render_minimal_trainticket.py \
  --namespace trainticket \
  --path advanced-ticket \
  --resource-profile local-24gb-tested \
  --output /tmp/headlight-local-24gb-tested.yaml
```

Run the focused rendering tests:

```bash
cd /home/dimi/headlight-jsa
python3 -m unittest experiments.tests.test_local_24gb_profile -v
```

The exact Karmada/CRP deployment command for a future clean replay is:

```bash
cd /home/dimi/headlight-jsa
HEADLIGHT_KUBECONFIG="$PWD/.kube/headlight-testbed.config" \
HEADLIGHT_TRAINTICKET_NAMESPACE=trainticket \
HEADLIGHT_TRAINTICKET_PATH=advanced-ticket \
HEADLIGHT_TRAINTICKET_RESOURCE_PROFILE=local-24gb-tested \
HEADLIGHT_TRAINTICKET_DEPLOY_MODE=karmada \
HEADLIGHT_TRAINTICKET_ACTIVE_CLUSTERS="cluster2 cluster3" \
HEADLIGHT_MINIMAL_TRAINTICKET_MANIFEST="$PWD/experiments/testbed/trainticket-minimal/rendered-advanced-ticket-local-24gb-tested.yaml" \
bash experiments/deploy_minimal_trainticket.sh
```

That script preserves the HeadLight actuation path by applying the CRPs and
Karmada policies, waiting in both workload clusters, and seeding required auth
and route data. The live qualification used an equivalent serialized apply so
only one legacy Spring service cold-started at a time; this avoided stacking
JVM startup peaks on the shared host.

## Live qualification result

The host inotify settings are now both active and persistent in
`/etc/sysctl.d/99-headlight-kind.conf`:
`fs.inotify.max_user_instances=8192` and
`fs.inotify.max_user_watches=1048576`.

The Karmada endpoint migration is also complete. The repository kubeconfig now
uses the certificate-valid external endpoint `https://localhost:32443`, backed
by the bounded `headlight-karmada-api-proxy` container. Member registrations
use stable Docker DNS names instead of raw Docker IPs:
`https://cluster1-control-plane:6443`,
`https://cluster2-control-plane:6443`, and
`https://cluster3-control-plane:6443`. Karmada `/readyz` returns `ok`, and all
three intended members report `Ready=True`. `cluster1` remains a registered
spare with no TrainTicket workload; it was not removed because the bootstrap
and topology still intentionally include it.

The serialized rollout produced 18/18 exact Deployments Ready in each of
`cluster2` and `cluster3`, with one initial replica per Deployment. Application,
database, and sidecar resources match this profile. Required auth and route
seed checks pass in both clusters. No workload pod restarted during the new
cold starts, neither member reported memory pressure, and no eviction or OOM
event occurred.

The controlled HeadLight actuation-path check changed `ts-basic` from 1/1 to
2/1 replicas through its `ControlledReplicaPropagation`, waited for both
placements to become Ready, and restored 1/1. Scale-to-ready took 179 seconds;
restore-to-ready took approximately one second. A later simultaneous 2/2
boundary check also reached two Ready replicas in both clusters before being
restored.

Prometheus returned all required experiment series in both clusters:
`cpu_seconds`, `memory_working_set_bytes`, and `pod_count`. In-cluster smoke
requests also produced nonempty `request_rate` and `istio_p95_latency_ms`
series, confirming the Istio telemetry route without starting profiling or
training.

### Measured memory and admission decision

During 686 two-second serialized-rollout samples, minimum host-available memory
was 3,579,424,768 bytes (3.33GiB), corresponding to peak host use of
21,285,965,824 bytes. Peak swap use was 2,894,204,928 bytes. During the
simultaneous 2/2 admission-boundary check, minimum available memory was
3,542,589,440 bytes (3.30GiB) and peak swap use was 3,061,161,984 bytes.
These are consumption observations, not reservations.

At steady state, Prometheus observed approximately 4.26GB and 4.31GB of
TrainTicket working set in cluster2 and cluster3. The seven MongoDB pods used
approximately 340MB and 338MB in aggregate, with the largest individual
MongoDB pod below 50MB. Application pods including sidecars reached roughly
392MB individually.

The selected admission guard is therefore:

- initial namespace memory requests: 1,934Mi per cluster;
- one additional application pod request: 144Mi;
- `ResourceQuota` hard `requests.memory`: **2,078Mi per cluster**;
- local controller maximum: **2 replicas per service per cluster**, in the
  additive `advanced-ticket-local-24gb-tested.json` service profile.

The quota is propagated by Karmada as `local-24gb-tested-admission`. Both
members report `hard=2078Mi`, `used=1934Mi` at 1/1 steady state, and a
server-side dry-run requesting 145Mi is rejected because only 144Mi remains.
At 2/2, the measured request usage reaches the quota boundary. The quota is the
global namespace guard; the per-service maximum alone would not prevent many
services scaling concurrently. It still permits one normal rolling-update
surge or one HeadLight scale-up per cluster, but not both simultaneously.

MongoDB remains intentionally **unbounded** in this profile. The observed idle
working sets show that an invented 384Mi limit is unnecessary for this run,
but an idle/no-load feasibility test cannot establish a safe production limit.
The request quota controls admission without pretending to be an RSS ceiling.

Evidence is under
`results/local-24gb-feasibility/run-20260917T181049Z/`, including rendered
manifests, before/after objects, two-second memory samples, CRP snapshots,
quota checks, workload working sets, and full Prometheus query results.

## Remaining feasibility questions

1. What are MongoDB and JVM peak working sets under the actual qualification
   transaction mix? The current run proves cold-start and idle/smoke
   feasibility only.
2. Is one additional application per cluster enough controller freedom to
   produce an informative capacity experiment, or will the measured quota bind
   too early under load?
3. How much cold-start headroom remains when the user's unrelated desktop apps
   and the separate native k3s workload vary? The qualification should retain
   the preflight headroom check rather than assuming this snapshot is stable.
4. Are the native k3s services intentional long-term co-tenants? They were not
   changed because their ownership and necessity are outside this testbed.
5. Should MongoDB receive explicit limits after a no-training load pilot records
   its true peak plus an agreed safety margin? The present evidence does not
   justify one.
