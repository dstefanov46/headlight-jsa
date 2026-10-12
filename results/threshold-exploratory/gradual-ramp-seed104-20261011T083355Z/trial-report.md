Completed one exploratory Threshold gradual-ramp trial, seed 104. Seed 105 and the full matched evaluation campaign were not launched.

The trial used the recorded seed 104 trace, the prepared immutable Threshold image, the unchanged Threshold policy, 480 seconds of warmup, and a full 1,200-second measurement with 15-second sampling. All 18 Karmada Deployment bindings and the initial placements on both members were verified ready before load.

Measurement recorded 6,368 requests, all HTTP 200, with p95 latency 172.99 ms and p99 251.30 ms. Eleven requests (0.173%) exceeded the 1,000 ms latency SLA. The complete bundle passed an independent final validation. Threshold made 12 successful service scale-ups and one service scale-down during measurement; no attempted actuation rows failed. These counts describe changed service decisions, rather than distinct HTTP batches. One ts-basic startup took about 108 seconds and then waited for its configured 160-second readiness delay; it became ready without intervention.

CPU telemetry was available for all 11 scalable services; finite p95 telemetry covered auth, route, station, ticketinfo, and travel. The six other services lacked p95 data, consistent with the historical baseline coverage. This affects the policy's ability to scale those services down and remains a limitation.

The controller is stopped with zero replicas and no remaining pods. The trial load Job and ConfigMap are removed. All 1,179 protected historical campaign, capacity-contract, and protocol files remain unchanged.

This result is explicitly exploratory and excluded from matched-comparison evidence. C=4 remains unqualified for the gateway protocol, and the historical gateway immutable image remains unverified. This trial does not resolve those gates. No capacity contract was created or revised. Before a defensible matched comparison, finish the separate gateway qualification and recover the historical gateway digest; if that digest cannot be recovered, qualify and pin a common environment and rerun HPA/KEDA with Threshold as a new matched cohort.

The exploratory runner and scope validation changes passed 327 repository tests before launch. See trial-report.json, quality-check-final.json, protected-artifacts-check-final.json, cleanup-check-final.json, and cell/seed-104/summaries/summary.csv for recorded evidence.
