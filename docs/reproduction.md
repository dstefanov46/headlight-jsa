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
