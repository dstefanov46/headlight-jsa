# Final HeadLight-v2 and research-v4 implementation plan

Dry-run validation checks configuration and workflow shape; it is not measured
research evidence. Performance and resource claims require completed runs and
collected measurements under the approved protocol.

## 1. Scope and fixed research contract

HeadLight-v2 is an additive, backward-compatible extension. HeadLight-v1 code, bundles, controller behavior, research-v3 configurations, frozen manifests, and results remain readable and reproducible without reinterpretation or overwrite. Research-v4 uses separate schemas, artifact roots, protocol files, controller names, workloads, seeds, and freeze metadata.

The final research-v4 controllers are:

1. **HeadLight-v2 full**: causal temporal and directional graph model with candidate-action conditioning, used by Policy-v2.
2. **HeadLight-v2 without action conditioning**: the same approved backbone, data, safety logic, and evaluation protocol, but with proposed-action information removed from the learned candidate-performance model.
3. **Threshold**: a non-learned controller whose complete policy configuration is tuned on development seeds and frozen before evaluation.
4. **LSTM-P-v4**: a newly trained, non-graph, non-action-conditioned predictive baseline using the approved research-v4 telemetry, horizons, and end-to-end targets.

HeadLight-v1 remains research-v3 pilot/development evidence. It is not a primary research-v4 controller. The frozen research-v3 LSTM-P is likewise not reused as the research-v4 LSTM baseline.

The final workloads are:

- **Rapid predictable ramp**: tests whether forecast lead time improves scale-out before demand arrives.
- **Repeating/diurnal workload with multiple cycles**: tests whether causal temporal modeling exploits repeated structure over multiple cycles.
- **Flash crowd**: tests hybrid safety, recovery, and robustness under abrupt demand. It is not expected to demonstrate forecasting superiority.

The existing gradual-ramp workload is not a final predictive research-v4 workload.

Seed partitions are immutable:

| Purpose | Seeds | Permitted use |
|---|---:|---|
| Profiling | 301–305 | Readiness, safe/unsafe boundary, action-response, placement, and label collection only |
| Development/tuning | 401, 403, 407 | Policy and Threshold tuning and the three-seed development matrix |
| Evaluation | 501–508 | Final evaluation only, after freeze |
| Training initialization | 601–608 | Optimization initialization variability only; never workload generation |

Research-v3 evaluation seeds 101–105 and all research-v3 evaluation traces/results are prohibited as research-v4 training, calibration, holdout, profiling, or tuning inputs. Evaluation seeds 501–508 are also prohibited from all pre-freeze decisions.

The final live evaluation has 96 cells:

> 4 controllers × 3 workloads × 8 unseen evaluation seeds = 96 cells

Each learned controller uses exactly one frozen checkpoint across every research-v4 evaluation seed and workload. Training-initialization variability and workload-seed variability remain separate: initialization seeds may determine the single selected checkpoint under preregistered offline rules, but they are not crossed into the 96-cell live matrix.

## 2. Repository findings that constrain the design

The implementation must preserve and explicitly correct these findings in versioned research-v4 paths:

### Offline/live aggregation mismatch

The offline feature path sums replicas, request rate, and CPU usage; takes maxima for CPU utilization and p95 latency; and request-weights mean latency and error rate. The runtime feature collector sums replicas, request rate, and CPU usage but takes maxima for the remaining metrics, including mean latency and error rate. HeadLight-v2 must use one canonical aggregation contract shared by dataset construction and serving, with conformance fixtures proving identical results from the same raw observations.

### Desired-versus-ready replica mismatch

Calibration uses ready pod count as the replica feature, while runtime collection can replace it with desired `spec.replicas`. HeadLight-v2 must carry desired, ready, and pending replicas as distinct fields. No path may overload a generic `replicas` field. Pending age and readiness state must be observable to the model and policy.

### Graph-direction mismatch

The current graph representation records `adjacency[source, destination]`, while the graph block multiplies it in a way that aggregates destination features into the source row. HeadLight-v2 must define and test directed message flow explicitly. For source-to-destination propagation, a destination aggregates messages from its incoming sources. Edge orientation, normalization, and tensor indexing must be named in the schema and verified with asymmetric toy graphs.

### Unsafe calibration seed default

The current calibration script defaults to seed 101, a research-v3 evaluation seed. Research-v4 entry points must require an explicit allowed seed and reject research-v3 and research-v4 evaluation seeds outside evaluation-only commands. Existing research-v3 scripts and artifacts remain untouched where changing them would alter the frozen protocol; the safety enforcement belongs in versioned/generalized research-v4 tooling.

### Strict v1/v3 compatibility

The tracked research-v3 protocol and freeze metadata, including the existing protocol hash, remain immutable. Existing v1 bundle loading, feature order, model construction, controller behavior, validation, and result paths must retain regression coverage. Research-v4 additions use explicit version dispatch rather than changing the meaning of v1 fields.

## 3. Corrected architecture

### 3.1 Canonical causal observation

At control time `t`, all model features must be derivable only from observations timestamped at or before `t`. The serving and offline pipelines share the same window closure, aggregation, missingness, staleness, derivative, and slope functions.

Mandatory per-service inputs are:

- desired replicas;
- ready replicas;
- pending replicas in total and by cluster;
- age of the oldest pending replica and, where available, distributional pending-age summaries;
- time since the last action affecting the service;
- request rate;
- causal request-rate first differences;
- causal short- and long-window request-rate slopes;
- CPU usage and utilization;
- service-local mean latency, p95 latency, and error rate;
- metric age plus explicit missing and stale indicators;
- lag/position encoding for every temporal position;
- service identity embedding;
- service-type embedding.

The service-type vocabulary and unknown-service behavior must be frozen in the bundle. New services must map deterministically to an unknown identity/type representation unless a future version explicitly supports vocabulary extension.

Mandatory directed edge inputs are:

- source service identity and destination service identity;
- directional call rate;
- directional call ratio relative to the source's total outgoing calls;
- edge latency;
- edge error rate;
- cross-cluster status;
- observation age;
- explicit missing and stale indicators.

Edge normalization must preserve direction. Missing edges are not silently interpreted as observed zero traffic; the data contract distinguishes absent, missing, stale, and observed-zero states.

### 3.2 Shared causal temporal/directional graph backbone

HeadLight-v2 full and the no-action-conditioning ablation share:

1. a versioned node-feature projection;
2. service identity and service-type embeddings;
3. a dynamic directed-edge encoder;
4. directional source-to-destination message passing;
5. a causal temporal encoder with lag/position encoding;
6. multi-horizon demand heads;
7. an end-to-end candidate-performance head.

The temporal encoder must be strictly causal in training and serving. Attention masks, convolution padding, or recurrence must not expose future observations. Graph operations occur at each observed time position or through another explicitly causal composition; the exact arrangement is an open engineering choice to be validated for predictive quality, memory, and latency.

Model depth, hidden width, attention heads, lookback, regularization, loss weights, parameter count, VRAM use, and inference latency are provisional engineering targets. They are not protocol facts until measured and frozen. Candidate designs must fit training and inference on an RTX 4070 with 12 GB VRAM with a documented safety margin.

### 3.3 Forecast and candidate-performance targets

Demand forecasting is multi-horizon and produces calibrated q50 and q90 request-demand forecasts per service. Horizon values remain provisional until decision-to-Ready latency and workload timing are measured in the readiness pilot.

For every valid candidate action and relevant horizon, the primary learned performance targets are:

- end-to-end workload/endpoint p95 latency, represented with predictive quantiles as justified by profiling; and
- end-to-end SLA-violation probability.

These targets must be derived from request-level or endpoint-level observations that represent the complete workload path. Service-local latency may be an auxiliary loss or diagnostic output, but it cannot replace either end-to-end target.

The conceptual candidate output axes are:

`candidate × horizon × endpoint/workload × {p95 latency prediction, SLA-violation probability}`

If p95 latency uses q50/q90 predictive quantiles, those quantiles must be named separately from the observed p95 latency statistic. Utilization/resource predictions may be included to support validity checks and policy diagnostics. The exact target transforms, weighting, endpoint pooling, censoring rules, loss functions, calibration family, and acceptance thresholds remain open until data-quality and coverage measurements support them.

### 3.4 Candidate action and placement model

Policy-v2 enumerates valid single-service replica and placement candidates. A candidate is the proposed complete per-cluster replica vector for one service, together with its difference from current desired placement. Enumeration must enforce configured bounds, cluster eligibility, capacity constraints, movement rules, and any workload-specific safety minimums before model scoring.

The implementation deliberately does not introduce joint-action modeling. Each normal control interval follows this sequence:

1. observe current telemetry and readiness state;
2. enumerate local candidates for each eligible service while holding all other services at their observed placement;
3. score candidates;
4. select at most one model-selected predictive service action for the interval;
5. submit that service's complete multi-cluster placement;
6. re-observe before another predictive action, honoring explicit readiness handling and cooldown state.

This resolves the isolated-action training versus batched-runtime mismatch. Clean action-response labels contain no simultaneous model-selected changes to multiple services.

Reactive emergency safety actions may affect multiple services when needed to protect the system. Every such action is logged with `action_origin=reactive_emergency`, an out-of-distribution marker, affected-service set, trigger, and readiness context. These intervals are excluded from clean candidate-action labels and primary action-conditioned training/calibration sets, while remaining available for robustness and safety analysis.

### 3.5 Policy-v2

Among valid candidates, Policy-v2 minimizes:

`normalized_resource_cost + lambda × calibrated_end_to_end_SLA_risk + gamma × normalized_churn`

The resource term covers the candidate's pod/CPU allocation under a frozen normalization. SLA risk comes from calibrated end-to-end predictions across required endpoints and horizons under a frozen aggregation rule. Churn includes replica deltas and placement movement under a frozen normalization.

Policy-v2 provides:

- predictive scale-out driven by q90 demand and candidate end-to-end risk;
- a reactive safety guard that can override predictive selection;
- utilization-aware scale-in that requires healthy windows and readiness stability;
- readiness-aware action serialization;
- a cooldown after relevant actions;
- full decision logging, including rejected candidates and reason codes.

The development search must include exactly the approved scale-in persistence values of 3 or 4 healthy windows and cooldown values of 60, 75, or 90 seconds. It must not freeze 12 healthy windows or 180 seconds. The `lambda`, `gamma`, trigger, capacity-margin, and scale-step grids must be preregistered before development results are inspected.

### 3.6 No-action-conditioning ablation

The final live ablation keeps the same:

- temporal and graph backbone architecture;
- approved historical telemetry and graph inputs;
- training, calibration, and holdout runs;
- end-to-end targets and forecast horizons;
- checkpoint-selection protocol;
- candidate enumeration;
- policy objective, safety guard, readiness handling, and evaluation protocol.

The learned candidate-performance head removes all proposed-action information:

- candidate replicas per cluster and in total;
- candidate-minus-current replica deltas;
- candidate placement/movement indicators;
- candidate action-validity input;
- derived embeddings or cross-features encoding the proposed action.

It still receives observed current placement, desired/ready/pending state, pending age, action recency, histories, and graph telemetry. Candidate-independent learned risk is therefore combined with the same deterministic validity, capacity, resource-cost, and churn terms used by Policy-v2. Candidate differences can still affect those deterministic policy terms; they do not enter the ablated learned performance prediction.

The comparison is controlled by the information intervention, shared data, aligned optimization/checkpoint rules, shared controller safety logic, and paired evaluation—not by a claim of identical parameter count. Any architectural adapter needed to preserve the backbone must be documented, and parameter counts must be reported rather than used as the sole comparability argument.

### 3.7 LSTM-P-v4 baseline

LSTM-P-v4 is retrained from research-v4 data. It receives:

- the same approved per-service telemetry, request-rate differences/slopes, lag encoding, service identity/type, desired/ready/pending state, pending age, action recency, missingness, and staleness inputs;
- deterministic inbound/outbound edge summary statistics computed from the approved edge telemetry;
- the same demand horizons and end-to-end forecast targets.

It receives no adjacency, neighbor identity, directional message passing, or proposed-action inputs. Its planned form is a shared per-service LSTM followed by a preregistered workload/endpoint pooling and readout mechanism; the exact pooling is validated and frozen before training.

The frozen research-v3 LSTM-P differs in feature contract, ambiguous replica representation, single-horizon behavior, service-local prediction target, training data, policy integration, checkpoint, and protocol. It remains a research-v3 artifact and must be named separately in manifests and reports.

## 4. Proposed data contracts

All contracts below are versioned as research-v4/v2. Field names are illustrative implementation names to be finalized in schema definitions; their semantics are mandatory.

### 4.1 `ObservationWindowV2`

| Field | Shape/type | Contract |
|---|---|---|
| `run_id`, `workload_id`, `seed` | scalar metadata | Identifies the complete source run and permitted seed partition |
| `decision_time` | timestamp | Right edge of the causal observation window |
| `service_ids`, `service_types` | `[S]` categorical | Frozen vocabulary with unknown handling |
| `node_values` | `[T,S,F]` float | Canonically aggregated mandatory node features |
| `node_missing`, `node_stale` | `[T,S,F]` bool | Missing and stale are distinct |
| `node_age_seconds` | `[T,S,F]` float | Age of contributing observation |
| `lag_seconds` or `position_ids` | `[T]` | Causal lag/position encoding |
| `edge_index` | `[T,2,E]` or versioned sparse equivalent | Explicit `[source,destination]` orientation |
| `edge_values` | `[T,E,G]` float | Call rate/ratio, latency, error, cross-cluster status |
| `edge_missing`, `edge_stale` | `[T,E,G]` bool | Explicit quality flags |
| `edge_age_seconds` | `[T,E,G]` float | Edge observation age |
| `desired_by_cluster` | `[T,S,C]` integer | Desired placement, never substituted for ready |
| `ready_by_cluster` | `[T,S,C]` integer | Ready placement |
| `pending_by_cluster` | `[T,S,C]` integer | Pending placement |
| `pending_age_seconds` | `[T,S,C]` float | Defined zero/missing semantics when no pending pod exists |
| `time_since_last_action_seconds` | `[T,S]` float | Based on acknowledged service-affecting action |
| `quality_flags` | structured | Scrape gaps, clock issues, endpoint completeness, exclusions |

The canonical aggregator defines sum, maximum, weighted mean, quantile, and missingness behavior once. Both offline and live code call this implementation or prove equivalence through golden fixtures.

### 4.2 `CandidateActionV2`

| Field | Shape/type | Contract |
|---|---|---|
| `candidate_id` | stable identifier | Deterministic within a decision |
| `service_id` | categorical | Exactly one predictively acted-on service |
| `current_desired_by_cluster` | `[C]` integer | Observed base placement |
| `proposed_desired_by_cluster` | `[C]` integer | Complete proposed placement |
| `delta_by_cluster`, `delta_total` | integer | Derived explicitly |
| `movement_flags` | structured | Scale, cross-cluster move, placement change |
| `valid` | bool | Result of deterministic constraints |
| `invalid_reasons` | list | Machine-readable reasons |
| `resource_cost`, `churn_cost` | float plus components | Computed with frozen normalization |
| `candidate_features` | versioned tensor | Present only for full action-conditioned learned scoring |

### 4.3 `CandidateOutcomeLabelV2`

| Field | Contract |
|---|---|
| `source_run_id`, `decision_id`, `candidate_id` | Traceable to a complete profiling run and isolated action |
| `action_origin` | `model_predictive`, `profiling_isolated`, `reactive_emergency`, or other frozen enum |
| `clean_action_label` | True only when isolation, readiness, and data-quality rules pass |
| `horizon_seconds` | One approved horizon after readiness measurement |
| `endpoint_id`/`workload_id` | End-to-end target identity |
| `offered_requests`, `completed_requests` | Target support and success accounting |
| `end_to_end_p95_ms` | Primary latency target |
| `sla_violations`, `sla_eligible_requests` | Inputs to end-to-end violation probability |
| `service_local_aux` | Optional auxiliary targets, clearly separated |
| `utilization_outcomes` | Optional resource/validity targets |
| `readiness_events` | Submission, desired, scheduled, ready, and stable timestamps where observable |
| `exclusion_reasons` | Emergency overlap, multiple predictive services, missing endpoints, truncation, stale data, etc. |

### 4.4 Action and decision log

Every interval logs the observation hash, bundle/config hashes, full valid candidate set, per-candidate model outputs, calibrated risks, objective components, selected candidate, rejected reasons, readiness state, and action result. Reactive emergency actions additionally log affected services, trigger values, `out_of_distribution=true`, and exclusion from clean labels.

### 4.5 Dataset manifest

The manifest records:

- exact complete-run membership for fitting, calibration, and holdout;
- seed partition and enforcement result;
- raw-input hashes and schema version;
- aggregation and label-builder version/hash;
- feature, service, service-type, endpoint, cluster, and horizon vocabularies;
- coverage table by service, boundary bin, action delta, placement, endpoint, horizon, and quality status;
- exclusions and reasons;
- no-overlap proof at the complete-run level;
- normalization statistics fitted only from permitted fitting runs.

Splits are by complete runs, never by windows from the same run.

### 4.6 `HeadLightBundleV2`

The immutable bundle contains:

- `bundle_schema_version=2` and controller/model family;
- model architecture and state hash;
- canonical feature and edge schema versions and ordered fields;
- service/service-type/endpoint/cluster vocabularies;
- causal lookback, lag encoding, and frozen horizons;
- normalization parameters and missing/stale rules;
- graph orientation and normalization contract;
- target definitions and endpoint aggregation;
- demand and SLA/latency calibrators;
- training, calibration, holdout, and initialization provenance;
- checkpoint-selection record and metrics;
- code revision, environment, dataset manifest, and config hashes;
- measured parameter count, peak training/inference VRAM, and inference latency distribution;
- compatibility requirements and failure behavior.

Full, no-action-conditioning, and LSTM-P-v4 each receive one independently hashed frozen bundle. The bundle loader dispatches v1 and v2 without changing v1 defaults or interpretation.

### 4.7 Offered-load trace and run manifest

For every workload-seed pair, a preregistered generator emits one request-level offered-load trace with stable request/sequence IDs and a content hash. The exact same trace is replayed for all four controllers. A final run manifest records planned trace hash, realized sequence IDs/timestamps, deviations, controller/bundle/policy hashes, infrastructure identity, and output hashes. Trace-equivalence tolerances and invalid-run rules are frozen before evaluation.

## 5. File-by-file implementation sequence

The sequence below is a future implementation order, not authorization to start a later experiment phase before its gate passes.

### Sequence A — compatibility guardrails and generalized protocol support

| File/path | Planned change |
|---|---|
| `ai-module/ai-module/headlight/bundle.py` | Add version-dispatched v2 bundle/schema loading while retaining byte-for-byte v1 semantics; add provenance and seed-partition validation hooks. |
| `experiments/lib/protocol.py` | Generalize protocol loading by explicit version; retain research-v3 paths, defaults, and hashes; add immutable seed-role validation. |
| `experiments/validate_configs.py` | Validate v4 controller/workload names, forbidden seed reuse, bundle versions, matrix dimensions, and separate roots without weakening v3 validation. |
| `experiments/lib/registry.py` | Register research-v4 names additively; never alias v1/v3 names to v2/v4 meanings. |
| `experiments/lib/freeze.py` | Generalize freeze creation/verification with explicit protocol version and immutable input hashes. |
| `experiments/validate_artifacts.py` | Dispatch v3 and v4 validation; preserve every existing v3 rule and add v4 schema, trace, checkpoint, seed, and matrix checks. |
| `experiments/configs/protocols/research-v3.yaml` | No change permitted. Add regression/hash guard only elsewhere. |
| `experiments/freeze_research_v3.py` | No semantic change; regression-test it against the tracked freeze. |
| `experiments/orchestrate_research_v3_matrix.py` | No semantic change; retain current 45-cell v3 behavior and destinations. |

### Sequence B — canonical telemetry, readiness, graph, and labels

| File/path | Planned change |
|---|---|
| `ai-module/ai-module/headlight/features.py` | Add `ObservationWindowV2`, canonical offline/live aggregation, desired/ready/pending separation, pending age, action recency, request differences/slopes, lag features, service identity/type fields, and quality indicators; preserve v1 extractors. |
| `ai-module/ai-module/headlight/graph.py` | Add dynamic directed edge construction with explicit source/destination semantics, required edge metrics, cross-cluster state, missing/stale/age fields, and direction tests; preserve the v1 graph path. |
| `ai-module/ai-module/headlight/profile.py` | Extend profiling records for readiness event timestamps, boundary state, isolated candidate action, endpoint outcomes, and exclusion provenance. |
| `experiments/lib/prometheus.py` | Collect/export the mandatory node, edge, endpoint, readiness, missingness, and age observations needed by the shared v2 contract. |
| `experiments/build_headlight_dataset.py` or a versioned v4 dataset builder | Build run-level splits and multi-horizon end-to-end labels using the canonical aggregator; reject forbidden seeds and contaminated action labels. |
| `experiments/run_calibration_trace.sh` or a versioned v4 profiling entry point | Remove unsafe implicit seed behavior for v4, require an allowed explicit seed, emit run manifests, and support isolated single-service actions. Do not alter frozen v3 outputs. |
| `ai-module/tests/` | Add golden offline/live aggregation, desired/ready/pending, causal derivatives/slopes, missing/stale, and asymmetric graph-direction tests while retaining v1 tests. |

### Sequence C — models, training, calibration, and bundles

| File/path | Planned change |
|---|---|
| `ai-module/ai-module/headlight/models.py` | Add the v2 shared causal temporal/directional graph backbone, dynamic edge encoder, multi-horizon q50/q90 demand head, end-to-end candidate-performance head, exact action-conditioning switch, and LSTM-P-v4 baseline; leave v1 classes intact. |
| `ai-module/ai-module/headlight/training.py` | Add run-level dataset partitions, multi-task losses, initialization-seed handling, independent calibration/holdout workflow, preregistered checkpoint selection, calibration fitting, resource measurement, and immutable v2 bundle creation. |
| `experiments/configs/models/` | Add versioned full, no-action-conditioning, and LSTM-P-v4 model configs; label all unmeasured architecture/loss/calibration values provisional until locked. Existing model configs remain unchanged. |
| `ai-module/tests/` | Add causality, shape, quantile ordering, candidate sensitivity/invariance, end-to-end target, serialization, deterministic initialization, and v1/v2 loader compatibility tests. |

### Sequence D — candidate enumeration and control runtime

| File/path | Planned change |
|---|---|
| `ai-module/ai-module/headlight/policy.py` | Add versioned valid replica/placement enumeration, normalized resource/SLA-risk/churn objective, q90 predictive scale-out, reactive guard, utilization-aware scale-in, readiness/cooldown state, one-predictive-service selection, and detailed reasons; keep v1 policy behavior intact. |
| `ai-module/ai-module/headlight/runtime.py` | Use canonical v2 aggregation; serialize at most one predictive service action per interval; re-observe/readiness-handle after action; permit and separately log multi-service emergency actions as OOD. |
| Live inference/actuation integration under `ai-module/` | Pass v2 observations/candidates, verify bundle/runtime schema compatibility, and submit one service's complete placement per predictive interval without changing v1 endpoints. |
| `ai-module/tests/` | Test candidate validity, complete placement, objective calculation, one-action serialization, re-observation, emergency override/OOD labels, healthy-window reset, cooldown, and rollback to v1. |
| `experiments/configs/policies/` | Add Policy-v2 search/frozen configs and a preregistered Threshold grid/frozen config with triggers, windows, cooldown, and scale steps. |

### Sequence E — workloads, trace parity, statistics, and orchestration

| File/path | Planned change |
|---|---|
| `experiments/lib/workloads.py` | Add deterministic request-level trace generation/replay, stable sequence IDs, hashes, and multiple-cycle workload support while preserving v3 generation. |
| `experiments/freeze_load_traces.py` (new) | Freeze the 24 workload-seed evaluation traces only after protocol freeze inputs are ready; validate controller-independent replay. |
| `experiments/trainticket_paper.py` | Record end-to-end endpoint latency/SLA outcomes, offered-load identity, readiness, actions, emergency/recovery events, and resource/churn metrics under explicit protocol dispatch. |
| `experiments/run_experiment.py` | Generalize safely to research-v4 manifests, bundle/policy hash checks, explicit seed roles, trace replay, and separate result roots; preserve v3 CLI/config behavior. |
| `experiments/lib/metrics.py` | Add the frozen primary constrained objective, secondary outcomes, paired-seed contrasts, descriptive intervals, and separate initialization diagnostics. |
| `experiments/generate_paper_artifacts.py` | Generate v4 tables/plots with workload-seed pairing and appropriately descriptive claims; preserve v3 generation. |
| `experiments/orchestrate_research_v4_matrix.py` (new) | Materialize exactly 96 unique final cells and refuse execution without a valid v4 freeze and one locked bundle per learned controller. |
| `experiments/freeze_research_v4.py` (new) | Freeze protocol, configs, traces, bundles/calibrators, policies, workload definitions, statistical contract, environment, and code revision. |
| `experiments/configs/protocols/research-v4.yaml` (new) | Encode the final controllers, workloads, seed partitions, phases, objective, matrix, trace parity, and artifact roots. |
| `experiments/configs/workloads/` | Add rapid predictable ramp, repeating/diurnal multi-cycle, and flash-crowd v4 definitions; do not relabel gradual-ramp. |
| `experiments/configs/controllers/` and run configs | Add explicit v4 controller profiles and phase-specific pilot, profiling, smoke, development, and evaluation configs. |
| `experiments/tests/` | Add matrix cardinality, seed-role rejection, trace equality, freeze immutability, checkpoint lock, policy-only Phase 6, statistics, and v3 non-regression tests. |

### Sequence F — documentation and artifact validation

| File/path | Planned change |
|---|---|
| `docs/research-v4/` | Document v2 schemas, profiling coverage, controller differences, phase gates, frozen hashes, statistical limitations, migration, and rollback. |
| `experiments/validate_artifacts.py` | Require all 96 cells, paired trace hashes, checkpoint/policy hashes, success/latency constraint data, no forbidden seeds, complete action logs, and no mutation of v3 roots. |
| Release/reproduction documentation | Explain that HeadLight-v1 and frozen v3 LSTM-P are historical artifacts, while the four named controllers form the v4 comparison. |

## 6. Experiment phases and explicit stop/go gates

No phase authorizes the next phase automatically. Every gate produces a reviewable manifest and either a recorded **GO** or **STOP**.

### Phase 0 — compatibility baseline

Record the clean-tree baseline, current v1/v3 tests, tracked research-v3 hashes, artifact inventories, and CLI behavior before implementing v2.

**GO only if:** v1 bundles load, v3 configuration/artifact validation remains unchanged, existing v3 paths are protected, and new version dispatch is additive.

**STOP if:** any research-v3 tracked hash, result, seed meaning, default interpretation, or controller output changes.

### Phase 1 — synthetic/offline RTX smoke

Use synthetic and recorded non-evaluation fixtures to validate canonical aggregation, causal derivatives/slopes, dynamic graph direction, candidate enumeration, multi-horizon shapes, end-to-end label construction, action sensitivity for the full model, action invariance for the ablation/LSTM-P-v4, serialization, and measured RTX resource use.

**GO only if:** there is no future leakage; offline/live fixtures agree; desired/ready/pending remain distinct; directional toy graphs pass; the full model responds to proposed actions; the ablation and LSTM-P-v4 do not receive proposed-action information; and candidate model variants fit the 12 GB RTX budget with measured margin.

**STOP if:** schemas are ambiguous, end-to-end labels cannot be constructed reliably, graph direction is not provable, or resource use is unsafe.

### Phase 2 — small GCP readiness and boundary-profiling pilot (seed 301)

Run a short pilot designed to measure decision/submission-to-Ready distributions and test a small set of safe/unsafe allocation boundaries and isolated replica/placement deltas. Validate endpoint trace completeness, action isolation, clock alignment, missing/stale data, ready/pending transitions, and emergency-action tagging.

**GO only if:** readiness timing is measurable with defensible event definitions; end-to-end targets are complete enough; isolated action provenance is reliable; safe/unsafe boundary observations are distinguishable; and no prohibited seed/artifact source appears.

**STOP if:** readiness cannot be measured, action labels are contaminated, telemetry aggregation disagrees with serving, endpoint traces are incomplete, or the pilot produces unsafe behavior beyond preregistered bounds.

After seed 301—and before any additional profiling result is inspected—preregister:

- the maximum profiling-seed pool, limited to 301–305;
- whether seed 301 is eligible for fitting or must be recollected;
- complete-run assignment procedure for fitting, calibration, and holdout;
- reservation of independent calibration and holdout runs, with seeds 304 and 305 reserved by default unless the preregistered design justifies a different role assignment before those runs are observed;
- safety caps and abort rules;
- coverage bins and minimum counts for every service, safe/unsafe boundary, action delta, placement/cross-cluster state, endpoint, and approved horizon;
- a coverage-based stopping rule.

### Phase 3 — coverage-based profiling

Collect one complete profiling run at a time, concentrating observations near safe/unsafe allocation boundaries while retaining enough stable operating data for calibration. Evaluate coverage after each eligible run according to the preregistered rule. Do not assume in advance that two fitting traces are sufficient and do not preauthorize fixed multi-hour runs.

Split only by complete runs. Calibration and holdout remain independent of fitting. Emergency/multi-service intervals are excluded from clean action labels.

**GO only if:** all preregistered service, boundary, action-delta, placement, endpoint, horizon, and label-quality coverage requirements are met and independent calibration/holdout runs remain available.

**STOP/design revision if:** the maximum 301–305 pool cannot meet coverage. Do not consume development or evaluation seeds to repair profiling coverage.

### Phase 4 — RTX training, calibration, holdout, and checkpoint lock

Train HeadLight-v2 full, HeadLight-v2 without action conditioning, and LSTM-P-v4 with initialization seeds 601–608 on the approved fitting runs. Fit calibration only on the independent calibration runs and assess checkpoint rules on the independent holdout runs.

Before training, preregister the model-family-specific offline checkpoint-selection rule, tie-breakers, initialization handling, quantile/calibration diagnostics, and minimum acceptability criteria. At the end of Phase 4, select and lock exactly one checkpoint and calibrator for each learned controller. Produce immutable bundle hashes.

**GO only if:** the three selected bundles pass causality, schema, calibration, holdout, stability, and RTX resource criteria; their provenance excludes development/evaluation/research-v3 evaluation data; and their hashes are locked.

**STOP if:** coverage is inadequate, calibration is unstable, the full model lacks action sensitivity, the ablation leaks action information, LSTM-P-v4 leaks graph/action inputs, or no checkpoint meets preregistered criteria.

No later phase may select, replace, fine-tune, recalibrate, or otherwise change these checkpoints.

### Phase 5 — shortened GCP integration smoke

Run shortened non-evaluation scenarios with the three locked learned bundles and Threshold plumbing. Verify end-to-end inference, latency, candidate logs, single-service predictive serialization, readiness handling, cooldowns, emergency override/OOD marking, placement actuation, trace replay, and rollback.

**GO only if:** deployed hashes match Phase 4, predictive actions are never batched across services, readiness is re-observed, emergency actions are isolated in logs, inference fits the control interval, and rollback works.

**STOP if:** any bundle changes, action isolation fails, serving aggregation diverges, or reactive safety cannot protect the system.

### Phase 6 — development-seed policy tuning only

Phase 6 may tune policy parameters but may not select or change model checkpoints or calibrators.

First preregister both grids:

- **Policy-v2 grid:** `lambda`, `gamma`, q90/capacity margins, predictive triggers, reactive guard thresholds, scale steps, placement constraints, healthy windows in `{3,4}`, and cooldown in `{60,75,90}` seconds.
- **Threshold grid:** end-to-end latency/SLA trigger, CPU/utilization trigger, scale-out and scale-in thresholds, healthy windows, cooldown, scale-out step, scale-in step, and emergency behavior. Its windows and cooldown search uses the same approved ranges where semantically applicable.

Use the same constrained development objective for every controller policy:

> Minimize pod-seconds and CPU-seconds subject to success ≥ 0.99 and end-to-end p95 ≤ 1 second.

Apply preregistered feasibility, aggregation, and tie-break rules. Then run the complete three-seed development matrix: 4 controllers × 3 workloads × 3 development seeds = 36 cells, using identical hashed offered-load traces within each workload-seed pair.

**GO only if:** one complete Policy-v2 configuration and one complete Threshold configuration—including triggers, windows, cooldown, scale steps, safety settings, and normalization—are selected and locked; all four controllers meet preregistered safety/readiness requirements; and model bundle hashes remain identical to Phase 4.

**STOP if:** any model change is proposed, results depend on unregistered grid expansion, trace parity fails, the constrained objective has no feasible policy under the preregistered handling rule, or repeated unsafe behavior occurs.

### Phase 7 — research-v4 freeze

Freeze code revision; protocol; all controller/model/workload/run configs; the three Phase 4 bundles and calibrators; the shared Policy-v2 settings; Threshold settings; readiness/horizon decision; feature/edge/target schemas; profiling dataset and split manifest; seed partitions; offered-load generator and 24 evaluation traces; statistical contract; environment; and validation reports.

**GO only if:** every hash resolves, v3 hashes remain unchanged, learned bundle hashes match Phase 4, policy hashes match Phase 6, the matrix expands to exactly 96 unique cells, every cell references the correct trace, and evaluation seeds have never appeared in a pre-freeze input.

**STOP if:** an artifact is mutable/missing, a checkpoint changed after Phase 4, a policy changed after Phase 6, a seed partition is violated, or v3 state changed.

### Phase 8 — final 96-cell evaluation

Execute only the frozen matrix. No tuning, checkpoint selection, calibration, trace regeneration, or protocol edits are permitted after any evaluation result is observed. Failed cells follow a preregistered operational rerun policy that cannot change offered load, controller configuration, or analysis inclusion rules.

**GO for analysis only if:** all cells are complete or accounted for under the frozen failure policy; planned and realized trace identities pass validation; controller/checkpoint/policy hashes match; and primary/secondary outcomes are complete.

**STOP/quarantine if:** trace parity fails, a hash differs, the wrong checkpoint/policy runs, an evaluation seed leaks into adaptation, or a run violates the frozen protocol.

## 7. Final statistical contract

### Primary objective

Minimize both pod-seconds and CPU-seconds subject to:

- request success rate ≥ 0.99; and
- end-to-end workload p95 latency ≤ 1 second.

The protocol must preregister how feasibility is evaluated across endpoints, workloads, and seeds; how two resource measures are ordered or reported if they disagree; and how infeasible controllers are ranked or left unranked.

### Secondary outcomes

- throughput;
- end-to-end p50 latency;
- end-to-end p99 latency;
- end-to-end SLA-violation rate;
- churn, including replica changes and placement movement;
- reactive-emergency count and duration;
- recovery time and readiness latency diagnostics.

### Pairing and reporting

- One identical, hashed request-level offered-load trace per workload-seed is reused across all four controllers.
- Planned hashes and realized sequence IDs are validated, not merely nominal workload parameters.
- Controller contrasts are paired by workload seed.
- Report per-controller mean, median, range, and descriptive 95% uncertainty intervals, plus paired-seed contrasts.
- The interval construction method is preregistered before evaluation.
- Do not make strong significance claims from eight seeds; intervals and contrasts are descriptive evidence.
- Training-initialization variability from seeds 601–608 is reported separately from final workload-seed variability from 501–508.
- Flash-crowd conclusions concern hybrid safety, recovery, and robustness, not expected forecasting superiority.

## 8. Profiling-to-training artifact handoff

The handoff is an immutable chain rather than a loose directory of traces:

1. Each profiling run emits raw telemetry, request/endpoint records, readiness events, action logs, infrastructure/config metadata, and hashes.
2. Data-quality validation produces a run-level accept/quarantine decision and machine-readable reasons.
3. The coverage report updates only from accepted runs and measures service, boundary, action-delta, placement, endpoint, and horizon-label support.
4. When the preregistered stopping rule passes, the split manifest assigns complete accepted runs to fitting, calibration, or holdout without overlap.
5. The dataset builder uses the canonical causal aggregator and label contract, emitting tensor shards plus schema, normalization, vocabulary, exclusion, and source hashes.
6. Training consumes only fitting artifacts; calibration consumes only calibration artifacts; checkpoint selection/acceptance consumes only the preregistered offline evidence, including independent holdout according to the locked rule.
7. Bundle creation embeds the dataset/split/code/config hashes and selected initialization/checkpoint record.
8. Phase 5 verifies that serving tensors constructed from a golden raw window equal offline tensors before any development tuning.

Any transformation change invalidates downstream dataset, calibrator, checkpoint, and bundle hashes and requires returning to the earliest affected pre-evaluation phase.

## 9. Expensive operations and authorization boundaries

These are planning estimates, not preauthorization:

| Operation | Cost driver | Scope/estimate |
|---|---|---|
| Phase 2 pilot | GCP cluster and load generation | One short seed-301 readiness/boundary pilot; duration determined by the pilot design |
| Phase 3 profiling | GCP cluster, request traces, boundary interventions | Sequential accepted runs from the preregistered 301–305 pool; stop on coverage, not elapsed hours or a preset run count |
| Phase 4 training | RTX GPU sweeps over three learned families and 8 initialization seeds | Potentially 24 primary initialization runs plus only preregistered architecture/training variants; actual epochs/runtime remain to be measured in Phase 1 |
| Calibration/holdout | RTX/CPU inference over independent complete runs | Three selected model families and any preregistered candidate checkpoints; cache immutable predictions where valid |
| Phase 5 integration smoke | GCP cluster | Shortened scenarios sufficient to exercise deployment, action, readiness, emergency, and rollback paths |
| Phase 6 development | GCP cluster | Policy-grid work plus a final 36-cell development matrix; use safe offline pruning only if preregistered |
| Phase 8 evaluation | GCP cluster | Exactly 96 final cells, plus only reruns allowed by the frozen operational-failure policy |

Wall-clock duration, cloud cost, number of training variants, model size, peak VRAM, and inference latency must be measured and budgeted at their gates. The plan does not authorize four three-hour profiling runs or any other fixed profiling volume.

## 10. Open decisions requiring measurement or preregistration

The following are deliberately not settled facts:

- decision-to-Ready event definition and distribution;
- rapid-ramp duration and forecast horizons, which remain provisional until readiness is measured;
- temporal lookback and lag/position representation;
- short/long slope windows and derivative smoothing;
- staleness thresholds and missing-data imputation semantics;
- profiling coverage bin definitions, minimum counts, safety caps, maximum run duration, seed-301 eligibility, and complete-run role assignment;
- temporal/graph layer order, hidden width/depth, attention/recurrent choice, edge encoder, parameter count, batch size, peak VRAM, and inference-latency target;
- target transforms, p95 predictive quantiles, loss weights, auxiliary service-local loss, endpoint pooling, and treatment of censored/low-count windows;
- calibration method, reliability metrics, and acceptance thresholds for demand quantiles and SLA probabilities;
- resource, SLA-risk, and churn normalization;
- `lambda`/`gamma`, predictive/reactive triggers, scale-out/scale-in steps, capacity margins, and placement candidate restrictions;
- full-model and ablation checkpoint selection criteria/tie-breakers;
- LSTM-P-v4 pooling/readout and checkpoint criteria;
- complete preregistered Threshold grid and tie-breakers;
- descriptive 95% uncertainty interval method;
- offered-load replay tolerances and invalid-run/rerun criteria;
- cloud/GPU time and monetary budget.

Each decision is resolved using only its authorized phase and seeds, recorded before the next phase, and included in the research-v4 freeze. Parameter count, VRAM, inference latency, loss weights, and calibration thresholds remain provisional engineering targets unless repository evidence and measurements justify freezing them.

## 11. Freeze requirements

The research-v4 freeze is valid only if it contains and hashes:

- research-v4 protocol and seed-role table;
- exactly four final controller definitions and three final workload definitions;
- exact 96-cell evaluation manifest;
- one selected checkpoint/calibrator bundle for each of HeadLight-v2 full, HeadLight-v2 without action conditioning, and LSTM-P-v4, all locked in Phase 4;
- one frozen Policy-v2 configuration and one frozen Threshold configuration, locked in Phase 6;
- measured readiness distribution and the resulting frozen horizons/workload timing;
- node, edge, candidate, target, action-log, and bundle schemas;
- profiling coverage rule/report, accepted complete runs, split manifest, and dataset hashes;
- offered-load generator and all workload-seed trace hashes;
- primary/secondary statistical contract and descriptive interval method;
- code, dependency/environment, cluster/workload, and analysis versions;
- compatibility report proving research-v3 hashes/artifacts are unchanged;
- validation output proving no forbidden seed use and no checkpoint/policy drift.

Evaluation orchestration must refuse to run if any freeze requirement is missing or mismatched.

## 12. Migration and rollback strategy

### Migration points

1. **Schema introduction:** add v2 schemas and version dispatch without changing v1. Roll back by disabling v2 construction/loading.
2. **Shadow telemetry:** construct v2 observations alongside v1 without actuating. Roll back to v1 collection and discard versioned v2 shadow artifacts.
3. **Offline model path:** train and validate v2 bundles without live control. Roll back by removing v2 bundle selection; v1 remains loadable.
4. **Integration smoke:** deploy v2 inference with explicit controller/version selection and a v1-compatible operational fallback. Roll back before or during smoke on schema, latency, or safety failure.
5. **Development tuning:** lock policy configurations only after bundle hashes are fixed. Roll back to Phase 5 or earlier when a gate fails; do not patch a bundle in place.
6. **Freeze:** write a new research-v4 freeze and artifact root. Never modify the research-v3 freeze.
7. **Evaluation:** after evaluation begins, rollback means abort/quarantine and follow the frozen failure policy—not tune or replace an artifact.

### Path and artifact isolation

- Research-v4 profiling, datasets, bundles, traces, configs, logs, results, and release artifacts use new versioned roots.
- Never write research-v4 artifacts under existing research-v3 result/release locations such as `results/calibration`, `results/socc26`, or `external/research-v3-release`.
- Existing v1 model/config names keep their meaning. V2/v4 names are explicit and cannot be selected by old defaults.
- Frozen bundle and policy hashes are checked at process startup and per run.
- Phase 4 bundle hashes must remain identical through Phases 5–8; Phase 6 may change only policy configuration before it is locked.
- Seed validation occurs at config validation, dataset build, training, freeze, orchestration, and artifact validation boundaries.

HeadLight-v1 can remain the operational rollback controller if required for system safety, but it is not substituted into the research-v4 primary comparison. Any final evaluation cell that does not run its frozen assigned controller is invalid or handled only under the preregistered failure policy.
