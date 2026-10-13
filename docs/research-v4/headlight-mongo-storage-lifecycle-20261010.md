# Codex cleanup and MongoDB storage lifecycle — 2026-10-10
Evidence note: Dry-run validation is not measured evidence; any measured results here apply only to the run and scope explicitly described.

## Status

The authorized Codex cleanup, MongoDB lifecycle implementation, and local recheck
are complete. The experiment nodes remain stopped. The new MongoDB pod templates
have **not** been rolled out to the testbed, and qualification has not resumed.
Docker still stores its data in `/tmp/headlight-docker`, on the host's tmpfs.

## Codex cleanup

Removed 11 superseded application release directories across the user and root
accounts. Both accounts retain release `0.162.1`. Current release symlinks and
running executable paths were checked before removal.

The measured recovery was 4,697,542,656 bytes (4.37 GiB). This cleanup did not remove
Codex session history, configuration, or the active release.

Evidence: `results/analysis/codex-cleanup-20261010/summary.json`.

## MongoDB lifecycle implementation

The TrainTicket renderer now defaults to `pod-emptydir` storage. Each MongoDB pod
has explicit volumes for `/data/db` and `/data/configdb`, and an annotation
`headlight.research/mongo-storage: pod-emptydir-v1`.

This gives the database storage a pod lifetime. Recreating a container within the
same pod reuses the database and journals. Replacing the pod starts with empty
storage and requires the existing seeding procedure. Kubernetes documents these
semantics in its [emptyDir documentation](https://kubernetes.io/docs/concepts/storage/volumes/#emptydir).

The volumes use the node filesystem, with no `medium: Memory` setting. This does
**not** make them physical disk storage while the Kind node's Docker backing
store remains on tmpfs. Moving Docker off `/tmp` is a separate pending action.

Changed implementation files:

- `experiments/scripts/render_minimal_trainticket.py`: explicit mounts, pod
  volumes, idempotent normalization, conflict rejection, and storage CLI option.
- `experiments/deploy_minimal_trainticket.sh`: forwards
  `HEADLIGHT_TRAINTICKET_MONGO_STORAGE` to the renderer.
- `experiments/run_experiment.py`: forwards the selected mode to deployment and
  records it with rendered manifest hashes in run provenance.
- `experiments/tests/test_mongo_storage.py`: seven regression checks.

For reproducing historical manifests, explicitly set
`HEADLIGHT_TRAINTICKET_MONGO_STORAGE=image-defined` or renderer option
`--mongo-storage image-defined`. The legacy advanced-ticket/capacity-vm manifest
hash remains exactly:

`6283b88c36e5f514264fc43e254b9f1890338129204b12ec505fbae5e0c0c0d0`

The revised manifest hash is:

`1d3d250ca4973dd3a57c98e54993d62dc485a89690f7209d2c1137c7c6eb4976`

This is a deployment environment revision. Subsequent comparison runs must record
the selected storage mode and use the same mode for the paired controllers.
Previous run manifests and frozen model/policy artifacts were preserved.
Model training, capacity values, replica limits, and MongoDB cache settings were
not changed by this implementation.

## Verification

The initial regression check failed on the missing explicit mounts before the
implementation. After implementation:

- Seven focused MongoDB storage tests passed, including legacy hash equivalence,
  non-Mongo manifest equivalence, idempotence, conflict rejection, and provenance.
- All 197 experiment tests passed.
- All 95 AI module tests passed.
- Deployment shell syntax check passed.
- CLI renders produced the expected storage modes and hashes.

### Real MongoDB restart probe

An isolated maintenance container ran the cached MongoDB image through the same
containerd CRI runtime used by cluster2. Kubernetes, kubelet, the experiment
workload, and other Kind nodes were not started. The probe mounted the two
explicit database paths onto a single synthetic pod storage directory on disk.

Four distinct MongoDB containers were created in one sandbox. After each stop,
the exited container was retained until all four attempts had completed. A
sentinel database record was written on the first attempt and read successfully
on every later attempt.

| Start attempt | Retained probe containers | Allocated database storage | Sentinel count |
| --- | ---: | ---: | ---: |
| 0 | 1 | 300.094 MiB | 1 |
| 1 | 2 | 300.242 MiB | 1 |
| 2 | 3 | 300.320 MiB | 1 |
| 3 | 4 | 300.348 MiB | 1 |

Growth across all four attempts was 266,240 bytes (0.254 MiB), rather than another
approximately 300 MiB database/journal set per container. None of the four
container metadata directories had an implicit `volumes` directory. Existing
runtime container records were preserved.

The probe required setup adjustments: host cgroup namespace with an isolated
probe cgroup, and omission of Kind's hardware identity hook from a **probe-only**
OCI base specification. That hook expects files created by normal Kind startup;
the maintenance container intentionally starts only containerd. Production Kind
runtime configuration was unchanged. The initial hook failure is preserved in
`restart-probe-setup-failure.json`.

All four probe containers, the sandbox, the maintenance container, and the
synthetic database directory were removed. The final runtime task list was empty.

Scope: this confirms container restart reuse and suppression of image-defined
implicit volumes. It does not exercise a Kubernetes rollout, kubelet removal of
an emptyDir after pod deletion, recovery seeding, workload latency, or host memory
under experiment load.

Evidence directory: `results/analysis/mongo-storage-lifecycle-20261010/`, including
`restart-probe-result.json`, runtime inventories, test logs, rendered manifests,
and `final-storage-recheck.json`.

## Final storage recheck

Measured at 07:40:24 UTC after probe cleanup:

| Quantity | Bytes | GiB |
| --- | ---: | ---: |
| Root filesystem available | 22,278,037,504 | 20.75 |
| Docker allocated storage in tmpfs | 20,830,466,048 | 19.40 |
| `/tmp` available | 4,428,402,688 | 4.12 |
| Estimated root headroom after copying Docker | 1,447,571,456 | 1.35 |

The copy estimate subtracts the current allocated footprint from available root
space. It is not a measured migration result; allocation and overhead may differ
at the destination. The existing Docker data now nominally fits on disk, but the
remaining 1.35 GiB is too small to rely on for qualification growth. More disk
headroom should be obtained before migration and workload recovery.

All 14 replacement MongoDB volume directories retained during the earlier
reclamation remain present. All 14 superseded directories remain absent. The
four Kind control-plane containers and the Karmada API proxy remain stopped.

## Next sequence

1. Obtain several additional GiB of disk headroom, using a reviewed deletion
   candidate or added storage.
2. Migrate Docker's data root onto physical disk with the testbed stopped; verify
   containers, volumes, storage usage, and removal of the old tmpfs copy.
3. Recover the testbed and perform a full workload deployment using
   `HEADLIGHT_TRAINTICKET_MONGO_STORAGE=pod-emptydir` and
   `HEADLIGHT_TRAINTICKET_SEED_ONLY=0`. A seed-only invocation does not apply the
   revised templates.
4. Verify the storage annotation and both explicit mounts in every running Mongo
   pod, finish seeding, and reclaim superseded image-defined container volumes
   through the runtime only after verifying replacement identity and readiness.
5. Recheck disk/RAM, restart counts, workload readiness, and diagnostics before
   repeating qualification. Record this revised environment separately from
   historical interrupted runs.
