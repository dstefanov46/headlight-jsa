# HeadLight-v2 Stage 5 offline smoke report

This dry-run smoke validates local correctness and compatibility. Its recorded
measurements are not measured research-v4 performance evidence; those claims
require completed runs under the approved protocol.

Development-only smoke gate run on 2026-09-07. This report records correctness,
compatibility, serialization, and local inference checks. Synthetic-training and
trace-replay measurements below are **not performance evidence** and must not be
used in research-v4 results.

## Gate result

**NO-GO for live profiling.** The CPU checks, exact bundle round trips, Policy-v2
invariants, and one complete non-actuating local replay passed. The complete hard
gate did not pass because no CUDA-enabled PyTorch runtime became available within
the bounded setup period, so GPU inference/VRAM could not be measured. In
addition, the controlled-replica-propagation controller suite requires a local
Kubernetes envtest control plane and is excluded by this no-Kubernetes campaign.
Most importantly, LSTM-P-v4 is not implemented: its proposed-action invariance,
approved telemetry/horizon contract, parameter count, and measured resource fit
were not tested. The broader Phase 1 gate in the implementation plan therefore
remains incomplete independently of the GPU and CRP limitations.

No GCP, Kubernetes cluster, profiling run, or paper experiment was started.

## Provenance and environment

| Item | Value |
| --- | --- |
| Exact commit | `27985c6e4dd224e7b5c01f8af54197f7afb69388` |
| Host OS | Linux 6.14.0-37-generic, x86_64 |
| CPU | AMD Ryzen 7 7435HS; 8 cores / 16 logical CPUs |
| Host memory at collection | 24,865,394,688 B total; 3,784,732,672 B available; swap 4,294,963,200 B total with 4,294,270,976 B used |
| GPU | NVIDIA GeForce RTX 4070 Laptop GPU; driver 580.173.02; 8,188 MiB total VRAM |
| Docker | 29.5.3, linux/amd64 |
| AI smoke image | `headlight-v2-offline-smoke:27985c6`, `sha256:9dcd7761252aa1769838c57f372372ed9c2148a9a0587d5966cbdbfdf55dd0ec` (1,563,279,892 B) |
| AI smoke runtime | Python 3.11.9; PyTorch 2.3.1+cpu; scikit-learn 1.4.2; `torch.cuda.is_available() == false` |

The installed GPU is 8 GiB, rather than the nominal 12 GiB RTX target stated in
the research plan. It is suitable only for a later GPU gate if a CUDA PyTorch
runtime is provisioned and the memory measurement is repeated.

## Commands and outcomes

The model and replay checks are preserved in
`experiments/scripts/smoke_headlight_v2_models.py` and
`experiments/scripts/smoke_policy_v2_replay.py`. The latter defaults to the
immutable repository fixture at
`experiments/sample_data/research_v4/local-controller-smoke-seed-11-request-events.csv`.
The fixture is byte-identical to the ignored local source trace and is pinned in
the driver by SHA-256. Both scripts write only JSON to stdout; model bundles use
temporary directories.

Commands executed, with working directories where material:

1. Environment inventory — exit 0.

   ```text
   git rev-parse HEAD
   lscpu
   free -b
   nvidia-smi --query-gpu=name,driver_version,memory.total,memory.used --format=csv,noheader
   docker version --format '{{.Server.Version}} {{.Server.Os}}/{{.Server.Arch}}'
   ```

2. Existing image CUDA capability — exit 0; reported PyTorch 2.12.1+cpu,
   `False`, and `None` for version, CUDA availability, and CUDA runtime.

   ```text
   docker run --rm --gpus all edgewise/fl-client-pytorch:latest python -c "import torch; print(torch.__version__); print(torch.cuda.is_available()); print(torch.version.cuda)"
   ```

3. CUDA PyTorch provisioning — exit 130 after the bounded no-progress interval;
   image unavailable.

   ```text
   docker pull pytorch/pytorch:2.3.1-cuda12.1-cudnn8-runtime
   ```

4. Affected AI image build — exit 0, run from
   `/home/dimi/headlight-jsa/ai-module`.

   ```text
   docker build -t headlight-v2-offline-smoke:27985c6 -f ai-module/Dockerfile .
   ```

5. Complete AI Python suite — exit 0; 61 passed.

   ```text
   docker run --rm -v /home/dimi/headlight-jsa:/workspace -w /workspace -e PYTHONPATH=/workspace/ai-module/ai-module headlight-v2-offline-smoke:27985c6 python -m unittest discover -s ai-module/tests -v
   ```

6. Experiment Python suite — exit 0; 94 passed and 2 skipped. These were test
   fixtures only; no paper experiment was run.

   ```text
   python3 -m unittest discover -s experiments/tests
   ```

7. Actions-handler Go unit packages — exit 0; `placements` passed and the root
   package contained no tests.

   ```text
   docker run --rm -v /home/dimi/headlight-jsa:/workspace -w /workspace/actions-handler golang:1.24 go test ./...
   ```

8. CRP source packages — exit 1. API and CMD compiled, but the controller suite
   requires missing `etcd`/envtest assets and failed before running any of its 14
   specs. It was not retried because provisioning those assets would start the
   local control plane prohibited by this campaign.

   ```text
   docker run --rm -v /home/dimi/headlight-jsa:/workspace -w /workspace/controlled-replica-propagation golang:1.23 go test -buildvcs=false ./api/... ./internal/... ./cmd/...
   ```

9. Preserved synthetic training, deterministic repeat, bundle round trips, CPU
   inference, and leakage guard — exit 0.

   ```text
   docker run --rm -v /home/dimi/headlight-jsa:/workspace:ro -w /workspace -e PYTHONPATH=/workspace/ai-module/ai-module headlight-v2-offline-smoke:27985c6 python experiments/scripts/smoke_headlight_v2_models.py --device cpu --epochs 3 --iterations 100
   ```

10. Preserved Policy-v2 shadow replay — exit 0; 72 strict records over four
    intervals, no actuation, fixture unchanged.

    ```text
    docker run --rm -v /home/dimi/headlight-jsa:/workspace:ro -w /workspace -e PYTHONPATH=/workspace/ai-module/ai-module headlight-v2-offline-smoke:27985c6 python experiments/scripts/smoke_policy_v2_replay.py --fixture experiments/sample_data/research_v4/local-controller-smoke-seed-11-request-events.csv --intervals 4
    ```

An initial all-AI-test attempt in `edgewise/fl-client-pytorch:latest` exited 1
solely because that pre-existing image lacked `scikit-learn` for
`test_model_entrypoints`; its other 58 tests passed. The affected repository
image supplied the declared dependency and the complete rerun passed.

```text
docker run --rm -v /home/dimi/headlight-jsa:/workspace -w /workspace -e PYTHONPATH=/workspace/ai-module/ai-module edgewise/fl-client-pytorch:latest python -m unittest discover -s ai-module/tests -v
```

## Synthetic training, serialization, and inference smoke

The synthetic fixture used only allowed development/profiling-style provenance:
fitting seeds 301–303, calibration seed 304, holdout seed 305, initialization
seed 601. A deliberate fitting seed 501 was rejected with
`v2 training metadata references evaluation seeds: [501]`.

| Variant | Parameters | 3-epoch CPU training time | Deterministic repeat | Quantile crossing | Bundle reload | CPU inference (mean / p50 / p95) |
| --- | ---: | ---: | --- | ---: | --- | --- |
| `headlight-v2` | 9,667 | 0.09356 s | Exact state equality | 0.0 | Exact tensor equality | 1.958 / 1.853 / 2.626 ms (100 iterations) |
| `headlight-v2-no-action` | 8,879 | 0.02463 s | Exact state equality | 0.0 | Exact tensor equality | 1.621 / 1.527 / 2.159 ms (100 iterations) |

All training losses and checked output tensors were finite. The process peak
resident memory reported by `getrusage` was 287,797,248 B. The model's static
training-memory estimator reported 268,979,848 B for full and 268,960,936 B for
the ablation at batch 4, lookback 8, candidate count 2. These are synthetic,
CPU-only engineering observations, not deployment capacity claims.

GPU inference and peak process VRAM are **not measured**. `nvidia-smi` reported
671 MiB device-wide use during final environment collection, but that is not a
smoke-process peak and is not reported as one.

### Bundle identities and component SHA-256 hashes

| Variant | Bundle ID | Checkpoint | Model config | Feature schema | Adjacency | Calibration |
| --- | --- | --- | --- | --- | --- | --- |
| Full | `5778ceca9462f36e14bb851288de655eab2afa921b9e0af3d6b7cf589389d0be` | `6af6cc2ad59167ca22fda57cfef6d0973b969a76024811854eb142184f9ed52a` | `35fad815e9bad700fd9d4366b5c70b56b5d4952e2dd14a5f7f640a59e430fdcc` | `103fee68b3a08d6494e55f5b8a3c2e9354a8c27f5acd83bf1f69108bb2686c67` | `0530e9da72ee4c5f4e3f4e80c4f5923572b6bccca37355cb5c2e5a3e7e75bd02` | `b5985153c3c4143858c0f97d44e5b9f5952477d5601476b65f9a7bdafc409bc6` |
| No action conditioning | `e1b7d514118978b0c024dd486139c14b1c418d922e1ec32e8f0171e18d548d9b` | `9ca6b7cc246b5455309b17f66a6d010d0692909137e37dc6b0ff7529cfc5f426` | `f235a5d0ac117fabd86524be52e0daac9ca03daf4b6a3b5aecd2f97a9d5810ff` | `103fee68b3a08d6494e55f5b8a3c2e9354a8c27f5acd83bf1f69108bb2686c67` | `0530e9da72ee4c5f4e3f4e80c4f5923572b6bccca37355cb5c2e5a3e7e75bd02` | `b5985153c3c4143858c0f97d44e5b9f5952477d5601476b65f9a7bdafc409bc6` |

Bundles were written under temporary directories, hash-validated, reloaded into
new models, compared exactly, and deleted. No generated bundle or smoke artifact
was retained in the repository.

## Offline replay and artifact integrity

The frozen research-v3 seed-101 action log is empty (0 B), its request CSV has
only a 60 B header row, and its Prometheus payload is `{}` (3 B). It therefore
cannot provide a meaningful action or telemetry replay and was not interpreted,
modified, or replaced.

The available nonempty local controller-smoke pilot trace was copied byte for
byte into the reviewable repository fixture
`experiments/sample_data/research_v4/local-controller-smoke-seed-11-request-events.csv`.
Both source and fixture have SHA-256
`df7d8e517242fe4a95e4deadfe01cbb1440ad3b922f6841f74e432b274d443d2`.
The fixture contains 22 request rows. Four replay intervals produced 72 schema-validated
HeadLight-v2 full-controller shadow records across 18 services. The executor
reported 24 actionable decisions but did not call an actuator; every record was
marked `shadow_mode=true`. Its SHA-256 was unchanged before and after replay.

Frozen seed-101 input hashes were also unchanged:

- `controller_actions.jsonl`: `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`
- `request_events.csv`: `1f6d93c249735254234b772be099b544edf49b578d4ec2629ba9d625f04e530f`
- `prometheus_range_data.json`: `ca3d163bab055381827226140568f3bef7eaac187cebd76878e0b63e9e442356`

## Hard-gate checklist

| Required condition | Result | Evidence |
| --- | --- | --- |
| Relevant HeadLight Python tests pass | Pass | 61/61 in the affected AI image. |
| Research/experiment Python tests pass | Pass | 94 passed, 2 expected skips. |
| Go unit tests pass | Partial | Actions handler passed; CRP controller suite is envtest/Kubernetes-dependent and cannot run in this campaign. |
| Both bundle round trips exact within tolerance | Pass | Exact equality, not merely tolerance. |
| Policy invariants pass | Pass | Policy-v2 suite passed; shadow replay recorded decisions without actuation. |
| One complete offline replay succeeds | Pass, local trace | Four-interval read-only shadow replay succeeded. Frozen v3 seed-101 has no usable samples. |
| CPU inference smoke | Pass | Both variants benchmarked above. |
| GPU inference and VRAM smoke | Fail / unavailable | No CUDA PyTorch image completed provisioning; CPU image is intentionally CPU-only. |
| No train/evaluation leakage | Pass | Seed 501 rejected; permitted partitions accepted. |

### Phase 1 plan-gate audit

| Phase 1 condition | Result | Evidence or blocker |
| --- | --- | --- |
| No future/evaluation leakage | Pass for exercised contracts | Seed-partition guard rejected seed 501; causal-order and seed tests passed. |
| Offline/live v4 fixture parity | Unsatisfied | Existing aggregation tests passed, but no approved v4 live fixture exists to establish full v2 telemetry/label parity. |
| Desired, Ready, and pending remain distinct | Pass for unit fixtures | Observability and Policy-v2 tests passed. |
| Directional toy graph behavior | Pass | Caller-to-callee and callee-to-caller tests passed. |
| Full model responds to candidate action | Pass | The action-conditioned model test passed. |
| No-action model excludes candidate action | Pass | The registered ablation action-isolation test passed. |
| LSTM-P-v4 excludes candidate action | **Unsatisfied** | LSTM-P-v4 is not implemented or registered; no action-invariance test exists. Frozen research-v3 LSTM-P does not satisfy this requirement. |
| End-to-end v4 label construction | Unsatisfied | Synthetic target shapes and schema validation passed, but no approved v4 run establishes complete endpoint outcomes. |
| Candidate variants fit RTX budget with measured margin | **Unsatisfied** | Only small synthetic CPU configurations were measured. There is no LSTM-P-v4 measurement, no final-size model measurement, and no process peak-VRAM result. The available GPU has 8 GiB rather than 12 GiB. |

Because the Phase 1 requirements, GPU requirement, and all-test requirement are
not all satisfied, **do not authorize live profiling from this run**. A later
gate must implement and test LSTM-P-v4 action invariance and approved inputs,
establish v4 offline/live parity and label construction, measure final candidate
variants on an available RTX with safe VRAM margin, repeat GPU inference, and
either run the CRP suite in an explicitly authorized local envtest environment
or document its exclusion in a revised gate contract.
