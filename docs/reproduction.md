# Reproduction

## Verify the reported evaluation

From the repository root, run this Python standard-library command:

```bash
python experiments/validate_softwarex_evaluation.py --output results/controller-archive/validation.json
```

It verifies the exact 60-run matrix, each indexed artifact's SHA-256 and size,
selected summary status and identity, and metric values. Successful output has
`validation_status=validated`. Its twelve aggregates report the means and sample
standard deviations. The [archive](../results/controller-archive/README.md)
provides the complete run index.

## Configuration dry-run

```bash
make validate-config
make python-tests
make yaml-validate
make reproduction-dry-run
make docs-check
```

Dry-run records use `validation_status=dry-run`. They check configuration and
orchestration without starting Kubernetes workloads or producing measurements.

## Measured reproduction

### <span style="color: #0000FF">VM preflight and normal-operation capture</span>

<span style="color: #0000FF">Before starting new measured experiments on a prepared
Kind/Karmada VM, collect a readiness report from the repository root:</span>

```bash
bash experiments/scripts/preflight_headlight_v2_vm.sh --capture
# Optional overrides and a fresh, explicitly named destination:
bash experiments/scripts/preflight_headlight_v2_vm.sh --capture \
  --config /path/to/preflight.json --output results/preflight-capture/my-vm-check
```

<span style="color: #0000FF">Capture mode uses Python's standard library and
kubectl. Set HEADLIGHT_KUBECONFIG to use a specific kubeconfig. Otherwise it uses
the caller's normal kubectl configuration. HEADLIGHT_NAMESPACE defaults to
trainticket. The existing no-argument shell preflight and its environment
variables retain their previous behaviour. HEADLIGHT_PREFLIGHT_PROMETHEUS_URL
belongs to that legacy path. Capture mode discovers Prometheus Services or uses
the JSON overrides below. HEADLIGHT_PREFLIGHT_PYTHON can select a Python 3
executable for capture mode.</span>

<span style="color: #0000FF">The default destination is a unique directory under
results/preflight-capture. Existing destinations are refused. The default
observation window is 90 seconds, with member Deployment snapshots and gateway
login and route-list probes every 15 seconds. Target scrape intervals can extend
the window to at most five minutes. Discovery and bounded API calls add time.
The capture exercises normal operation. Fault injection, recovery experiments
and the measured flash-crowd pair are later phases.</span>

<span style="color: #0000FF">Optional JSON configuration can replace endpoint
discovery and select components whose names differ from the defaults. An
endpoint contains either context and url, or context, namespace, service and
numeric port. Service endpoints use temporary port-forwards bound to localhost.
Ambiguous Service or component discovery requires an explicit override. For
example:</span>

```json
{
  "duration_seconds": 90,
  "interval_seconds": 15,
  "namespace": "trainticket",
  "gateway": {
    "context": "cluster1",
    "namespace": "trainticket",
    "service": "trainticket-gateway",
    "port": 8080
  },
  "prometheus": [
    {"context": "karmada-host", "url": "http://127.0.0.1:19090"},
    {"context": "cluster2", "url": "http://127.0.0.1:29090"},
    {"context": "cluster3", "url": "http://127.0.0.1:39090"}
  ],
  "components": {
    "ai-module": {
      "context": "cluster3",
      "namespace": "trainticket",
      "labels": {"app": "ai-module-v2"},
      "container": "ai-module-v2"
    }
  }
}
```

<span style="color: #0000FF">Replace those URLs with endpoints already reachable
from the VM, or use Service endpoints to let capture mode start and clean up its
own forwards. Endpoint contexts identify the monitoring source. Component keys
are ai-module, actions-handler, crp, gateway, karmada-apiserver,
karmada-controller-manager, karmada-scheduler,
kube-controller-manager:cluster2 and kube-controller-manager:cluster3.
Selectors require context, namespace and nonempty labels. A container name is
optional. Overrides replace discovery for the selected role.</span>

<span style="color: #0000FF">Read report.md first, then summary.json for each
check, component instance and missing signal. Exit status 0 means all required
checks passed, 1 means readiness is incomplete, and 2 means arguments,
configuration or output selection are invalid. Reports and partial evidence are
retained after interruption. A destination collision leaves the existing files
untouched and cannot write a new report there.</span>

<span style="color: #0000FF">inventory.jsonl contains a safe projection of the
timestamped Kubernetes inventory. components.jsonl records pod/container images
and image IDs. deployments.jsonl records UID, generation, observed generation
and replica counts. requests.jsonl records HTTP status, application validation,
timestamps, latency and errors without tokens. prometheus.jsonl retains original
series labels, monitoring-source context and raw scrape timestamps.
provenance.json records Git state and frozen-input hashes. SHA256SUMS covers
every captured file except itself.</span>

<span style="color: #0000FF">CPU coverage uses container_cpu_usage_seconds_total
and memory coverage uses container_memory_working_set_bytes. Each running
container needs finite, fresh samples with at least three distinct scrape
timestamps spanning two scrape intervals. Zero CPU is valid. Prometheus queries
use raw range vectors so old source samples cannot acquire fresh query
timestamps. When target interval information is unavailable, observed samples
determine coverage in the default window. Pod, namespace and container labels
must join to inventory. Cluster labels or the member monitoring-source context
resolve otherwise ambiguous identities. Host or node totals cannot establish
component coverage.</span>

<span style="color: #0000FF">An absent or stopped Headlight deployment requires
deployment and recheck. Its CPU and memory cannot pass through another
component's samples. Missing monitoring is reported for the affected component
and signal so that monitoring can be provisioned as follow-up work. Verified
checkout files and exposed running bundle/policy declarations are recorded
separately. Unknown or mismatched declarations fail readiness. A matching
declaration does not prove the bytes mounted in a container or image
equivalence. The first invocation on the intended VM establishes actual
testbed readiness. Local fixtures verify the capture implementation:</span>

```bash
python -m unittest experiments.tests.test_preflight_capture
bash experiments/tests/test_preflight_capture_shell.sh
```

### <span style="color: #0000FF">Qualify AI module interruption and recovery</span>

<span style="color: #0000FF">After preflight passes, Stage 2 checks application
continuity and AI recovery when the AI Deployment is scaled to zero and its
original desired count is restored. The runner preserves its template, images,
policy and actuation settings. It uses the existing monitoring configuration.
This qualification is separate from a measured workload campaign.</span>

```bash
# Default: a plan only, with no Kubernetes or monitoring access.
bash experiments/scripts/qualify_ai_module_recovery.sh \
  --config results/preflight-ai-restoration/proposed-capture-config.json

# On the intended experiment VM, run one live qualification.
export HEADLIGHT_KUBECONFIG=/path/to/the/repaired/headlight-testbed.config
bash experiments/scripts/qualify_ai_module_recovery.sh --execute \
  --config results/preflight-ai-restoration/proposed-capture-config.json \
  --output results/ai-module-recovery/my-first-live-qualification
```

<span style="color: #0000FF">Default target is cluster3/trainticket/ai-module-v2.
Options --context, --namespace and --deployment select another target, which
must agree with the AI component selected by preflight. Observation windows
default to 150 seconds and the confirmed outage to 90 seconds. Scrape intervals
can extend each observation/hold window to five minutes. Shutdown has a
120-second deadline. Readiness and fresh runtime records share a 300-second
recovery deadline. A final independent preflight adds another capture window.
Bounded discovery and API calls add time.</span>

<span style="color: #0000FF">The runner first requires a fresh passing preflight,
then captures a separate baseline window with instance-lifetime checks before
injecting the fault. This additional baseline window defaults to 150 seconds.
It rejects stopped, ambiguous or externally autoscaled AI targets and detected
active campaigns. It continues token-free application probes and member
Deployment observations during the interruption. Expected AI absence is marked
explicitly during the verified outage. It is never represented as zero CPU or
memory. Non-AI components still need resource coverage, and replacement AI pods
must supply their own fresh samples and ordered runtime-ready/decision records.
A ready pod alone does not establish runtime recovery.</span>

<span style="color: #0000FF">Each run writes to a fresh directory under
results/ai-module-recovery unless --output is supplied. Read summary.json and
report.md for separate continuity, fault, runtime and restoration outcomes.
operation, executed and qualification_passed distinguish a dry-run, live
qualification and explicit recovery. Exit 0 indicates a successful operation,
not necessarily a live qualification. Exit 1 indicates qualification failure
without an unresolved mutation. Exit 2 indicates invalid input or output
selection. Exit 3 requires operator attention because restoration is unconfirmed
or blocked. SHA256SUMS covers the run's files and nested preflight captures.</span>

<span style="color: #0000FF">The restoration journal is written before a scale
request. Ordinary interruption attempts restoration before owned port-forwards
are stopped. A changed Deployment UID, template or unexpected replica count
blocks a blind restoration. SIGKILL, host failure and API loss can prevent
automatic recovery. After inspecting the reported conflict and target state,
use the interrupted run's journal to attempt explicit recovery:</span>

```bash
# Review recovery without live access first.
bash experiments/scripts/qualify_ai_module_recovery.sh \
  --restore-from results/ai-module-recovery/INTERRUPTED-RUN

# Restore only the saved target's original desired count and verify readiness.
bash experiments/scripts/qualify_ai_module_recovery.sh --execute \
  --restore-from results/ai-module-recovery/INTERRUPTED-RUN
```

<span style="color: #0000FF">Explicit recovery writes a new receipt directory
linked to the source journal and preserves the original evidence. A successful
receipt confirms restoration, with qualification_passed=null. It does not turn
an interrupted qualification into a passed experiment. Never substitute a
recreated Deployment with the same name for the original UID. Recovery uses
the currently configured kubeconfig, so select the same repaired VM context
configuration before running it. HEADLIGHT_RECOVERY_PYTHON can select a Python 3
executable, falling back to HEADLIGHT_PREFLIGHT_PYTHON and then python3.</span>

```bash
python -m unittest experiments.tests.test_ai_module_recovery \
  experiments.tests.test_preflight_capture
bash experiments/tests/test_ai_module_recovery_shell.sh
```

### <span style="color: #0000FF">Inspect predictive readiness before measurement</span>

<span style="color: #0000FF">After restoring the existing testbed, inspect the running AI module without stopping it or submitting placements:</span>

```bash
export HEADLIGHT_KUBECONFIG="$PWD/.kube/headlight-testbed.config"
python3 experiments/scripts/predictive_readiness.py
```

<span style="color: #0000FF">This normally takes seconds, with bounded dependency calls. It writes report.md and summary.json under results/predictive-readiness/. Exit 0 means the snapshot passed, 1 means incomplete or failed evidence, and 2 means invalid arguments or an unusable output directory. Optional --output requires a new directory. --context, --namespace and --deployment select the target (the AI container must have the Deployment name). HEADLIGHT_KUBECONFIG and KUBECONFIG are supported.</span>

<span style="color: #0000FF">The latest decision must be from the current container lifetime, match its exposed bundle ID, and be no older than 60 seconds. Active scalable services need matching diagnostics from that interval, usable inference, and fresh predictive inputs. Masked inputs remain acceptable when the runtime considers prediction usable. Missing diagnostics fail explicitly rather than inferring freshness from a running pod. Fixed and absent services do not establish predictive operation. A scale action is not required.</span>

<span style="color: #0000FF">The dependency probes run inside the existing AI container using python3. They use its configured Prometheus and Actions Handler URLs, including explicit command arguments. Prometheus must answer a read-only time() query. The Actions Handler probe establishes TCP connectivity only, not endpoint identity, authentication or placement acceptance. The check requires get, pods/log and pods/exec access. It exports neither raw logs nor environment contents.</span>

<span style="color: #0000FF">Run against an already warmed AI instance. A new frozen model needs about six minutes of history. Idle application metrics may be missing without representative traffic, so a failed snapshot can reflect idle inputs rather than a broken deployment. Diagnostics printed just after a decision can also be temporarily incomplete: repeat the short check after the next interval. Inspect the report before starting measurement. This check neither generates traffic nor changes configuration, and does not establish forecast accuracy, successful actuation, or manuscript-wide acceptance.</span>

### <span style="color: #0000FF">Run the measured matrix</span>

Prepare the Kind/Karmada federation with Istio, Prometheus and Metrics Server.
Use the environment checklist in `experiments/config/softwarex_reproduction.yaml`,
the frozen HeadLight bundle and policy, Train Ticket advanced-ticket, the shared
gateway and recorded workload profiles. Run Headlight, HPA, KEDA and Threshold
for each workload and seed 101–105, retaining resolved configuration, images,
environment, request/telemetry traces, actions and measurement windows.

The configuration declares Ubuntu 24.04, 16 CPU cores and 48 GiB RAM as
prerequisites. These values are not an established minimum hardware requirement.
New measured runs require their own artifact validation and provenance.

The configuration dry-run is a staged demonstration, rather than a launcher for
the entire measured matrix. The release matrix is specified independently in
`experiments/config/softwarex_evaluation.json`. For prepared Linux testbeds,
the Headlight image helpers verify the frozen image inputs and prepare
and launch the seed-104/105 cells:

```bash
bash experiments/scripts/verify_and_build_headlight_v2_image.sh --verify-only
bash experiments/scripts/prepare_headlight_v2_seed104_105.sh results/new-v2-campaign
bash experiments/scripts/run_headlight_v2_seed104_105.sh results/new-v2-campaign
```

Run preparation only on the intended idle testbed. For other controller/seed
cells, use the selected index's recorded manifest, environment and image inputs,
and a fresh output directory. Preserve the emergency-disabled policy and
measurement timings recorded in the selected manifests.

<span style="color: #0000FF">For the remaining revision experiments, use the [VM campaign runbook](revision-vm-campaign.md). It documents the reduced matched pair, five CRP trials, one-command execution, evidence interpretation and guarded resume.</span>
