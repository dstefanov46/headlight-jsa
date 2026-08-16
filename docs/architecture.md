# Architecture and data flow

Headlight closes a control loop across application metrics, forecasting,
placement decisions, and Kubernetes state:

```text
Locust/workload -> application + Istio/cAdvisor -> Prometheus
       -> AI Module (features + frozen model) -> Actions Handler
       -> ControlledReplicaPropagation -> Karmada -> member clusters
```

![Headlight AI workflow](assets/ai-module-workflow.png)

The relocated component diagrams are retained in [`assets/`](assets/), including
the metrics collection pipeline and component context views.

The AI Module is the policy client. It reads aligned metrics, applies the
versioned service profile and hash-verified model bundle, then proposes desired
replicas. The Actions Handler is a narrow REST and batching boundary: it accepts
placement actions and periodically patches CRP resources through the Karmada API.
CRP is the enforcement boundary. Its controller creates capacity before
deleting capacity and uses `maxUnavailable` and readiness to preserve the
configured availability invariant during migration.

Training is offline and separate from live inference. The active Headlight
model uses seven base metrics, seven missing-value masks, leak-free scaling,
traffic adjacency, temporal scoring, graph message passing, and a multitask
forecast head. Legacy models remain for provenance and comparison only.

The dry-run runner exercises configuration resolution and planned stages without
touching Kubernetes. A measured run additionally records versions, raw traces,
cluster events, CRP transitions, and validated summaries. These are different
validation classes and must not be conflated.
