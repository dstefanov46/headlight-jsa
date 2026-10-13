# HeadLight-v2 shadow-testing retrospective (2026-09-26)
Evidence note: Dry-run validation is not measured evidence; any measured results here apply only to the run and scope explicitly described.

## Decision

The latest gateway shadow run is sufficient to stop repeating long shadow
runs. It established workload health, dual-cluster routing, controller safety,
and useful model decisions. It did not establish closed-loop actuation,
readiness, or scale-in, because shadow mode deliberately leaves every placement
unchanged.

The next engineering gate is one short, bounded actuation canary after rebuilding
and deploying the telemetry fixes described below. A further 28-minute shadow
replay is not required. The final research-v4 matrix remains gated separately by
a gateway capacity contract and a complete policy/protocol freeze.

## Evidence reconstructed from the retained runs

| Run | Retained evidence | What it established | What it did not establish |
|---|---:|---|---|
| Initial no-load shadow smoke | 1 decision interval, 18 service records | Correct bundle, shadow safety, no actuator call | Policy behavior under workload |
| First seed-101 workload shadow | Original JSONL no longer retained; review reported 112 intervals, 110 reactive recommendations, and 24 predictive scale-outs | Exposed stale-input and deterministic placement problems | Reproducible evidence; the missing source artifact is an evidence-retention defect |
| Route-aware seed-101 shadow | 113 intervals, 2,034 records, 83 reactive and 29 predictive changed recommendations | Reactive placement followed the observed hot/receiving cluster | 21/29 predictive scale-outs were off the cluster2-only request path |
| Gateway seed-101 C=4 shadow | 95 intervals, 1,710 records; 80 measurement intervals, 1,440 records | Healthy shared ingress, traffic on both clusters, safe shadow execution, and plausible decisions | Actual placement changes and their closed-loop effects |

The route-aware run is summarized in
`results/headlight-v2-live/route-aware-shadow-seed-101/review.md`. The gateway
run is in
`results/headlight-v2-live/gateway-shadow-seed-101-20260926/seed-101`.

During the gateway measurement window, Locust recorded 6,440/6,440 successful
requests, p95 144.741 ms, p99 230.178 ms, and no SLA violations. HAProxy logged
7,329 workload requests, split nearly evenly: auth 1,833/1,831, route
1,026/1,027, and travel 806/806 across cluster2/cluster3. Its other 337 records
were successful `/_health` requests and not workload traffic.

All 80 measurement decision intervals had `shadow_mode=true` and
`actuator_called=false`. There were 79 reactive CPU recommendations across 67
intervals and three predictive scale-outs; the 82 changed service records were
concentrated in `ts-auth` (66), `ts-travel` (6), `ts-route` (6), `ts-station`
(2), `ts-basic` (1), and `ts-ticketinfo` (1). Repetition is expected: a shadow
recommendation never changes the observed 1+1 placement, so the next interval
can recommend the same +1 again. Recommendation count is therefore not an
estimate of the number of actions a live controller would perform.

Request rate and p95 were present for all five traffic-bearing services on both
clusters in all 80 measurement frames. The 479 `predictive-input-stale` records
were predominantly inactive services for which this workload emitted no Istio
series. Those services held their current placement, which is the safe and
intended behavior. Their absence is not evidence of a Prometheus or Istio
outage.

## Actual defects

### CPU range was too close to the scrape interval

Both Prometheus instances scrape cAdvisor every 30 seconds. The v2 controller
sampled every 15 seconds and evaluated CPU with `rate(...[60s])`. Two scrape
periods leave no allowance for phase and jitter, so live 60-second queries
cyclically returned partial pod sets. In the gateway measurement window,
cluster2's active-service CPU series were present in only 41--46 of 80 raw
endpoint frames, even though retrospective queries recovered the series.

Read-only repeated probes showed that 60-second CPU queries varied from the full
18/19 series down to 1/4, while both 90- and 120-second queries returned exactly
18/19 on every probe. Ninety seconds is the smallest observed robust window.
The v2 collector now uses 90 seconds for CPU only; request and latency retain
their 60-second semantics, and the v1 collector retains its prior defaults.

### Zero successful errors were represented as missing

The previous error-rate expression divided a non-success numerator by total
requests. With no error series, Prometheus returned an empty vector rather than
zero. Consequently all 80 error-rate frames appeared missing despite 100%
request success. The revised v2 expression joins an observed zero onto services
that have request traffic but no error numerator. A read-only evaluation at a
retained run timestamp returned five finite, zero-valued error rates on each
cluster, while still leaving services with no traffic absent.

### Live scale-in required a metric that is never collected

The live adapter explicitly sets `queue_depth=None` and marks it missing, but
the policy previously required fresh queue depth along with CPU, p95, and error
rate before scale-in. Live v2 could therefore never pass its scale-in safety
check. Scale-in telemetry is now configurable and defaults to the three fields
the live adapter really observes: CPU utilization, p95 latency, and error rate.
Queue depth remains explicitly missing and can be required by an adapter that
has a real queue source; it is not fabricated as zero.

## Findings that should not block progression

- Missing request/latency for an inactive service is expected. Require these
  signals only for services/endpoints actually exercised by the workload.
- Prometheus and Istio do not need perfect per-service coverage in every frame.
  Bounded forward fill and explicit masks are part of the model contract.
- A high count of repeated shadow recommendations is not churn. No action was
  taken, so placement never changed and the same recommendation stayed eligible.
- `batch_successful=false` on a changed shadow recommendation means no batch was
  submitted; it is not an actuator failure.
- CPU utilization is usage divided by Kubernetes CPU requests, not limits. The
  current pods request only 70m total across application and sidecar. Values
  above 0.85 can therefore coexist with low latency and no failures. Whether
  0.85 is the best emergency threshold is a policy-freeze question, not an
  observability failure and must not be tuned on final evaluation results.
- The paper artifact validator is already pragmatic: outside smoke mode it
  requires request coverage and overall CPU, memory, and pod telemetry, with a
  75% sample-coverage floor. It does not invalidate a cell merely because an
  inactive service lacks an Istio series or because performance is poor.

## Minimum gate before a matrix

### Short actuation canary

Run one non-evaluation, bounded canary with the rebuilt v2 image and shared
gateway. It needs only enough warmup to fill the 24 x 15-second model window,
then enough measurement time to observe one action and the 60-second cooldown;
it does not need another paper-length shadow run. Pass only if:

1. the deployed runtime reports the intended image/code revision, bundle ID,
   policy identity, 90-second CPU window, and zero-error semantics;
2. active request and p95 signals are present on both clusters and CPU endpoint
   coverage no longer has the 60-second phase collapse;
3. one bounded recommendation is accepted by Actions Handler, appears in CRP,
   becomes Ready, and changes the gateway's ready-capacity weight;
4. traffic continues to reach both clusters, the run stays within safety caps,
   and reset/rollback restores the initial placement; and
5. action, readiness, routing, and rollback timestamps are retained.

Do not require zero inactive-service missingness, zero recommendations, or a
perfect metric in every 15-second frame.

### Research freeze before the final research-v4 matrix

The canary is enough for engineering qualification, but not by itself for the
final paper matrix. The following are still genuine research prerequisites:

1. Qualify and freeze a capacity contract for the gateway topology. The current
   gateway protocol says `exploratory-not-frozen-paper-matrix` and explicitly
   states that the prior research-v3 cells are not directly comparable.
2. Run every comparator through the same gateway, capacity, workload trace, and
   telemetry contract. The 43 valid historical research-v3 cells used the old
   ingress topology and cannot be mixed directly with gateway-v2 results.
3. Freeze the complete policy, not only its four objective weights. The current
   JSON omits safety thresholds, scale steps, healthy windows, cooldown, active
   telemetry fields, and CPU window, so the deployed behavior inherits code
   defaults. It also records synthetic development seeds 711--713 while the
   live loader identifies 401/403/407. That provenance mismatch must be resolved
   before assigning a paper identity.
4. Freeze and capture unique run IDs and actual capacity metadata. The runner
   now injects the resolved cell ID and seed, but the retained exploratory
   artifact predates that correction: it has a static shadow-smoke run ID and a
   manifest fallback capacity of 10 even though the effective test used C=4.

These are configuration/provenance tasks plus one live canary, not a demand for
perfect Prometheus or Istio behavior. If the intended outcome is only an
exploratory v2 addendum rather than the preregistered final research-v4 matrix,
the result can proceed after the canary provided it is labeled exploratory and
is not presented as directly comparable with research-v3.

## Verification of the correction

- Bundle archive SHA-256:
  `bf18f7a959a3f182cec1dd9892fca964c041442a210338109c60a642b926f635`.
- Extracted bundle ID:
  `c37050a44dd2fc876bf6523aaeabdd364af7608ffeee5e1586a6cb8bbaaaeb4a`.
- Focused regression suite: 41 tests passed.
- Full AI suite: 71 tests passed.
- Full experiment suite: 152 tests passed.
- `git diff --check`: passed.
- No controller image was rebuilt, no deployment was changed, and no workload or
  cluster resource was modified during this retrospective.
