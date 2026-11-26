# Remaining revision experiments on the VM

## What this batch completes

This implements the reduced minimum-evidence audit of 23 November in the manuscript reviewer status log. It adds one matched flash-crowd Headlight/HPA pair and five CRP transition trials. It does not repeat the existing 60-run matrix or the already accepted AI interruption experiment. The latter remains separately scoped evidence, with its original automated failure preserved.

| Work | Reviewer-response purpose | Retained evidence |
|---|---|---|
| One flash-crowd seed, Headlight then native HPA | Comments 1, 2, 5 and 9: matched resource measurement, settings and action coverage | Workload outcomes, component CPU and memory, raw source samples, effective settings, member Deployment observations and child controller/diagnostic artifacts |
| Normal CRP transition | Comment 3: control and validation of collection | Same transition and client stream as faults, availability and convergence |
| Synthetic stale status | Comment 3: behaviour with optimistic, inconsistent status | Verified status/member mismatch and subsequent behaviour. This is synthetic corruption/staleness, not a faithful natural-delay model |
| Insufficient destination capacity | Comment 3: stalled expansion | Unique namespace pod quota, observed admission denial, availability and recovery. Quota can affect other pod creation in the namespace |
| CRP controller restart | Comment 3: interruption during transition | Verified controller absence while expansion is outstanding, restart and convergence/stall |
| Member API partition | Comment 3: loss of reconciliation connectivity | Exact tagged host-node firewall rules, connectivity failure and restoration |

All CRP trials use the existing stateless `trainticket/ts-auth` workload, transition (5,5) to (2,8), final target 10 and `maxUnavailable=0`. The intermediate federated spec total of 13 is recorded separately. The trial isolates existing AI/handler/native replica writers and restores their original state. A trial that misses its injection window is incomplete, not a passed fault test.

This remains a local Kind/Karmada testbed study. It does not prove production availability, causal component contributions or multi-seed superiority. Historical unknown launch counts, tuning effort, image-to-source mappings and unresolved action outcomes are not manufactured by this batch. Forecast/action evidence is retained from the existing harness, but interpretation and manuscript integration follow VM execution.

## Before execution

Use the existing Linux VM and repository branch `codex/gnn-synthetic-training`. The reference VM has 16 CPUs and 48 GiB RAM. Use the existing virtual environment with PyYAML, NumPy and PyTorch installed. Host commands need Docker, Kind, kubectl, Bash and the existing testbed containers. The Karmada host container must have `iptables` and `curl` for the partition trial. Use root or working noninteractive sudo for startup. This is an experiment VM: do not run another campaign or controller writer concurrently.

The preparation stage starts existing nodes, refreshes kubeconfigs and Karmada endpoints, updates gateway NodePort targets, and refreshes the AI module's two dependency URLs. It preserves other settings and refuses conflicting CLI URL overrides. It does not rebuild or recreate clusters. Its gateway and AI snapshots are private. The legacy endpoint repair creates private kubeconfig backups under its own results directory: do not publish those backups.

A real matching shadow-smoke receipt for the frozen bundle must already exist. The launcher searches retained `results/headlight-v2-live/**/shadow-smoke.ok` files, or honours `HEADLIGHT_V2_SHADOW_EVIDENCE`. It never creates a passed receipt to bypass the existing runner's guard. Missing prerequisites are detected before lengthy capture. If no genuine receipt exists, establish one with the existing shadow-smoke workflow and inspect its results before running measurements. That workflow is a separate prerequisite, not a fabricated stage result.

```bash
cd /home/stefanovaleksandar130/headlight-jsa
git pull --ff-only origin codex/gnn-synthetic-training
export HEADLIGHT_KUBECONFIG="$PWD/.kube/headlight-testbed.config"
export KUBECONFIG="$HEADLIGHT_KUBECONFIG"

# If needed, select an actual previously passed canary receipt.
# export HEADLIGHT_V2_SHADOW_EVIDENCE=/absolute/path/to/shadow-smoke.ok
```

## Plan, then run the batch

Default invocation writes an offline plan and does not contact the testbed. A dry-run is not measured evidence. Use the same installed interpreter for every stage.

```bash
.venv/bin/python experiments/scripts/revision_campaign.py   --output results/revision-campaign/plan-01
```

Inspect `plan.json`. Execute all stages with one command in a persistent SSH terminal or a pre-existing tmux session:

```bash
.venv/bin/python experiments/scripts/revision_campaign.py --execute   --output results/revision-campaign/run-01
```

Directories must be new. No archived run is overwritten. The default seed is 101. `--seed` accepts the frozen evaluation seeds 101 through 105, but the reduced plan requires only one pair. `--config` selects the monitoring configuration, defaulting to the verified preflight restoration configuration. The pair is fixed to the existing `cluster3/trainticket/ai-module-v2` topology. `--fault-config` accepts CRP-specific overrides, which have a different schema from the monitoring configuration. `--skip-startup` is available only when the existing testbed is already prepared and the required current dependency environment is supplied.

The two configured workload windows total **56 minutes** (480 s warmup plus 1,200 s measurement per arm). Allow additional time for startup, reset, deployment readiness, cooldown, evidence collection and CRP trials. Each CRP transition has a bounded 300 s observation by default, plus baseline establishment and restoration. Fault-trial duration has not yet been measured on the VM. This is not a guaranteed one-hour campaign.

The predictive snapshot may report idle stale inputs without blocking the pair only when the instance, bundle and dependencies are verified and the reason is specifically an input gap. Model errors, missing diagnostics or identity changes block. Predictive observations during Headlight's actual measurement are also retained. No action is required merely to prove the controller loop runs.

## What to inspect when it finishes

Start with the batch `report.md` and `summary.json`.

- `plan.json`: exact stage commands, source configuration hashes and scope.
- `attempts.jsonl`: stage launches and terminal results, including failed attempts.
- `analysis.json` and `resource-comparison.csv`: component values and CRP outcomes. Missing coverage is not zero usage.
- `measured-pair/`: original per-arm bundles, effective configuration, child logs and `revision-observation/` evidence. The collector clips to the child's actual measurement window and retains original Prometheus timestamps. It reports missing component coverage, ambiguous instance joins and gaps.
- `crp-*/`: per-scenario reports, fault/restore timestamps, observations and journals. Client failures cover the observed phases stated by the child report. Time below target is a sampled estimate, not continuous proof.
- `SHA256SUMS`: hashes for retained files in this attempt. Previous reused attempts retain their own manifests.

Native `kube-controller-manager` and Karmada processes are shared. Their CPU/memory totals must not be described as costs caused solely by one controller. Components with insufficient lifetime coverage remain unknown. Extra fixed-rate login/route probes are applied to both arms and disclosed as observation traffic. Neither a matching trace nor a completed batch establishes perfect environmental equivalence.

Status `complete` means the declared technical collection gates completed. Poor latency, client errors, availability loss and bounded stalls are scientific outcomes to report. Status `incomplete` means a prerequisite, injection or evidence check failed. Status `restoration-unconfirmed` stops further mutation immediately. Exit codes are 0 for planned/complete, 1 for incomplete, 2 for invalid input/output, and 3 for unresolved restoration. The normal CRP control must have complete evidence before fault trials proceed. The existing measured runners deliberately leave their controllers stopped: a completed batch can leave ai-module-v2 at zero replicas and native HPA objects removed. CRP restoration returns to each trial's entry state, not the pre-campaign controller count. To resume ordinary AI operation afterwards, scale ai-module-v2 to one and wait for its rollout, then allow its model history to warm again.

## Debug and resume

Do not rerun all completed scientific cells after an ordinary collection failure. Fix the reported problem, preserve the attempt, and use a new output directory:

```bash
.venv/bin/python experiments/scripts/revision_campaign.py --execute   --resume-from results/revision-campaign/run-01   --output results/revision-campaign/run-02
```

Resume verifies manifests through the ancestry of reused attempts and the input hashes. It rechecks startup/preflight/current readiness, reuses completed scientific stages, and retries incomplete stages. Changed evidence or an unfinished live stage blocks reuse. Completed data retain their original code/configuration provenance.

If a CRP trial reports unconfirmed restoration, use its exact journal path and a **new** recovery output:

```bash
.venv/bin/python experiments/scripts/revision_crp_trials.py --execute   --restore-from results/revision-campaign/run-01/crp-partition/partition/journal.json   --output results/revision-recovery/recovery-01
```

Only after `restoration-summary.json` confirms complete restoration may you resume that campaign with:

```bash
.venv/bin/python experiments/scripts/revision_campaign.py --execute   --resume-from results/revision-campaign/run-01   --recovery-receipt results/revision-recovery/recovery-01/restoration-summary.json   --output results/revision-campaign/run-02
```

The receipt must identify the unresolved scenario's unchanged source journal. Original attempt files remain untouched. A controller-pair cleanup failure requires direct inspection of its stop logs, remaining AI/Locust pods and HPA objects; a CRP recovery receipt cannot clear that failure. Do not remove a safety lock or fault journal merely to make a rerun start.

When the reduced collection is complete, assess the evidence, retain failures/limitations, and update the manuscript and point-by-point response. Completion of the code or an offline dry-run is not a claim that the reviewer requests have been satisfied experimentally.

## Collected evidence, 25–26 November 2026

The workload jobs and all five CRP scenarios have executed. This is an execution
milestone, not a claim that the complete evaluation passed its collection gates.
Start analysis with `results/revision-campaign/completion-index-20261126.json`
and `results/revision-campaign/reconstruction-20261126/assessment.json`.

The committed archive `results/revision-evidence-20261126/evidence.tar.gz`
contains the selected original run directories, raw observations, diagnostics,
restoration receipts, and separate reconstruction outputs. Its `manifest.json`
records each archived file's path, size, and SHA-256. Verify `SHA256SUMS` from
that directory before extracting. To extract into a separate analysis directory:

```bash
mkdir -p /tmp/headlight-revision-analysis
tar -xzf results/revision-evidence-20261126/evidence.tar.gz \
  -C /tmp/headlight-revision-analysis
```

Selected CRP results, using sequential member observations (sub-interval dips
are unobserved):

| Scenario | Outcome | Minimum sampled available | Client failures |
|---|---|---:|---:|
| Normal | Converged | 10 | 0 / 324 |
| Synthetic stale status | Converged | 7 | 0 / 332 |
| Insufficient capacity | Converged | 10 | 0 / 428 |
| Controller restart, repaired gateway | Converged | 10 | 0 / 258 |
| Member API partition | Converged | 10 | 0 / 286 |

The stale-status trial is a synthetic optimistic write of aggregate replica,
ready, and available counts. The API write receipt verifies acceptance while
fresh member observations show fewer available replicas. Karmada had corrected
the status by the follow-up read; the event explicitly records
`persisted_until_verification=false`. This does not establish a sustained stale
status interval. The sampled availability drop to seven is a finding to report.
The capacity trial's original restoration timed out; a separate explicit recovery
receipt verifies restoration after repairing leftover binding dispatch suspension.
The first restart attempt on 26 November had a stale gateway address and failed
all probes from baseline; use attempt `02`, and retain attempt `01` as confounded.

Both 28-minute workload jobs completed. The pair's original automated receipt
still says `restoration-unconfirmed`: HPA removed the AI Deployment and the old
cleanup lookup treated absence as an error. A separate read-only cleanup recheck
passed; the historical receipt has not been rewritten.

Full overhead qualification remains incomplete. Member Prometheus retention was
only two hours, and historical raw member queries returned no data during the
26 November reconstruction. Host histories for both windows were recovered.
Archived member `query_range` output retains evaluated timestamps and aggregated
labels, so it must not be substituted for original per-instance source samples.
Headlight diagnostics contain 80 decision timestamps with the expected bundle;
six application services report `model_status=ok`, five report stale predictive
inputs, and seven are fixed services. This is not evidence that every service had
fresh predictive inputs or that forecasts were accurate.

No further workloads are scheduled. Before any future matched-pair rerun, repair
collection and retention, define defensible coverage criteria in advance, and
verify the collector with a short live check. Do not rerun the completed CRP
scenarios solely to remove an observed availability loss from the results.
