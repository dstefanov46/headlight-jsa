# Headlight v1 memory and storage investigation, 2026-10-10
Evidence note: Dry-run validation is not measured evidence; any measured results here apply only to the run and scope explicitly described.

## Conclusion

Changing the qualification guard did not fix resource consumption. It changed interruption criteria and added diagnostics. The restart attempt never reached the new 6 GiB memory threshold or its 30-second grace period: it ran out of RAM-backed filesystem space instead.

Two separate mechanisms are supported by the retained evidence:

1. **Active qualification: simultaneous application startup consumed RAM.** The controller requested ten additional application pods at 06:20:15 UTC. All ten application containers and ten Istio sidecars were created at 06:21:03–04. Host available memory fell through the old 8 GiB limit at 06:21:11. Shared-memory/file growth during the drop was small. Application startup is the leading explanation; exact memory attribution per pod is unavailable.
2. **Recovery attempt: new MongoDB journals filled `/tmp`.** Restarting the Kind nodes created fourteen new MongoDB container volumes while fourteen previous volumes remained. The new volumes consumed 3.91 GiB, almost entirely preallocated WiredTiger journals. Docker storage resides on `/tmp`, a RAM-backed filesystem. Its space was exhausted before qualification began.

The earlier interpretation was incomplete because it identified the storage location without inspecting the privileged node volumes. A nonprivileged `du` cannot inventory these root-owned directories. This investigation used privileged reads to identify their contents.

No containers were restarted, storage deleted, controller changed, or live workload launched for this investigation. Evidence files and this report were added.

## Evidence retained

Directory: `results/analysis/headlight-v1-memory-investigation-20261010/`.

- `volume-forensics.json`: database volume files, allocated bytes, timestamps, container statuses, MongoDB startup excerpts, and application/sidecar creation times.
- `timeline-evidence.json`: recorded decisions and actuation requests, memory samples from both attempts, and source SHA-256 hashes.
- Four `*-du.txt` inventories: allocated bytes in each Kind node volume.
- `docker-journal.txt` and `kernel-journal.txt`: host logs covering 06:00–06:45 UTC.
- `docker-inspect.json` and `cluster3-containerd-config.toml`: stopped-node storage configuration.

Filesystem inventories are post-interruption snapshots. Container metadata reflects the stopped runtime's last stored state, not live process state.

## 1. Active qualification: what happened at 06:21

Source: `results/headlight-v1-revised/live-qualification-active-rerun-20261010T0553Z/`.

| UTC | Evidence |
| --- | --- |
| 06:20:15 | First usable forecast batch. Five services request 1+1 → 2+2 replicas, adding ten application pods in total. Actuation endpoint returns HTTP 202. |
| 06:21:03–04 | Retained CRI statuses and container-log links identify all ten new application containers plus ten new Istio sidecars. |
| 06:21:01 | `MemAvailable` 9.64 GiB. |
| 06:21:06 | `MemAvailable` 8.60 GiB. |
| 06:21:11 | `MemAvailable` 7.97 GiB; old guard stops the testbed. `/tmp` still has 3.70 GiB free. |

Across 06:21:01–11, available memory decreased by 1.66 GiB while `Shmem` increased by only about 3.7 MiB. The immediate drop therefore has a different signature from the later filesystem fill. Application limits in retained container metadata are 512 MiB each; sidecars have 192 MiB limits. These are ceilings, not measured consumption. Twenty simultaneous container startups can create meaningful transient and sustained demand.

The batch reasons and sizing inputs are recorded:

| Service | Decision reason | Unclipped forecast requirement | Forecast ceiling | Requested total after step limit |
| --- | --- | ---: | ---: | ---: |
| ts-basic | reactive-guard | 3; forecast marked stale | 3 | 4 |
| ts-route | forecast-capacity | 42 | 14 | 4 |
| ts-station | forecast-capacity | 43 | 14 | 4 |
| ts-ticketinfo | forecast-and-reactive-guard | 50 | 14 | 4 |
| ts-travel | forecast-and-reactive-guard | 90 | 14 | 4 |

For example, ts-travel's request requirement is approximately 89.89 because its forecast is divided by the frozen 0.04444 requests/s per-pod capacity. This establishes the decision path; it does not establish forecast error against future observations. Forecast accuracy and capacity estimation still require separate audits.

HTTP 202 records acceptance of the actuation request. The subsequent container metadata establishes actual creation; Ready replicas and settled memory remain different quantities. Later action rows with lower replica totals contain readiness-derived states and empty actuation batches, so they are not evidence of scale-in undoing this batch.

The AI module's sampled cgroup peak was 164,827,136 bytes, approximately 157 MiB, with no sampled OOM events. Its own memory is too small to explain the host drop. Host kernel logs for this interval contain no OOM-kill records. This was a threshold-triggered interruption, not an established host OOM.

**Remaining uncertainty:** without simultaneous per-container memory samples we cannot assign the 1.66 GiB exactly, prove a leak, or determine whether startup would have settled safely if the run had continued. The new 6 GiB/grace path has not been qualified by this failed restart.

## 2. Recovery: what actually filled `/tmp`

Source: `results/headlight-v1-revised/live-qualification-active-rerun-guard6-20261010T0639Z/`.

`/etc/docker/daemon.json` sets `data-root` to `/tmp/headlight-docker`. `/tmp` is a tmpfs with 25,258,921,984 bytes capacity, approximately 23.52 GiB. Files stored there consume host RAM; stopping their containers does not delete them. The host has no swap.

The post-stop privileged inventory finds:

| Allocated storage | Approximate GiB | Contents |
| --- | ---: | --- |
| Entire Docker data root | 23.51 | Almost all available `/tmp` space |
| MongoDB journal files | 8.01 | 28 container volume instances across cluster2 and cluster3 |
| Nested containerd image snapshots and blobs | 12.27 | Kubernetes, application, monitoring, Istio, and AI image storage across four nodes |
| Host Docker layers | 2.70 | Includes the Kind base and instrumented AI image |

The category rows are components of the total, not additional memory to add to it. Node volumes account for about 20.80 GiB of the total. Application logs are only a few MiB per worker node, so this is not runaway diagnostic logging.

### Concrete allocation chain

- Fourteen older MongoDB container volumes remained, consuming **4.11 GiB**. Their stored statuses were finished/unknown when node recovery reconciled them.
- Fourteen new MongoDB containers were created at **06:40:00–03**, consuming **3.91 GiB** by the post-stop inventory.
- Their storage consists predominantly of **100 MiB `WiredTigerLog` and `WiredTigerPreplog` files**, normally about 300 MiB per instance. Two new instances have only about 200 MiB allocated in the interrupted snapshot.
- The Mongo image configuration declares `/data/db` and `/data/configdb` volumes. The retained Kubernetes Mongo pod specifications have **no explicit database volume mounts**. Actual files are under `.../lib/containerd/io.containerd.grpc.v1.cri/containers/<id>/volumes/<id>/journal/`.
- This confirms container-specific database storage and retained previous instances during recovery. We have not established why runtime garbage collection did not reclaim them in time, or that it would never reclaim them.

The host trace begins with about 4.00 GiB free in `/tmp`. At 06:40:10 only 1.04 GiB remains, while available RAM is still **16.18 GiB**. The unchanged 2 GiB filesystem guard fires. Docker first records **`no space left on device` at 06:40:14**. Only about 18 MiB filesystem space remains after shutdown.

The storage failure is real, independent of the 6 GiB memory threshold. Capturing diagnostics and stopping whole Kind nodes takes several seconds; the files continued allocating during that interval. Container exit 137 after Docker's stop timeout is not evidence of an OOM kill. No host kernel OOM-kill records occur in the inspected interval.

### Additional configuration finding

MongoDB 4.0.28 logs `cache_size=23576M` in each process although the recorded container memory limit is 1 GiB. That is an oversized configured cache ceiling, not proof that the process allocated 23 GiB. It deserves a separate explicit cache-budget check. It does not explain the retained journal bytes, and the current evidence does not attribute the active RAM drop to MongoDB cache growth.

## 3. What the implemented changes achieved

- **Controller recording:** useful. It identifies the exact five-service scale-out, reasons, forecasts, and capacity conversion. Previously those controller decisions were missing.
- **Memory guard/grace:** changes stop criteria and visibility. It does not reduce replicas, JVM startup memory, database caches, image storage, or retained database journals. This attempt did not exercise its memory-warning/recovery behavior.
- **Immediate storage guard:** detected the correct recovery blocker, although shutdown latency allowed the filesystem to reach exhaustion.

Repeated stop/start recovery can increase the retained footprint before garbage collection. Treating that as a fresh qualification attempt without checking nested database volumes was insufficient. More threshold changes alone do not address either resource source.

## 4. Resolution order

1. **Preserve evidence and keep this interrupted attempt invalid.** Save the database/container inventory before cleanup. Do not interpret the recovery failure as a new forecast or model failure.
2. **Provide adequate disk-backed Docker storage.** The root filesystem currently has only about 4.9 GiB available, so moving the current 23.5 GiB data root there is not feasible without expanded/attached storage. Prepare capacity, migrate with Docker stopped, and verify the resulting configuration. Do not enlarge tmpfs as a resource fix.
3. **Correct database storage lifecycle.** Use explicit database mounts with a documented reset/persistence rule appropriate to experiments. Reclaim verified obsolete container volumes through the runtime or rebuild the disposable testbed after preserving evidence; do not manually delete arbitrary containerd directories. The older retained database set accounts for about 4.1 GiB, but reclaimability must be checked before removal. Verify bounded storage across a controlled restart.
4. **Measure a complete resource balance before and during active qualification.** Sample all application, database, sidecar, and controller cgroups, host memory/PSI, replica spec and Ready counts, and nested storage. Preserve samples outside the testbed. Measure both startup peaks and settled usage so the next interruption has direct attribution.
5. **Qualify the environment and guard, then run the development active phase.** Establish idle and restart headroom first. Check memory-warning/recovery behavior without stopping the real workload. Keep frozen v1 model, capacity, and policy identifiable. A further active run should be diagnostic and its duration should include model history and the planned observation horizon.
6. **Address v1 scaling pressure using the collected evidence.** Evaluate forecast error separately from forecast-to-capacity conversion. If sustainable-throughput estimates or serialized/budgeted scale-out are adopted, freeze and report them as a revised v1 configuration. Changing storage/cache/application settings also needs environment provenance and consistent conditions for paired baselines.

Storage repair can remove persistent RAM overhead and prevent the restart failure. It does not by itself validate the frozen v1 sizing inputs or guarantee that simultaneous scale-out will fit. Those are separate acceptance conditions.
