# Live qualification attempt — 2026-10-10 08:25 UTC
Evidence note: Dry-run validation is not measured evidence; any measured results here apply only to the run and scope explicitly described.

## Result

The user requested another live qualification attempt. Infrastructure recovery and a Mongo storage rollout were attempted under the existing 6 GiB / 30-second memory guard. The guard aborted during application startup at 08:31:39 UTC. The planned 780-second active workload, qualification model-history collection, seeding, and calibration did not start. This is a failed startup attempt, not a completed qualification or calibration result.

All four Kind nodes and the Karmada API proxy were verified stopped after the abort. The host kernel OOM-kill counter remained zero; all five containers reported `OOMKilled=false`. Available host memory recovered to approximately 21.9 GiB after shutdown.

## What was attempted

1. Started the existing external guard with 6 GiB memory threshold, 30-second grace, 2 GiB free-space threshold for `/tmp`, and 2-second nominal sampling.
2. Started the Karmada host separately and allowed its dependent services to recover. The main Karmada API, CoreDNS, etcd, and Karmada components became ready. The host identity's Service authorization check returned `yes`, confirming that the previous startup denial did not persist in this attempt. Several initial dependent component restarts occurred before readiness.
3. Applied the advanced-ticket/capacity-vm manifest with `pod-emptydir` Mongo storage to Karmada. Captured all 18 CRPs with requested placements of one replica in cluster2 and one in cluster3.
4. Started cluster2, then cluster1 and cluster3. Removed the retained AI deployment from cluster3 when its API became available. Some revised Mongo deployments were observed running in cluster2. Old runtime data was reclaimed by runtime garbage collection during recovery.
5. Requested two aggregate replicas for each source Deployment as a baseline reset. Subsequent terminal snapshots still showed four source replicas for several applications, and multiple application/database pods temporarily concentrated in cluster2 while cluster3 was unavailable. The requested baseline therefore did not settle before the abort. The cause of the reset being superseded was not isolated in this attempt.

## Resource evidence

Available memory crossed below 6 GiB at approximately 08:31:06 UTC. At automatic abort it was 3,010,551,808 bytes (2.80 GiB) and had stayed below the threshold for 32.69 seconds. The full grace period was allowed; this was not an operator stop on a brief warning.

The abort's kernel OOM counter was zero, full-memory PSI average over ten seconds was 0.00%, and `/tmp` still had 9,842,475,008 bytes free. The filesystem guard did not cause the interruption. Host shared-memory accounting was 24,578,367,488 bytes, reflecting substantial RAM-backed storage.

The diagnostic Docker samples near abort reported cluster2 at 13.28 GiB and cluster3 at 8.22 GiB, with the Karmada host at 1.63 GiB and cluster1 at approximately 764 MiB. These container figures and host shared-memory figures are different accounting views and should not be added as an exact memory balance.

## Limits and next action

The revised Mongo rollout was partial and its completion was not verified. Seeding remains required. The member/source baseline was not stable, so this attempt does not establish the memory requirement of a correctly restored baseline or of the planned qualification traffic.

Another identical restart is not supported by this outcome. The next recovery needs enough memory headroom for the rollout and explicit verification of actual member replica counts after removing retained controllers. Disk-backed Docker/Kind storage would remove substantial persistent RAM overhead; its migration remains unfinished. Qualification can proceed once workload deployment, seeding, actual baseline placement, and resource headroom pass together.

## Evidence

Run directory: `results/headlight-v1-revised/live-qualification-staged-20261010T082507Z/`.

Key files: `ABORT`, `host-memory.jsonl`, `host-memory-diagnostics.jsonl`, `attempt-result.json`, `qualification-plan.json`, `karmada-startup.log`, `karmada-apiserver-first-start.log`, `template-apply.log`, `crps-recovery-before.json`, `crps-pre-qualification.json`, `source-baseline-reset.log`, `cluster2-rollout-mid.json`, and `cluster2-mongo-cri-before.json`.
