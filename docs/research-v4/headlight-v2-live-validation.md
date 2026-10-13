# HeadLight-v2 one-seed live validation
Evidence note: Dry-run validation is not measured evidence; any measured results here apply only to the run and scope explicitly described.

This is an exploratory validation slice, not an extension of the frozen research-v3 paper matrix. It keeps the v1 runtime unchanged and deploys HeadLight-v2 as `ai-module-v2` in shadow mode first.

## Frozen inputs

- Live seed: `101`.
- Bundle ID: `c37050a44dd2fc876bf6523aaeabdd364af7608ffeee5e1586a6cb8bbaaaeb4a`.
- Bundle archive SHA-256: `bf18f7a959a3f182cec1dd9892fca964c041442a210338109c60a642b926f635`.
- Policy SHA-256: `44f1eec3ea4d515e2f18ae91db8e839a095c41f8ce41afa9d5ba933ee096c07f`.
- Runtime lock: `experiments/configs/live-v2/runtime-lock.json`.

Seed 101 is shared by the existing Headlight, LSTM-P, and Threshold cells. For each of gradual ramp, flash crowd, and diurnal, the existing controllers' `load_profile.csv` files have identical SHA-256 hashes. The three live-v2 run configurations record those hashes.

## Local verification completed

`experiments/verify_headlight_v2_live_bundle.py` performs strict bundle loading, strict checkpoint loading, one full observation-window inference, Policy-v2 candidate scoring, and shadow-only execution. It emitted 18 service decisions and did not call the actuator. The local image `headlight-ai:v2-live` was also built from `ai-module/ai-module/Dockerfile`; its local image ID was `sha256:f0bf5485c825fb9980957d2c426a6054385edb5bb259ff7d3297012c84a0a249`.

The image ID is a local build result, not a publication digest. Push the image to a registry and deploy by immutable repository digest for a paper run.

## VM sequence

1. Pull the code commit.
2. Transfer `results/headlight-v2-live/bundle-full-seed-601.tar.gz` separately and verify its SHA-256 before extracting it. Do not commit the binary bundle.
3. Build or pull the v2 image and set `HEADLIGHT_V2_IMAGE`.
4. Set `HEADLIGHT_PREFLIGHT_PROMETHEUS_URL` to a VM-reachable Prometheus endpoint. Set `HEADLIGHT_CONTROLLER_PROMETHEUS_URL` to two comma-separated Prometheus URLs reachable from the controller pod, and set `HEADLIGHT_V2_PROMETHEUS_CLUSTERS=cluster2,cluster3` in the corresponding URL order. Each profile cluster must appear exactly once. These settings are separate because a VM port-forward URL such as `http://127.0.0.1:9090` is not reachable as localhost from the pod. The single in-cluster URL in the deployment template is insufficient for the two-cluster v2 runtime; startup rejects a missing or incomplete mapping before loading the model or reporting readiness.
5. Run `experiments/scripts/preflight_headlight_v2_vm.sh`. This verifies TrainTicket readiness on cluster2/cluster3, both Karmada APIs, member registration, the CRP CRD/controller, Actions Handler, Prometheus data, and writable result capture.
6. Run `experiments/scripts/smoke_headlight_v2_shadow.sh`. It waits for a full 24-sample window, requires `shadow_mode=true` and `actuator_called=false`, then captures controller logs, decisions, Actions Handler logs, a CRP snapshot, and checksums.
7. Review the captured decisions before considering actuation. The live runner refuses to proceed unless `shadow-smoke.ok` contains the matching bundle ID. Run one workload at a time with `experiments/run_headlight_v2_live.py --run <config>`; its guarded setup adds `--enable-actuation` only after that evidence check.

The executable run configs are:

- `experiments/configs/live-v2/headlight-v2-gradual-ramp-seed-101.yaml`
- `experiments/configs/live-v2/headlight-v2-flash-crowd-seed-101.yaml`
- `experiments/configs/live-v2/headlight-v2-diurnal-seed-101.yaml`

The live adapter currently derives dynamic node telemetry from Prometheus and uses the frozen adjacency plus node-derived latency/error values for edge tensors. The shadow smoke is therefore also a domain-shift check. If missing/stale telemetry is substantial or the decision distribution is implausible, stop and recalibrate from live profiling rather than enabling actuation.
