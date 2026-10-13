# HeadLight-v2 Stage 6 local Kubernetes smoke

A dry-run or smoke check can establish wiring and preflight readiness, but it
does not provide measured performance evidence. This stage stopped before a
controller dry-run or measured evaluation.

**Status: skipped before testbed mutation.** This is a local-smoke/non-evidence
record. It contains no latency, resource, or controller-comparison result and
does not change research capacity or any research-v3 artifact.

## Stop decision

The first preflight snapshot exceeded the 18 GB RAM cap. After the user closed
unrelated applications, a recheck found host use of 16,846,946,304 B (about
15.7 GiB), which is within the cap. That recheck exposed a separate hard stop:
the existing testbed is not functionally ready for the smallest login-route
smoke. In `cluster2`, `ts-auth` was 0/2 Ready and `ts-route` was in
`CrashLoopBackOff`; the required
`controlledreplicapropagations.policy.nephele-project.eu` CRD was absent from
the Karmada host.

Repairing or reinstalling the TrainTicket/Karmada/CRP stack would be a testbed
setup project. It is outside this functional-only Stage 6 gate, so no workload,
HeadLight-v2 image, shadow controller, or scale-out request was started.

No Kubernetes object, container image, ConfigMap, Job, deployment, controller,
or replica placement was created, modified, or deleted for this stage.

## Functional checklist

| Check | Result | Notes |
| --- | --- | --- |
| Linux host | Pass | Linux x86_64 detected. |
| Docker executable and daemon | Pass | Docker 29.5.3 was reachable. |
| Kind executable | Pass | Kind was installed; four existing Kind clusters were listed. |
| kubectl executable | Pass | kubectl was installed. |
| Repository testbed kubeconfig | Pass | `.kube/headlight-testbed.config` existed and named the expected member/host contexts. |
| Default kubectl context | Not usable | The ambient default context pointed to an unreadable unrelated K3s configuration; the repository script would use its explicit kubeconfig instead. |
| Memory cap, initial snapshot | Stop | Initial host memory use exceeded the cap. |
| Memory cap, recheck | Pass | 16,846,946,304 B used; 8,018,448,384 B available. |
| Required CRP CRD | **Stop** | Absent from the Karmada host. |
| Login-route service readiness | **Stop** | `ts-auth` was not Ready and `ts-route` was crash-looping in `cluster2`. |
| Minimal TrainTicket deployment | Not run | Would require repairing the existing multi-cluster stack first. |
| HeadLight-v2 image start and metrics | Not run | Blocked before deployment. |
| HeadLight-v2 shadow decisions and schema validation | Not run | Blocked before deployment. |
| One scale-out request to Ready | Not run | Blocked before deployment. |
| CRP trace validation | Not run | No trace was created. |

## Inspected local-smoke path

The following repository components were inspected only:

- `experiments/run_minimal_trainticket_smoke.sh`
- `experiments/bootstrap_kind_karmada.sh`
- `experiments/testbed/trainticket-minimal/`
- `experiments/validate_crp_trace.py`

The minimal runner uses an explicit repository kubeconfig, creates a temporary
Locust Job, expects an existing Prometheus service by default, and writes a
local result bundle. The minimal login-route manifest still targets a
multi-cluster controlled-replica-propagation setup and includes service
readiness delays. The bootstrap script creates or validates the multi-cluster
Kind/Karmada prerequisites. With the CRD absent and required services unhealthy,
proceeding is a testbed-setup exercise rather than a bounded functional smoke.

## Sanitized preflight log

```text
artifact_class=local-smoke/non-evidence
os=Linux x86_64
docker=available
kind=available
kubectl=available
kind_clusters=4 existing
repository_testbed_contexts=5 present
host_memory_total_bytes=24865394688
host_memory_used_bytes=16846946304
host_memory_available_bytes=8018448384
memory_cap_bytes=19327352832
required_crp_crd=absent
login_route_readiness=not-ready/crash-looping
decision=SKIP: testbed repair or reinstall required
kubernetes_mutations=0
result_artifacts_created=0
```

No sanitized runtime log is attached because no runtime command was started.
This document is the sole Stage 6 artifact, and is local-smoke/non-evidence.
