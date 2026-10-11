# Threshold matched-comparison preparation

Preparation supports the registered Threshold policy through the same experiment
runner, Actions Handler, and ControlledReplicaPropagation (CRP) path. It does not
establish environmental equivalence or authorize evaluation. Retain existing
HPA/KEDA artifacts unchanged and write preparation and new runs to separate paths.

## Comparison scope

The seed104–105 extension has 12 technically valid HPA/KEDA cells, including
`poor_but_valid` performance outcomes. Use the campaign's selected valid attempt
for each cell; do not substitute a failed attempt or exclude poor performance.
Create a source manifest with:

```bash
.venv/bin/python -m experiments.scripts.prepare_threshold_baselines \
  --campaign-dir results/hpa-keda-extension/seed104-105-20261010T175756Z \
  --output NEW_PREPARATION_DIR/matched-baseline-sources.json
```

This read-only audit verifies attempt identities, recorded environment snapshot
hashes, summary validity, and retained trace hashes. It writes a new read-only
manifest. The matched runner additionally verifies both controllers' measurement
windows, request evidence, SLA, workload shape, gateway protocol, rendered workload
hashes, and exact generated trace for each seed/workload pair.

The runner accepts Threshold seeds101–105 when corresponding source evidence is
provided. The manifest builder intentionally selects only the latest seed104–105
cohort. Seeds101–103 used Docker on tmpfs; seed104–105 and the current VM use
persistent ext4. Do not silently pool these cohorts or label the older cohort a
matched host/storage comparison.

## Frozen policy and evidence

Threshold's existing scale-up (>300 ms p95 or >0.70 CPU), scale-down (two healthy
windows, <180 ms p95 and <0.35 CPU), 60-second cooldown, and bounded 6:8 placement
allocation are unchanged. Its policy hash is
`a57271d51698f92056ff147b62f2577ecc7fb0cb030005aa4f9e7f2cc8f7b00a`.
Actions now stream as `HEADLIGHT_ACTION_JSON` and are captured by the harness;
inference timing remains explicitly not applicable.

Use an explicitly built image, and set `HEADLIGHT_THRESHOLD_IMAGE` plus
`HEADLIGHT_THRESHOLD_IMAGE_ID` to its observed Kubernetes image digest. The matched
runtime check requires active actuation, an available replica, the expected
Deployment image, and a ready pod with that digest. A Docker image configuration
ID and a Kubernetes/CRI manifest digest are different identifiers; use the latter
for `HEADLIGHT_THRESHOLD_IMAGE_ID`.

## Deployment and CRP smoke

```bash
PATH="$PWD/.venv/bin:$PATH" \
HEADLIGHT_KUBECONFIG="$PWD/.kube/headlight-testbed.config" \
.venv/bin/python -m experiments.scripts.smoke_threshold_crp \
  --image YOUR_LOADED_THRESHOLD_IMAGE \
  --output-dir NEW_PREPARATION_DIR/crp-smoke --execute
```

Without `--execute`, this command only prints the plan. With it, the tool creates
an isolated namespace, a dummy workload, and a synthetic Prometheus fixture. The
real Threshold controller must request 1/1 -> 1/2 placements, receive HTTP 202,
and produce matching CRP placements and ready member replicas. Evidence includes
the deployed image IDs, controller log/actions, CRP, and member Deployments.
It stops the controller and deletes its temporary namespaces. This tests the
deployment/actuation path; it does not qualify real application capacity or the
production metric pipeline.

Separately use `smoke_trainticket_gateway.sh` with a new
`HEADLIGHT_GATEWAY_SMOKE_RESULT_DIR` to verify real login, route, and ticket-query
workflows through both gateway backends. A workflow smoke does not establish
capacity qualification.

## Evaluation gate

The frozen research-v3 contract is for direct ingress. The HPA/KEDA cohort uses
the exploratory `research-v4-gateway-v1` overlay (cluster1 Locust and HAProxy,
workloads on cluster2/3). Threshold matched mode rejects the legacy direct-ingress
capacity fallback. Matching traces alone cannot qualify the gateway deployment.

Before evaluation, settle and document a gateway qualification procedure using
registered capacity seeds, the retained resource/storage setup, and fixed C=4
comparison traces. Keep its contract separate from the historical freeze. If
qualification supports C=4 and the remaining environment/image/reset checks are
supported by evidence, retain the HPA/KEDA cells as a separately identified
gateway comparison. If capacity or another material setting must change, rerun
HPA and KEDA with Threshold under one documented protocol. Do not tune load from
evaluation results or relabel historical artifacts as newly qualified v1 cells.

Offline planning is available before resolving this gate:

```bash
HEADLIGHT_GATEWAY_PROTOCOL_PATH=experiments/configs/gateway-protocols/research-v4-gateway.yaml \
HEADLIGHT_TRAINTICKET_PATH=advanced-ticket \
HEADLIGHT_TRAINTICKET_RESOURCE_PROFILE=capacity-vm \
HEADLIGHT_TRAINTICKET_MONGO_STORAGE=image-defined \
HEADLIGHT_EXPERIMENT_OUTPUT_DIR=NEW_EMPTY_DRY_RUN_DIR \
.venv/bin/python experiments/run_experiment.py \
  --run experiments/configs/runs/threshold-gradual-ramp-multi-cluster-headlight.yaml \
  --seeds 104,105 --dry-run \
  --matched-baseline-manifest NEW_PREPARATION_DIR/matched-baseline-sources.json
```

## Recorded preparation on 2026-10-11

Evidence: `results/threshold-preparation/20261011T071451Z/`.
Base checkout: `bcbede0c70531d70e508a71047764ff6fa17877c`, with explicitly
recorded preparation source changes. All four Kind containers survived the reboot;
the APIs recovered. Karmada/TrainTicket was restored, retaining historical
image-defined Mongo storage. HAProxy had stale member IPs and was refreshed.

The Threshold smoke passed with requested and ready placements 1/1 -> 1/2.
The 90-second gateway smoke passed all three workflows and routed successes to
both member clusters. All six Threshold offline plans (three workloads x two
seeds) validated against the retained 12 HPA/KEDA cells, with C=4 and identical
trace, timing, gateway, and rendered workload evidence.

CPU count, Docker version/driver/cgroups/filesystem, member software versions, and
CPU/disk capacity match the extension snapshot. Boot and machine identities
changed; reported memory decreased by 4 KiB. Historical controller image tags
are retained evidence, not proof of historical immutable image digests or physical
host/storage performance. Full environmental equivalence remains unestablished.
The existing capacity contract fails gateway-reference validation. No evaluation
was launched, and production Threshold actuation was left stopped.

A read-only query of real Prometheus data during the completed gateway smoke
found CPU utilization for all 11 scalable services and p95 latency for five.
The other six p95 series were missing at that sampled instant. Check expected
latency coverage under the qualification workload before evaluation; the
synthetic actuation fixture does not establish that coverage. The later idle
snapshot had CPU data and no p95 observations, which must not be confused with
measured low latency. The archived query responses are in the preparation folder.

## Remaining exploratory Threshold cells

To run the five remaining exploratory cells with the prepared Threshold image,
use the single campaign entry point:

```bash
bash experiments/scripts/run_threshold_exploratory_seed104_105.sh
```

It creates a timestamped campaign under `results/threshold-exploratory/`, then
runs seed 104 Diurnal and Flash-Crowd, followed by seed 105 Gradual-Ramp,
Diurnal, and Flash-Crowd. Each cell uses the registered trace and timing, an
isolated output directory, the existing deployment/readiness checks, and the
host memory guard. The campaign stops on a failed cell. Its printed directory
can be resumed without replacing prior attempts:

```bash
bash experiments/scripts/run_threshold_exploratory_seed104_105.sh \
  --campaign-dir results/threshold-exploratory/CAMPAIGN_NAME --resume
```

These five runs are explicitly marked exploratory at unqualified C=4 and are
excluded from matched-comparison evidence. The earlier seed 104 Gradual-Ramp
trial remains in its own directory and is not rerun by this command.

Verification included 154 regression tests, then 61 focused tests covering the
updated runner/evidence paths, and a final 29 core tests after the last changes.
Shell syntax, Git whitespace checks, the frozen release manifest, deployed
workload container specifications, and the original campaign hash inventory
were also checked.
