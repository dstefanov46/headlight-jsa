# Headlight v1 live recording qualification — 2026-10-10
Evidence note: Dry-run validation is not measured evidence; any measured results here apply only to the run and scope explicitly described.

Status: **in progress**. This report is updated after evidence collection.

## Scope

Qualify the additive diagnostic recorder on the actual VM/testbed using readiness seed 21000. No training, calibration, capacity replacement or evaluation campaign is authorized by this run. Original frozen model and policy remain the decision inputs. Readiness traces must not enter fitting, calibration, tuning or final evaluation.

The long phase is shadow mode: 780 seconds of C=4 flash-crowd traffic, with a 180-second outcome tail for forecasts assessed through second 600. A separate short active phase checks bounded request handling and replica enforcement. Sustained full-policy memory feasibility and active forecast-driven scaling remain outside the qualification claim.

The readiness harness uses the existing runner lifecycle with two explicit local exceptions: it disables the evaluation capacity-contract predicate for this readiness invocation, and retains warm application pods while cleaning qualification controller/load objects. It verifies baseline CRP placements before each phase. C=4 is an inherited load setting, not a newly qualified capacity. These exceptions do not modify the production runner or define an evaluation reset procedure.

## Infrastructure

The VM had rebooted and the volatile Docker testbed was absent. The previously authorized four-cluster testbed was rebuilt through `start_paper_testbed.sh`. Prior kubeconfigs/Karmada state were preserved privately before rebuilding.

All 18 advanced-ticket services became ready in cluster2 and cluster3. All 12 distinct application/database image IDs matched the retained October 9 smoke snapshot. All 18 CRPs started at one replica per member cluster. The gateway smoke passed auth, route and travel traffic through both clusters: 159/94/65 workflow successes, split 80/79 auth, 47/47 route and 33/32 travel.

The instrumented image has Docker image ID `sha256:0f0c1c223878ae32420225883d2af88ba4f51d3380d37c59682c4bba53ad8203`. Frozen bundle validation passed inside that image. Live diagnostic source hashes match the working implementation.

Docker still stores its data on `/tmp/headlight-docker`, a 24 GiB RAM-backed filesystem; root disk has approximately 5 GiB available. An external five-second sampler stops designated testbed containers on available memory below 8 GiB or `/tmp` free space below 2 GiB. This abort guard changes no controller policy or capacity; an abort invalidates operational qualification.

## Evidence and pending checks

Evidence directory: `results/headlight-v1-revised/live-qualification-20261010T0020Z/`.

- Infrastructure and image validation: passed.
- Shadow recording and exact future joins: **passed**. The 780-second workload produced 2,540 successful requests and 54 complete observation/decision/actuation intervals (162 records in the host copy, with no diagnostic errors). The analysis produced 2,790 forecast rows; partial and unavailable service labels are retained rather than imputed.
- Bounded active phase: **completed but technically invalid for forecast qualification**. Its 120-second window produced 10 complete intervals (30 records) and no recorder errors, but v1 needs 24 samples (six minutes) before model-forward timing is available. No active forecast-driven action was therefore claimed. CRPs remained at their one-plus-one baseline.
- Captured-input replay under 512 MiB/0.5 CPU: **passed**. Recording off/on had exact prediction, proposal, tensor, batch and action parity on all 54 captured intervals; live-decision parity also passed. The recorder did not disable itself. Replay timing was approximately 100–109 ms median and 199–200 ms p95 with recording enabled, versus approximately 100–183 ms median and 203–248 ms p95 in the alternating disabled cases. These are container-limited replay measurements, not a live API latency claim.
- Host guard and frozen artifacts: **passed**. No guard abort, OOM event or controller restart occurred; available memory stayed above approximately 9 GiB during the run and `/tmp` stayed above approximately 3.9 GiB. The research-v3 freeze check remained valid. Final CRP targets were restored to one replica per member cluster.

Offline evidence is in [the recording verification report](headlight-v1-recording-verification-20261010.md); the live evidence is retained under the evidence directory above.

## Qualification conclusion

The additive recorder is live-qualified for shadow/development evidence collection on this testbed. Its records include endpoint-labelled telemetry, masks and ages, model input tensors, forecasts, sizing diagnostics, proposals, request outcomes and later observed readiness. The replay establishes that recording does not change v1 decisions for identical captured inputs.

This run does not qualify sustained active forecast-driven scaling or capacity adequacy. The active phase was intentionally too short to fill history, and the long phase was shadow-only. A future active qualification must run at least 24 history samples plus the intended assessment window and 180-second outcome tail, with the unchanged policy and explicit memory stop gates. The existing frozen bundle, capacity values and policy remain unchanged; no recalibration or evaluation result was produced here.
