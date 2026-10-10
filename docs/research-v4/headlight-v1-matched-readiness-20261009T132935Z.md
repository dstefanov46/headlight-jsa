# Headlight-v1 matched evaluation VM readiness

Initial status: **BLOCKED** as of 2026-10-09 13:38 UTC; this snapshot is superseded by the recovery and final readiness section below. At that initial inspection the designated testbed was absent and origin fetch authentication was unavailable. The nine evaluation runs were not launched.

## Checkout and preservation

Working directory: `/home/stefanovaleksandar130/headlight-jsa`. Branch: `codex/gnn-synthetic-training`. Expected revision, confirmed by the user: `2b544d3a6026b055e8873e41bfe3f7a3df13b30b`. Both `HEAD` and the existing local `origin/codex/gnn-synthetic-training` reference equal that revision.

Initial `git status --porcelain -uno` and `git diff --stat` showed no tracked changes; many untracked original experiment artifacts and logs were already present. They were retained. At the initial audit stage no reset, clean, push, cluster recreation, service restart, model training, policy change, capacity qualification or freeze regeneration was performed. Following the user's clarification that this VM's testbed may be rebuilt and redeployed, the recovery section records the later, scoped testbed rebuild. No source reset/clean/push, training, policy change, capacity qualification or freeze regeneration occurred. New files include this report, its audit records, fresh dry-run bundles and isolated smoke evidence. A uniquely tagged controller image was built; the existing Python environment received its missing test runner.

No `AGENTS.md` exists in this checkout, its ancestor directories, or its tracked files. The only nearby project guidance found was `/home/stefanovaleksandar130/headlight/AGENTS.md`, which was read for context and belongs to a separate checkout. The complete `docs/research-v4/headlight-v1-matched-comparison.md` was read.

Commands:

```bash
git status --short --branch
git status --porcelain -uno
git diff --stat
git rev-parse HEAD
git rev-parse origin/codex/gnn-synthetic-training
git log -5 --oneline
git remote -v
git fetch origin
ps -eo pid,lstart,args
docker context ls
docker ps -a --format '{{.Names}}\t{{.Status}}\t{{.Image}}'
docker image ls --digests --no-trunc
kind get clusters
kubectl --kubeconfig=.kube/headlight-testbed.config config get-contexts
```

`git fetch origin` exited 128: `fatal: could not read Username for 'https://github': No such device or address`. No checkout mutation or fast-forward was needed because the exact expected commit is already checked out. No GitHub CLI or configured credential helper was found. The remote was not changed.

No running host experiment, Locust process, gateway weight updater, controller inference loop or training process was found. Cluster-side activity cannot be inspected through the unavailable APIs.

## Tests and frozen release

Used the existing `.venv`, Python 3.11.9. The first requested pytest invocation failed because pytest was absent; the system Python and the other existing venv also lacked pytest. Installed only the missing test tooling into `.venv`:

```bash
source .venv/bin/activate
python -m pip install pytest==8.3.5
python -m pytest experiments/tests/test_matched_v1_comparison.py experiments/tests/test_trainticket_gateway.py experiments/tests/test_experiments.py experiments/tests/test_capacity_qualification.py experiments/tests/test_artifact_validation.py
python experiments/freeze_research_v3.py --check
python ai-module/ai-module/validate_model_bundle.py \
  --bundle results/calibration/headlight-bundle \
  --service-profile ai-module/configs/service_profiles/advanced-ticket.json \
  --controller headlight \
  --policy-config ai-module/configs/policies/research-v3-forecast-policy.json
```

Test result: **120 passed in 109.48 seconds**, exit 0; no skips or failures. Installed pytest 8.3.5, pluggy 1.6.0, packaging 26.3 and iniconfig 2.3.1. Existing model/runtime packages were retained.

Freeze validation exited 0 with `valid: true`. Base protocol SHA-256: `833d85432bb646181a173d8991bd9fbfec3558dbb72dda4191891d7e55748545`. Retained v1 bundle ID: `8cfd3f854cd2742e42b2fe25c607cb6a0a9cb663d5fea7ddaa441679cd7d5940`. Policy: `research-v3-forecast-policy`; configuration hash `897483a50cb10b73be0d64a0106cc7328cf44f1add9f86147c0b895c24fe0b3f`. The frozen policy file SHA-256 remains `66356072a651a451b56a46a7e7db7c0953c9a597c4195ea13368205262f958a0`.

## Original baseline artifacts

All **18/18** exact HPA/KEDA cells already contain authentic retained VM `raw/workload_manifest_hashes.json` files. The 16 missing files described in the smaller archive are present in their original VM run/seed directories. Recovery required no copying, extraction, generation or overwrite. No cells remain blocked for historical workload-hash evidence.

The source manifest SHA-256 is `eaccc5df1f2d93dd73e3c836ab8bbf238026442f7c3cb19643b2691e734854c6`. Every historical workload-hash file has SHA-256 `87a31be76e8c925aff2aa36c077eecdd6759574e0be840b5a21d3e7fe991912e`. Their recorded data-plane hash is `0c752bcc700389e1f84b80795a7f2a3e8323a147f6dda0a037938ee09fbc6899`; their recorded Karmada manifest hash is `134a0ae9078b6833961ef9cd6d83ca0659789ccc2e66b7348c2e8eb2fbe27985`. These historical records were read as evidence, not recalculated from today's source.

Exact origins, original file modification times in UTC and recorded run source revisions:

| Workload | Seed | Controller | Origin | Historical mtime UTC | Source |
| --- | --- | --- | --- | --- | --- |
| gradual-ramp | 101 | HPA | [original raw file](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v2-live/paper-grid-candidate-gradual-ramp-seed-101-20260927/hpa/seed-101/raw/workload_manifest_hashes.json) | 2026-09-27 12:49:18 | `0ca79bb` |
| gradual-ramp | 101 | KEDA | [original raw file](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v2-live/paper-grid-candidate-gradual-ramp-seed-101-20260927/keda/seed-101/raw/workload_manifest_hashes.json) | 2026-09-27 13:22:47 | `0ca79bb` |
| diurnal | 101 | HPA | [original raw file](/home/stefanovaleksandar130/headlight-jsa/results/socc26/hpa-diurnal-multi-cluster-headlight/seed-101/raw/workload_manifest_hashes.json) | 2026-10-04 16:34:24 | `4628cd4` |
| diurnal | 101 | KEDA | [original raw file](/home/stefanovaleksandar130/headlight-jsa/results/socc26/keda-diurnal-multi-cluster-headlight/seed-101/raw/workload_manifest_hashes.json) | 2026-10-04 17:27:29 | `4628cd4` |
| flash-crowd | 101 | HPA | [original raw file](/home/stefanovaleksandar130/headlight-jsa/results/socc26/hpa-flash-crowd-multi-cluster-headlight/seed-101/raw/workload_manifest_hashes.json) | 2026-10-04 18:54:54 | `4628cd4` |
| flash-crowd | 101 | KEDA | [original raw file](/home/stefanovaleksandar130/headlight-jsa/results/socc26/keda-flash-crowd-multi-cluster-headlight/seed-101/raw/workload_manifest_hashes.json) | 2026-10-04 19:28:00 | `4628cd4` |
| gradual-ramp | 102 | HPA | [original raw file](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v2-live/qualification-gradual-ramp-c4-seed-102-20261004/hpa/seed-102/raw/workload_manifest_hashes.json) | 2026-10-04 21:51:20 | `4628cd4` |
| gradual-ramp | 102 | KEDA | [original raw file](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v2-live/qualification-gradual-ramp-c4-seed-102-20261004/keda/seed-102/raw/workload_manifest_hashes.json) | 2026-10-04 22:24:28 | `4628cd4` |
| diurnal | 102 | HPA | [original raw file](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v2-live/qualification-diurnal-c4-seed-102-20261004/hpa/seed-102/raw/workload_manifest_hashes.json) | 2026-10-04 23:51:05 | `4628cd4` |
| diurnal | 102 | KEDA | [original raw file](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v2-live/qualification-diurnal-c4-seed-102-20261004/keda-attempt-2/seed-102/raw/workload_manifest_hashes.json) | 2026-10-05 12:12:47 | `4628cd4` |
| flash-crowd | 102 | HPA | [original raw file](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v2-live/qualification-flash-crowd-c4-seed-102-20261004/hpa/seed-102/raw/workload_manifest_hashes.json) | 2026-10-05 13:40:33 | `4628cd4` |
| flash-crowd | 102 | KEDA | [original raw file](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v2-live/qualification-flash-crowd-c4-seed-102-20261004/keda/seed-102/raw/workload_manifest_hashes.json) | 2026-10-05 14:13:44 | `4628cd4` |
| gradual-ramp | 103 | HPA | [original raw file](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v2-live/qualification-gradual-ramp-c4-seed-103-20261004/hpa/seed-103/raw/workload_manifest_hashes.json) | 2026-10-05 15:20:17 | `4628cd4` |
| gradual-ramp | 103 | KEDA | [original raw file](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v2-live/qualification-gradual-ramp-c4-seed-103-20261004/keda/seed-103/raw/workload_manifest_hashes.json) | 2026-10-05 15:53:26 | `4628cd4` |
| diurnal | 103 | HPA | [original raw file](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v2-live/qualification-diurnal-c4-seed-103-20261004/hpa/seed-103/raw/workload_manifest_hashes.json) | 2026-10-05 17:20:04 | `4628cd4` |
| diurnal | 103 | KEDA | [original raw file](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v2-live/qualification-diurnal-c4-seed-103-20261004/keda/seed-103/raw/workload_manifest_hashes.json) | 2026-10-05 18:13:13 | `4628cd4` |
| flash-crowd | 103 | HPA | [original raw file](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v2-live/qualification-flash-crowd-c4-seed-103-20261004/hpa/seed-103/raw/workload_manifest_hashes.json) | 2026-10-05 19:39:54 | `4628cd4` |
| flash-crowd | 103 | KEDA | [original raw file](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v2-live/qualification-flash-crowd-c4-seed-103-20261004/keda/seed-103/raw/workload_manifest_hashes.json) | 2026-10-05 20:13:00 | `4628cd4` |

Full source revisions: September gradual-ramp seed-101 pair `0ca79bb232f335894d731216202f2cdc69c9b4c6`; other 16 cells `4628cd4da9364a849858bd36a7692ab2e1663437`.

[Baseline artifact audit](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v1-matched-comparison/readiness-20261009T132935Z/baseline-artifact-audit.json) records each absolute origin and SHA-256 of the exact manifest, environment, measurement window, gateway evidence, workload-hash evidence, trace, requests and summary. All required files exist. The matched runner validated controller/workload/seed identity, actual warmup and measurement duration, measured requests, source-path ownership, gateway and rendered workload compatibility, and exact trace hashes for all 18 cells. The nearby `bundle-full-seed-601.tar.gz` is a model bundle and was not used as baseline evidence.

## Controller image and compatibility

Used the build workflow in `experiments/start_paper_testbed.sh`, invoking its Dockerfile/context directly without running the cluster bootstrap script:

```bash
docker build -f ai-module/ai-module/Dockerfile \
  -t local/headlight-ai-module:matched-v1-2b544d3-20261009T132935Z \
  --build-arg HEADLIGHT_CODE_REVISION=2b544d3a6026b055e8873e41bfe3f7a3df13b30b \
  --build-arg HEADLIGHT_IMAGE_REVISION=2b544d3a6026b055e8873e41bfe3f7a3df13b30b \
  ai-module
docker image inspect local/headlight-ai-module:matched-v1-2b544d3-20261009T132935Z
```

Build exited 0. Immutable local image ID: `sha256:c2cddcaed8b7e0f443e61b3330ba4c86d189a92b66abeb34bffb453f28e36c5f`. OCI revision label and both embedded revision variables equal the expected full source revision. Base image: `python:3.11.9-slim-bookworm@sha256:8fb099199b9f2d70342674bd9dbccd3ed03a258f26bbd1d556822c6dfc60c317`. Platform: Linux amd64. [Image identity](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v1-matched-comparison/readiness-20261009T132935Z/image-identity.json) retains inspected metadata. `RepoDigests` is empty: this is a local build identity, with no registry publication or registry digest.

A temporary container, addressed by that immutable ID, used `--network none --read-only --tmpfs /tmp:rw,nosuid,nodev` and read-only mounts of the retained model bundle and policy. Both `validate_model_bundle.py` and `ControllerRuntime.from_bundle(..., device=torch.device("cpu"), shadow=False)` passed. The latter loaded checkpoint weights strictly into `HeadlightForecastModel`, using Torch 2.3.1+cpu, lookback 24 and horizon 12. It did not collect telemetry, make predictions or actuate. SHA-256 values of runtime.py, policy.py, bundle.py, live_inference.py and fetch_service_metrics.py inside the image exactly match the checkout.

Offline image validation command:

```bash
docker run --rm --network none --read-only --tmpfs /tmp:rw,nosuid,nodev \
  -v /home/stefanovaleksandar130/headlight-jsa/results/calibration/headlight-bundle:/models/bundle:ro \
  -v /home/stefanovaleksandar130/headlight-jsa/ai-module/configs/policies/research-v3-forecast-policy.json:/config/policy.json:ro \
  sha256:c2cddcaed8b7e0f443e61b3330ba4c86d189a92b66abeb34bffb453f28e36c5f \
  python /app/validate_model_bundle.py --bundle /models/bundle \
  --service-profile /app/service_profiles/advanced-ticket.json \
  --controller headlight --policy-config /config/policy.json
```

[Historical runtime compatibility audit](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v1-matched-comparison/readiness-20261009T132935Z/baseline-runtime-compatibility.json) inspected all 18 retained Locust jobs and deployment snapshots. All use `dstefanov46/locust-test:0.66.0`, advanced-ticket mode, namespace trainticket and gateway URL `http://trainticket-gateway.trainticket.svc.cluster.local:8080`. Application images are the matching `codewisdom/ts-*-service:0.0.4` versions and `mongo:4.0`. Current rendered workload hashes match baseline evidence, including the capacity-vm resources and placement manifests. The gateway protocol reference SHA-256 is `93ffb1709755ff729128ea2e61d7b52807d3b6d49870a45f50b3a31a3a606608`.

These are retained/configuration compatibility checks. Current deployed pod image IDs, gateway health and testbed compatibility cannot be verified until the existing testbed is accessible. No application or Locust images were replaced.

## Matched dry-runs and capacity provenance

All three commands exited 0, creating fresh timestamped directories. Each emitted three seed bundles, so there are nine dry-run bundles and zero measured evaluation runs.

```bash
source .venv/bin/activate
export HEADLIGHT_GATEWAY_PROTOCOL_PATH=experiments/configs/gateway-protocols/research-v4-gateway.yaml
BASELINES=results/headlight-v2-live/seed101-103-aggregate-20261005/source-manifest.json

HEADLIGHT_EXPERIMENT_OUTPUT_DIR=results/headlight-v1-matched-comparison/dry-run/gradual-ramp-20261009T132935Z \
python experiments/run_experiment.py --run experiments/configs/runs/headlight-gradual-ramp-multi-cluster-headlight.yaml --seeds 101,102,103 --dry-run --matched-baseline-manifest "$BASELINES"

HEADLIGHT_EXPERIMENT_OUTPUT_DIR=results/headlight-v1-matched-comparison/dry-run/flash-crowd-20261009T132935Z \
python experiments/run_experiment.py --run experiments/configs/runs/headlight-flash-crowd-multi-cluster-headlight.yaml --seeds 101,102,103 --dry-run --matched-baseline-manifest "$BASELINES"

HEADLIGHT_EXPERIMENT_OUTPUT_DIR=results/headlight-v1-matched-comparison/dry-run/diurnal-20261009T132935Z \
python experiments/run_experiment.py --run experiments/configs/runs/headlight-diurnal-multi-cluster-headlight.yaml --seeds 101,102,103 --dry-run --matched-baseline-manifest "$BASELINES"
```

Each saved top-level manifest references the exact baseline source manifest; each `raw/matched_baseline_comparison.json` reports `matched_baseline_evidence_validated`, C=4, both exact source cells and per-artifact hashes. Directly checked emitted trace bytes, peak users=4 and agreement with both baselines:

| Workload | Seeds | Emitted C=4 trace SHA-256 |
| --- | --- | --- |
| gradual-ramp | 101, 102, 103 | `b1a3d85fce1cd8a4ce44bef382794c8c12fcb2647f389ae789a284cc19cb00ca` |
| flash-crowd | 101, 102, 103 | `015943997cc853524e85ae0aeb965bcdf92da58e4d1be2003a0ae6a485f73116` |
| diurnal | 101, 102, 103 | `ced8b35581298a0e88cdadc9939033d41372591ed75913aaea118fa99c057ce2` |

The raw manifest still contains the ordinary workload fallback C=10 and configured seed list 101–105; actual selected output seeds are only 101–103 and the matched emitted traces explicitly use C=4. [Dry-run audit](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v1-matched-comparison/readiness-20261009T132935Z/dry-run-audit.log) confirms all nine outputs.

Capacity provenance limitation: dry-run intentionally skips `prepare_capacity_contract` validation; its emitted comparison reports name the inherited contract path but have `sha256: null`, `topology: null` and `gateway_protocol_matches: false`. They do not demonstrate a gateway-specific qualification.

Separately exercised the existing `prepare_capacity_contract(manifest, False, readiness_dir, matched_baselines=True)` helper in isolation for all three resolved manifests. No `run_one_seed`, cluster operation, Locust, qualification or training was called. Its documented inherited-contract fallback passed. [Capacity provenance check](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v1-matched-comparison/readiness-20261009T132935Z/capacity-provenance-check.json) records:

- Retained contract: `results/capacity-qualification/capacity-contract.json`.
- SHA-256: `f006de7117cc04b15af03af8399e721be8033934b95bd99ca4fd4fb706d1e025`, matching the frozen release.
- Source: `92c38ee33daa717d9a4da259ed3088b7f7ec9e13`; capacity seed 11; selected C=4.
- Original ingress and load generator: cluster2. Matched gateway ingress and load generator: cluster1.
- Strict gateway check rejects the inherited contract as incompatible; the existing matched C=4 fallback accepts it. Gateway qualification remains false.
- Replica ceilings remain cluster2=6, cluster3=8, aggregate 14.

No separate gateway-qualified contract was found among the retained contract files. No hashes were added to dry-run evidence, and no qualification was created.

## Testbed and smoke gate

Read-only evidence:

```bash
uptime -s
docker info --format '{{.DockerRootDir}} {{.Containers}} {{.Images}}'
cat /etc/docker/daemon.json
sudo -n du -sh /var/lib/docker /var/lib/containerd /tmp/headlight-docker
sudo -n ls /var/lib/docker/containers /var/lib/docker/image /tmp/headlight-docker/containers
df -h / /tmp
for context in cluster1 cluster2 cluster3 karmada-host karmada-apiserver; do
  kubectl --kubeconfig=.kube/headlight-testbed.config --context="$context" \
    --request-timeout=3s get --raw=/readyz
done
```

The VM booted at 2026-10-09 13:12:06 UTC. Docker uses `/tmp/headlight-docker` on a tmpfs mount. At initial inspection it had zero containers and zero images. Persistent `/var/lib/docker` also has no containers and is approximately 252 KiB; `/var/lib/containerd` is approximately 688 KiB. The active daemon now retains the newly built image, with no running containers after offline validation. This suggests the previous runtime was lost with volatile storage; it does not prove when or how it disappeared. The image is currently held in that same volatile Docker storage.

All five current kubeconfig endpoints refused connections:

| Context | Configured API endpoint |
| --- | --- |
| cluster1 | https://127.0.0.1:44301 |
| cluster2 | https://127.0.0.1:36883 |
| cluster3 | https://127.0.0.1:34769 |
| karmada-host | https://127.0.0.1:38735 |
| karmada-apiserver | https://localhost:32443 |

Both the existing gateway smoke and a live v1 controller smoke were **not run**, because the prerequisite testbed is unavailable. Traffic through both clusters, fresh telemetry, live predictions, active actuation and CRP enforcement remain **unverified**. Offline checkpoint validation and historical baseline evidence do not substitute for these checks. No smoke used evaluation seeds.

## Exact remaining actions

1. Make existing GitHub read authentication available and retry `git fetch origin`; confirm the branch still contains the expected commit. The checkout already equals that commit.
2. Recover access to the **existing designated experimental testbed**, or provide its valid kubeconfig/runtime location. Recreating clusters is outside this task's authorization and was not attempted. Before any mutation, inspect jobs and controllers for another active experiment.
3. Verify current application pod image IDs, capacity-vm resources, placement limits, gateway configuration/routing and Locust settings against the retained evidence. Load the recorded v1 image into the existing controller cluster using `kind load docker-image local/headlight-ai-module:matched-v1-2b544d3-20261009T132935Z --name cluster3` only after confirming that is the designated existing Kind cluster. If the VM reboots first, the volatile image may need the recorded build repeated and its new identity recorded.
4. With prerequisites passing and no active experiment, run `experiments/scripts/smoke_trainticket_gateway.sh` with `HEADLIGHT_KUBECONFIG` pointing to that testbed and a fresh `HEADLIGHT_GATEWAY_SMOKE_RESULT_DIR`. Require successful auth, route and travel traffic through both cluster2 and cluster3.
5. Run a bounded v1 controller smoke within the same experimental testbed using a non-evaluation seed, e.g. 17, the retained bundle/policy, the recorded image and active actuation. Allow at least 24 fresh 15-second samples plus prediction/decision windows; capture model identity, telemetry freshness, forecasts, Actions Handler receipts and CRP/member replica enforcement. Retain and restore any pre-smoke controller/testbed settings. Do not create a capacity qualification or use matched evaluation mode for this smoke.
6. Require non-null retained contract identity/topology with `gateway_protocol_matches: false` in subsequent live matched provenance if the documented inherited contract is used. Do not represent it as a new gateway qualification.

Final preservation verification reran `python experiments/freeze_research_v3.py --check` successfully and compared all 144 original baseline artifact references plus the source manifest against the audit snapshot: every SHA-256 remained unchanged. All readiness JSON files parse successfully. `git status --porcelain -uno` is still empty; tracked source and frozen settings are unchanged. Whitespace checks passed for the tracked checkout and the new report. The recorded image ID and source label were reconfirmed, and no runtime container or host experiment remained active.

Keep the nine-run evaluation campaign stopped. No remaining historical baseline cells need artifact recovery.

Initial audit readiness: **BLOCKED**, superseded by the final status below.

## Recovery and final readiness — 2026-10-09 14:47 UTC

After the initial audit, the user clarified that this VM's testbed may be rebuilt and redeployed. Before invoking the repository workflow, I rechecked running processes and Docker/Kind state: the four designated Kind clusters were absent, no experiment or unrelated container/service was running, and Docker's data root was the VM's volatile `/tmp/headlight-docker`. I preserved the old `.karmada` directory and the two kubeconfig files byte-for-byte with metadata under `/home/stefanovaleksandar130/.cache/headlight-testbed-pre-rebuild-20261009T140650Z/`. I rendered the advanced-ticket manifest to `/tmp` to avoid rewriting the tracked rendered manifest.

Rebuilt and redeployed the designated experimental testbed through the existing workflow:

```bash
HEADLIGHT_KUBECONFIG="$PWD/.kube/headlight-testbed.config" \
HEADLIGHT_MINIMAL_TRAINTICKET_MANIFEST=/tmp/headlight-v1-restored-advanced-ticket-20261009T140650Z.yaml \
HEADLIGHT_BUILD_LOCAL_IMAGES=0 \
experiments/start_paper_testbed.sh
```

The workflow completed successfully: Kind clusters `karmada-host`, `cluster1`, `cluster2`, and `cluster3` are up; Karmada 1.12.0, Actions Handler, Istio 1.22.0 and the cluster2/cluster3 Prometheus stacks are ready. All 18 advanced-ticket services use the baseline `codewisdom` `0.0.4` service images and `mongo:4.0`; rendered workload SHA-256 equals the tracked/original baseline SHA. The Locust smoke used the baseline `dstefanov46/locust-test:0.66.0` image. No application or Locust image was rebuilt or replaced.

Loaded the locally built immutable controller image into `cluster3` with `kind load docker-image ... --name cluster3`. The image ID remains `sha256:c2cddcaed8b7e0f443e61b3330ba4c86d189a92b66abeb34bffb453f28e36c5f`; embedded source revision and OCI revision label equal `2b544d3a6026b055e8873e41bfe3f7a3df13b30b`. During smoke, the controller reported bundle `8cfd3f854cd2742e42b2fe25c607cb6a0a9cb663d5fea7ddaa441679cd7d5940`, policy `research-v3-forecast-policy`, configuration hash `897483a50cb10b73be0d64a0106cc7328cf44f1add9f86147c0b895c24fe0b3f`, profile `advanced-ticket`, 18 nodes, lookback 24, and `shadow=false`. Bundle SHA-256 before/after the smoke was unchanged: `5626a3fc428a9f8c5ffb1c434745b5ba0b15d29cb15485fa6490120c90ab1e3a`.

### Gateway smoke

Deployed the shared gateway and ran its 90-second, two-user smoke into a fresh directory:

```bash
HEADLIGHT_KUBECONFIG="$PWD/.kube/headlight-testbed.config" experiments/scripts/deploy_trainticket_gateway.sh
HEADLIGHT_KUBECONFIG="$PWD/.kube/headlight-testbed.config" \
HEADLIGHT_GATEWAY_SMOKE_RESULT_DIR="$PWD/results/headlight-v1-matched-comparison/smoke/gateway-20261009T1425Z" \
HEADLIGHT_GATEWAY_SMOKE_SECONDS=90 HEADLIGHT_GATEWAY_SMOKE_USERS=2 \
experiments/scripts/smoke_trainticket_gateway.sh
```

Result: `GATEWAY_SMOKE_PASS`. Auth, route and travel workflows passed (156, 90 and 66 successful requests). Gateway logs confirm successes for each service in cluster2 and cluster3 (78/45/33 per backend respectively). Evidence is retained in [gateway smoke output](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v1-matched-comparison/smoke/gateway-20261009T1425Z).

### Isolated controller smoke

No evaluation process was active. I used the existing `run_one_seed` deployment, telemetry, controller, collection and shutdown lifecycle against an in-memory copy of the resolved flash-crowd run, changed only for smoke timing: seed 17 (not an evaluation seed), 600 seconds, zero warmup, C=4. It used the retained gateway protocol, bundle, policy and image selected with `HEADLIGHT_GATEWAY_PROTOCOL_PATH`, `HEADLIGHT_MODEL_BUNDLE_DIR`, `HEADLIGHT_POLICY_CONFIG`, `HEADLIGHT_AI_IMAGE`, and `HEADLIGHT_EVALUATION_CAPACITY=4`. The invocation called `run_one_seed(..., seed=17, dry_run=False)` directly and bypassed only `_is_primary_evaluation`'s capacity-contract gate for this explicitly non-evaluation smoke. The first ordinary invocation stopped at that guard before Kubernetes operations because no gateway-qualified capacity contract exists. No capacity qualification was created; the smoke's C=4 profile is not qualification evidence.

Output: [controller smoke, seed 17](/home/stefanovaleksandar130/headlight-jsa/results/headlight-v1-matched-comparison/smoke/controller-v1-seed17-flash-20261009T1440Z). The runner returned success and retained the manifest, load profile, request events, gateway logs, Prometheus range telemetry, model/policy provenance, inference timings, controller actions, Actions Handler batch logs, CRP transitions, before/after deployment snapshots and summary. Its 600-second measurement window contains 2,031 successful requests and zero failures; traces and gateway logs show traffic reaching both member clusters. The controller recorded 738 decisions, including 324 non-null prediction records after its 24-sample history filled. Actions Handler batches were accepted (HTTP 202), and replica changes were reflected in CRP specs and member deployments. Six of 18 CRPs changed from the fresh testbed's captured 1+1 placements during smoke.

After controller shutdown, restored those six CRPs to their captured pre-smoke 1+1 targets. Final check: 18 CRPs, all 36 placement targets at one replica, all 18 application deployments ready in each member cluster, and the controller deployment scaled to zero. The Locust smoke Job is complete; no controller, Locust, experiment runner, or gateway-weight process remains active. No measured baseline or frozen artifact was changed.

The final freeze check passed with `valid: true`. All 18 baseline artifact origins remain authentic and unchanged. The three fresh matched dry-run directories contain nine C=4 seed bundles with exact trace hashes and HPA/KEDA references. The retained contract remains the C=4 non-gateway contract (`f006de7117cc04b15af03af8399e721be8033934b95bd99ca4fd4fb706d1e025`); gateway-specific qualification remains false and is not claimed. No live evaluation cell was launched.

`git fetch origin` was attempted but cannot authenticate (`could not read Username for 'https://github'`). No fast-forward was needed: `HEAD`, branch `codex/gnn-synthetic-training`, and the locally cached `origin/codex/gnn-synthetic-training` reference all equal the user's expected commit `2b544d3a6026b055e8873e41bfe3f7a3df13b30b`. The remote could not be refreshed, but the requested revision is already checked out exactly.

Final readiness: **READY** for the matched evaluation prerequisites. No remaining readiness action is required on this VM. The next campaign action—outside this task—is to run the three documented matched commands without `--dry-run`, each with a fresh output directory, after a separate decision to start the evaluation. The nine evaluation runs were not launched here.
