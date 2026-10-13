# HeadLight-v2 model and no-action-conditioning ablation

A dry-run can validate model wiring and tensor shapes, but it does not provide
measured evidence of forecast quality, latency, or resource use. Report those
outcomes only from measured runs under the approved protocol.

HeadLight-v2 is registered alongside HeadLight-v1 under two explicit model
types: `headlight-v2` and `headlight-v2-no-action`. Existing `headlight` and
`lstm` construction, bundle loading, policy behavior, and runtime behavior are
unchanged.

## Input and tensor contract

The learned backbone consumes causal node windows shaped
`[batch,time,service,node_feature]` and directional edge windows shaped
`[batch,time,source,destination,edge_feature]`. Model configuration freezes the
service order, service-type IDs, endpoint order, node/edge feature order,
sampling interval, readiness-feature order, and provisional forecast horizons.
The first readiness feature is the candidate `ready_fraction`, followed by
versioned auxiliary readiness state such as pending age.

Mandatory node state includes demand, CPU, latency, error rate, distinct
desired/ready/pending replica state, pending age, action recency, and explicit
missing/stale masks. The model derives three causal request features inside the
forward path: the first difference plus short- and long-window slopes. It also
adds sinusoidal lag-from-decision encoding and learned service/service-type
embeddings.

Edges contain directional call rate, source call ratio, latency, error rate,
cross-cluster status, and explicit missing/stale state. Workload propagation
uses call rate/ratio; latency and error backpressure use latency/error. Both
paths receive cross-cluster and missing/stale state.

## Backbone

Each service is encoded with left-padded causal dilated TCN blocks. Every block
uses two dilated convolutions, a residual connection, layer normalization, GELU,
and configured dropout. Only the final causal position is passed to the graph.

The graph records adjacency as `[source,destination]` and has three separately
parameterized paths:

- caller-to-callee workload propagation aggregates source messages at each
  destination;
- callee-to-caller latency/error backpressure aggregates destination messages
  at each source; and
- a self-state transformation.

The observed, row-normalized graph is the prior. A bounded residual is learnable
only on observed or local two-hop edges and is regularized by mean absolute
residual magnitude. The effective graph is row-normalized after adding the
residual.

The demand head emits q50 and a positive q90 increment for every configured
horizon, which makes quantile crossing impossible by construction. Horizon
values remain provisional until readiness profiling freezes them.

## Full action-conditioned model

The full model's learned performance head evaluates:

`g(encoded state, q50/q90 demand, candidate total, candidate placement, readiness)`

It pools candidate-conditioned service state and combines it with endpoint
embeddings. It returns end-to-end candidate/endpoint/horizon p95 latency and
SLA-violation probability. Candidate inputs enter only this head; changing
candidates cannot alter the shared per-service demand forecast. Service-local
latency is not used as a substitute for the end-to-end target.

## No-action-conditioning ablation

`headlight-v2-no-action` instantiates exactly the same temporal encoder,
embeddings, directional graph blocks, residual graph, and demand head. It does
not instantiate a learned candidate-performance head and rejects candidates in
its learned forward call.

Candidate risk is instead computed outside the learned backbone by
`CalibratedCapacityRiskSurrogate`. The surrogate uses frozen per-service request
capacity, cluster capacity weights, candidate placement/total, q90 demand, and
ready fraction. It conservatively aggregates service capacity risk and applies
frozen endpoint calibration biases to produce endpoint/horizon risk. Its latency
scale, risk temperature/bias, and readiness penalty must come from independent
calibration data and are stored in the frozen model configuration. Thus candidate
allocations still affect deterministic controller risk, but proposed-action
information cannot enter any learned representation or parameter. Reactive
safety and readiness handling remain controller concerns and are shared rather
than implemented differently in either model.

## Training and evaluation contract

`headlight.training_v2` provides:

- q50/q90 pinball losses and a q50/q90 WIS diagnostic;
- empirical q90 coverage and an explicit quantile-crossing rate;
- candidate p95 loss;
- SLA Brier score and expected calibration error;
- metrics restricted to a held-out allocation-boundary mask;
- L1 regularization for the sparse residual graph; and
- disjoint fitting/calibration/holdout validation that rejects research-v3 and
  research-v4 evaluation seeds and requires initialization seed 601–608.

Loss weights, calibration thresholds, layer sizes, batch sizes, and horizons are
engineering inputs rather than frozen research decisions. Training entry points
must call the existing deterministic seeding setup before model construction and
data-loader creation.

## Bundle compatibility

`headlight.model-bundle/v2` is separate from the v1 bundle schema. It hashes the
checkpoint, model configuration, feature schema, adjacency, and calibration.
Metadata binds the dataset, feature-schema and adjacency hashes; complete-run
fitting/calibration/holdout seeds; initialization seed; selection procedure; and
pre-evaluation freeze declaration. Loading revalidates component hashes, node
and feature order, graph compatibility, seed separation, and optional runtime
feature/adjacency expectations before exposing the checkpoint.

The checkpoint stores learned state only. Graph buffers, service-type IDs, and
no-action capacity-calibration buffers are validated against the model state at
bundle creation, omitted from the checkpoint, and reconstructed from the hashed
configuration and adjacency when loaded. Nested metadata keys ending in
`seed`/`seeds` are included in the evaluation-seed leakage check, so auxiliary
tuning or checkpoint-selection provenance cannot bypass the frozen denylist.

## Resource reporting

`model_parameter_count` reports exact instantiated parameters.
`estimate_peak_training_memory_bytes` provides a conservative FP32 Adam estimate
covering weights, gradients, optimizer moments, retained temporal/graph/candidate
activations, and a framework margin. This is an engineering estimate, not a
replacement for measured CUDA peak allocation during later RTX smoke tests.

For a representative provisional 63-service configuration (width 64, four TCN
blocks, two graph blocks, three horizons, two clusters, batch 16, lookback 24,
three endpoints, and eight candidates), the implemented full model has
**190,925 trainable parameters** and the no-action model has **181,255**. The conservative estimator
reports **998.39 MiB** and **998.17 MiB** peak FP32 Adam memory, respectively.
The current machine exposes an RTX 4070 Laptop GPU with 8,188 MiB—not a 12 GB
card—so both estimates fit its capacity, but measured CUDA peak memory is still
required before architecture freeze.
