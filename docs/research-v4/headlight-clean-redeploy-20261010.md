# Clean testbed redeployment — 2026-10-10
Evidence note: Dry-run validation is not measured evidence; any measured results here apply only to the run and scope explicitly described.

Status: **redeployment and gateway checks passed; active qualification aborted and invalid**. All five testbed containers are stopped.

## Scope

The user authorized removal and recreation of the current local testbed to clear retained state and memory. Previous run evidence and private kubeconfig/Karmada configuration backups were preserved. The four Kind clusters and Karmada API proxy were removed and recreated. This does not replace the frozen v1 model, policy or capacity values, and is not calibration or an evaluation result.

Evidence directory: `results/headlight-v1-revised/clean-redeploy-20261010T084418Z/`.

## Verified redeployment

- Teardown reclaimed approximately 19.85 GiB from Docker's RAM-backed storage. Host available memory recovered to approximately 41.97 GiB before rebuilding.
- Fresh Karmada components became Ready with zero restarts. All three member clusters registered as Ready.
- All 18 TrainTicket deployments in each of cluster2 and cluster3 had exactly one desired, updated and Ready replica, with zero container restarts at the baseline checkpoint. All 18 CRPs requested one replica in each workload cluster.
- All 14 Mongo pods had the `pod-emptydir-v1` annotation and explicit `emptyDir` mounts for `/data/db` and `/data/configdb`. This storage configuration was applied from initial deployment. Authentication and route data were seeded through the deployment script.
- Prometheus was installed in both workload clusters and the gateway in cluster1. A 60-second gateway smoke completed with 93 successful login requests, 61 route lookups and 31 travel searches. Each endpoint succeeded through both workload clusters.
- The instrumented v1 image was validated against the original frozen bundle and policy, then loaded into cluster3. Image ID: `sha256:4f7b69dcef59791bc995ce79cd895f81cdae753db09184ca48d34e2d59d084ed`.

## Memory guard

The existing external guard uses a 6 GiB available-memory threshold, a 30-second grace period, two-second nominal sampling, immediate abort on increased kernel OOM kills or severe full-memory PSI, and a 2 GiB `/tmp` free-space threshold.

During initial startup, available memory stayed below 6 GiB for 23.59 seconds and then recovered. The guard allowed recovery without stopping the testbed. Available memory subsequently settled around 10–11 GiB. This demonstrates that this startup dip was temporary; it does not establish the source of the earlier sustained memory consumption.

Docker remains on `/tmp/headlight-docker`, a RAM-backed filesystem, currently sized to 32 GiB. Teardown reclaimed retained data but did not migrate Docker to disk.

## Active qualification

The existing readiness harness was copied into the new evidence directory with an explicit new run identity. It uses development/readiness seed 21000 and 780 seconds of active C=4 flash-crowd traffic. C=4 remains an inherited workload setting, not a new capacity estimate. The first 360 seconds fill model history, and the final 180 seconds provide forecast outcomes for decisions assessed through second 600.

The harness retains the existing readiness-only exceptions: it checks baseline CRP placements, retains warm applications while removing old controller/load objects, and bypasses the evaluation capacity-contract predicate for this non-evaluation invocation. The production runner is unchanged. Its deployment stage reapplied the manifest, causing some member pods to be recreated; readiness and seeding completed again before the controller and workload started.

The active workload began at **09:02:52 UTC**. The guard aborted at **09:09:14.759 UTC**, after **382.76 seconds** of the planned 780 seconds. Available memory had remained below 6 GiB for **32.42 seconds** and reached **4.39 GiB**. `/tmp` still had approximately 12.19 GiB free; kernel OOM kills remained zero and full-memory PSI was 0.00%. This was a sustained memory-threshold abort, not an OOM or filesystem-space abort.

The retained host stream contains 27 complete observation/decision/actuation intervals (81 diagnostic records), with zero recording errors. All 26 consecutive decision timestamp gaps were exactly 15 seconds. Four intervals contained model-forward timing and predictions. These facts verify recording in this interrupted attempt; they do not qualify the planned sustained active phase. The offline join retained 360 forecast rows, all with `missing_future_observation`, because shutdown occurred before their 180-second outcomes. Forecast accuracy cannot be scored from this attempt.

The runner reports `gateway weight updater exited during workload: 1` after the guard stopped the nodes. That is a consequence of shutdown. The external `ABORT` record establishes the initiating memory condition. The run summary remains invalid with performance not measured; its placeholder request counts must not be interpreted as actual zero traffic.

## What the clean run establishes

The baseline worked after removing retained state. Memory pressure then reproduced as active v1 increased replicas:

| Time (UTC) | Service changes | Recorded reason |
| --- | --- | --- |
| 09:03:15 | Ticket-info and travel: aggregate 2 to 4 each | Reactive guard |
| 09:04:15 | Auth: aggregate 2 to 4 | Reactive guard |
| 09:07:00 | Travel: aggregate 4 to 6 | Reactive guard |
| 09:07:15 | Ticket-info: aggregate 4 to 6 | Reactive guard |
| 09:08:00 | Auth requested aggregate 4 to 6 | Reactive guard |
| 09:08:30 | Route and station requested aggregate 2 to 4 each | Forecast plus reactive guard; forecast capacity |
| 09:09:00 | Basic requested aggregate 2 to 4 | Reactive guard |

The action handler accepted these batches with HTTP 202. Acceptance is not confirmation that every requested target settled. The snapshots just before abort show **26 desired application/database replicas per workload cluster**, compared with 18 each at baseline. Only 21 per cluster were Ready; several added pods were still starting. These snapshots precede the final basic-service scale request. There were zero container restarts in the captured pod snapshots.

The AI container's sampled cgroup memory peak was approximately **158 MiB**, with no cgroup OOM events and zero restarts. Host shared-memory accounting increased by only approximately **21.6 MiB** during active traffic, remaining near **19.85–19.87 GiB**. The working-set Docker samples grew from 10.78 to 13.72 GiB for cluster2 and 13.61 to 16.78 GiB for cluster3. These accounting views overlap and must not be summed as an exact memory balance.

Together, the evidence supports growing workload/control-plane memory under replica expansion on top of a large, persistent RAM-backed Docker footprint. It does not show rapid Mongo storage growth or an AI-process memory leak in this attempt, and it does not prove a complete per-process allocation of the memory loss. A forecast-only explanation is insufficient: reactive scaling began several minutes before the first model forecasts.

## Final state and next action

All four Kind node containers and the API proxy were verified stopped and `OOMKilled=false`. Available host memory recovered to approximately **24.88 GiB**. The final check found approximately **12.48 GiB** available on `/tmp` and **21.51 GiB** on the root filesystem. Private backups and all prior run evidence are preserved. Frozen v1 bundle and policy hashes matched before and after this attempt.

The rebuilt containers are retained in their stopped state; their active replica targets have not been restored through the unavailable APIs. Do not restart all nodes with those scaled targets and call that a baseline. A future recovery must stop/remove the active controller and restore one replica per member before traffic.

Before repeating active qualification, resolve the RAM-backed Docker storage footprint and provision sufficient headroom for active replica expansion. A disk migration must account for the root filesystem's limited free space. Repeating the same teardown would clear state again but leave the demonstrated active-memory constraint in place. Preserve the frozen v1 policy while addressing infrastructure; any policy or capacity change requires a separately reported revised configuration.

Key evidence: `attempt-result.json`, `ABORT`, `baseline-validation.json`, `gateway-smoke.log`, `host-memory.jsonl`, `host-memory-diagnostics.jsonl`, `crps-active-low-memory.json`, member `*-active-low-memory-pods.json` and `*-active-low-memory-deployments.json`, `pod-resources.jsonl`, `active-analysis/`, `docker-final-states.json`, and frozen hashes before/after.
