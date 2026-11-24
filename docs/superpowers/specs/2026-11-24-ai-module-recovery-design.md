# Stage 2: AI module shutdown and recovery

Status: <span style="color: #0000FF">design approved by the user on 24 November
2026</span>. The user selected AI module interruption and approved
the seven main headings on 24 November 2026. Timing, command interface and
acceptance rules below are <span style="color: #0000FF">accepted design decisions.</span>

## 1. Objective and scope

Qualify application continuity and Headlight recovery when its AI Deployment is
deliberately stopped and then restored. Develop and test the runner locally.
Run the live qualification only after transferring the reviewed implementation
to the experiment VM.

The starting evidence is the [passing VM capture](../../../results/preflight-capture/20261124-host-monitoring-installed-150s/report.md)
and its [repair handoff](../../../results/preflight-ai-restoration/README.txt).
All 186 checks passed. The captured AI Deployment is `cluster3`, namespace
`trainticket`, name `ai-module-v2`, with one desired and ready replica. Its
actuation is enabled and reactive emergency is disabled. Preserve these settings.
Discover current identities at execution time rather than embedding captured UIDs
or VM IP addresses in the runner.

Success establishes continuity under the qualification's small probe traffic and
recovery of the same AI configuration. It does not establish autoscaling under
load, automatic failover to HPA, forecast quality, or flash-crowd performance.
There is no load-generator campaign, member outage, Karmada outage, model rebuild,
or change to policy, actuation, application placement or gateway configuration.

## 2. Fault method and alternatives

Use Deployment scaling: record the original positive replica count, set it to
zero, prove all selected AI pods have disappeared, hold the outage, then restore
the recorded count. Pod deletion alone is unsuitable because the Deployment can
immediately replace the pod. Network isolation would test a different fault and
require additional changes. Scaling supplies the bounded stop-and-restore
scenario selected by the user.

Add a shell entry point at `experiments/scripts/qualify_ai_module_recovery.sh`
and a standard-library Python runner at
`experiments/scripts/ai_module_recovery.py`. Reuse the preflight inventory,
endpoint discovery, probes and sample-assessment logic where practical. Keep
the existing preflight command and readiness semantics compatible.

Proposed command:

```bash
bash experiments/scripts/qualify_ai_module_recovery.sh \
  --execute \
  --config results/preflight-ai-restoration/proposed-capture-config.json
```

Without `--execute`, produce a dry-run plan without accessing Kubernetes,
starting forwards or mutating the VM. A dry-run is never reported as a passed
live qualification. `--config` accepts the existing preflight JSON configuration.
Default target is `cluster3/trainticket/ai-module-v2`. Optional target overrides
must agree with the AI component selected by preflight. Provide `--output DIR`,
`--outage-seconds`, and bounded shutdown/recovery timeout options. Refuse unknown
arguments, invalid settings and existing output directories before any mutation.

Default output is a unique directory under `results/ai-module-recovery/`.
Do not change deployment scripts or apply the archived VM repair patches as part
of qualification. Those patches contain VM-specific endpoint values.

## 3. Baseline and evidence capture

Obtain a fresh passing preflight using the supplied endpoint overrides. The
archived passing report is context, not permission to bypass current checks.
No fault is injected if current baseline readiness or monitoring coverage fails.

Record the target Deployment UID, generation, resource version, selector,
original desired replicas, container names, image IDs, exposed bundle/policy
identities, and a hash of its pod template. Preserve the template in memory only.
Record explicit actuation/emergency modes as booleans, with `unknown` causing
an eligibility failure. Do not export arbitrary environment variables, Secrets,
kubeconfig contents or complete pod templates.

Reject a missing, stopped, paused, terminating, unready or ambiguous target.
Reject an HPA or KEDA ScaledObject targeting the AI Deployment. If eligibility
cannot be inspected because of denied access, do not inject the fault. Ordinary
application autoscalers and existing Headlight actuation remain in their current
modes. Concurrent campaign activity is an eligibility failure when detected.
Use a cooperative lock per kubeconfig/context/namespace/Deployment to prevent
two instances of this qualification from running against the same target.

Use a 15-second observation cadence, inherited from the passing preflight
configuration when supplied. Proposed default baseline and recovered observation
windows are 150 seconds each. Use target scrape intervals to extend a window
when needed, with a five-minute maximum per observation window. If known
intervals cannot supply three scrapes within that maximum, fail eligibility
before mutation. With unknown intervals, judge actual raw samples.

During shutdown, outage, startup and recovered observation, continue gateway
login/route-list probes, member Deployment snapshots, AI pod observations and
monitoring observations. Record actual request and observation times, including
any missed cadence or API timeout. A mutation or Kubernetes wait must not block
the probe loop for its full timeout. Preserve CPU counters and memory working-set
gauges with original source timestamps, labels and monitoring context.

Record phase boundaries and each mutation attempt/result in `events.jsonl`.
Keep phase-specific inventory, requests, Deployments, Prometheus samples and
sanitized AI runtime evidence. Save original-instance and replacement-instance
identities separately. Capture Git state, configuration/helper hashes and frozen
input hashes, and write `summary.json`, `report.md`, provenance and `SHA256SUMS`.
Reports distinguish application continuity, fault verification, AI restoration,
AI runtime recovery and evidence completeness instead of collapsing them into
one ambiguous recovery result.

<span style="color: #0000FF">The three-scrape coverage gate applies independently
to baseline, confirmed outage and recovered windows. Shutdown and startup are
observed transitions, without their own three-scrape quota. For each required
non-AI instance observed in a gated window, assess samples within both that
window and that instance's known lifetime. A short-lived application instance
with too few samples makes evidence incomplete, even if the probes pass.
Do not substitute another instance's measurements. The intentionally absent AI
is excluded only during its verified outage and shutdown/startup transitions.
The recovered window begins only after all replacement AI instances satisfy
the runtime recovery checks.</span>

<span style="color: #0000FF">Track Deployment ownership, pod UID, container
identity and observed start/end times throughout the run. When a pod name is
reused, partition samples by provable instance lifetime and UID/container labels.
If attribution remains ambiguous, fail evidence completeness. The existing
preflight join must therefore be extended or supplemented for this runner,
rather than reused unchanged as proof across a restart.</span>

<span style="color: #0000FF">Proposed limits are 32 MiB per monitoring HTTP
response, 250,000 samples per phase, 8 MiB of log input per AI container instance,
and 256 MiB of normal raw evidence per invocation. Parse only identity and
runtime markers from logs, and persist sanitized fields rather than arbitrary
log text. Size-limit exhaustion or truncation that prevents any required check
fails completeness and initiates restoration. Bounded filtered evidence may
pass when all required instances, signals and runtime records remain covered.
Reserve a further 4 MiB for essential restoration records and final reporting
after the normal evidence budget is reached.</span>

## 4. AI shutdown and outage verification

Immediately before scaling, re-read the target and compare its UID, template
hash and original replica count. Use an optimistic concurrency precondition on
the mutation. A failed precondition triggers a bounded re-read and eligibility
check, not an unconditional overwrite.

Atomically persist a restoration journal before the first mutation attempt.
The journal includes the target, original replica count and configuration
fingerprint. Treat a timed-out mutation as possibly applied until a read proves
otherwise. The journal is never a container for credentials or raw environment.

Proposed shutdown timeout is 120 seconds. Fault onset is the first observation
that desired and actual replicas are zero and no matching AI pod remains,
including terminating pods. Record both scale-request time and confirmed onset.
If shutdown cannot be proved, skip the outage hold and attempt restoration.

Hold the confirmed outage for 90 seconds by default. Extend to three known
scrape intervals when necessary, up to five minutes. Count the hold from
confirmed fault onset, not from issuing the scale command. Verify zero replicas
and absence of AI pods throughout. Unexpected AI reappearance fails fault
verification and initiates restoration.

Missing AI CPU/memory series during confirmed absence are expected and recorded
as `expected-absent`, never zero and never healthy coverage. Old AI samples are
retained as historical evidence, not used to claim an active controller. Every
other required component must retain attributable resource coverage. Require
at least three distinct scrapes spanning two applicable intervals in each
eligible observation window, with the same finite/fresh rules as preflight.

Every gateway probe must have valid HTTP and application responses throughout
the run. A probe failure fails the continuity result, preserves evidence and
starts restoration early. No assertion is made that application replica counts
are frozen: already submitted actions and other existing controllers may still
take effect. Record those changes for interpretation.

## 5. Restoration and recovery verification

Restore only the original desired replica count on the same Deployment UID.
Do not reapply an old manifest or overwrite another actor's template changes.
Before restoration, confirm the template still matches the saved fingerprint
and that the current replica count is zero or already the original count. A
different UID, changed template, or unexpected positive replica count is a
conflict requiring explicit recovery instructions rather than a blind patch.

<span style="color: #0000FF">Apply restoration with atomic UID, resource-version
and current replica-count preconditions as well as the template comparison.
A resource-version conflict permits a bounded re-read and revalidation, not an
unconditional retry. A changed template or target UID blocks automatic and
explicit journal-driven restoration even if the Deployment is still at zero.
This deliberately prioritizes avoiding changes to another actor's configuration
and returns exit 3 with operator instructions. Do not claim that restoration
is guaranteed in the presence of concurrent configuration changes.</span>

Proposed recovery readiness timeout is 300 seconds from the restoration request.
Require observed generation to catch up and the original desired number of
replicas to be ready and available. Record the time these conditions are first
satisfied. A ready container alone does not establish runtime recovery.

Require runtime evidence from the new AI pod instance: a fresh
`HEADLIGHT_V2_RUNTIME_READY` record and at least one subsequent
`HEADLIGHT_V2_DECISION_INTERVAL` record. Check the exposed frozen identities,
image IDs, actuation/emergency modes and unchanged template. Accept a valid
decision that holds replicas unchanged. Do not require the AI to issue a scaling
action just to pass this qualification. Runtime failure or missing decision
evidence fails recovery even if pod readiness passes.

<span style="color: #0000FF">All readiness and runtime evidence must arrive
within the same 300-second recovery deadline, measured from the restoration
request. For an original count greater than one, every replacement AI container
instance must emit both records and retain the expected identities and modes.
Use Kubernetes log timestamps, current pod UID/container identity and record
ordering to date the ready marker, which has no embedded timestamp. The decision
marker must follow it and carry a finite timestamp consistent with the new
instance. Collect this evidence while waiting for readiness, so startup records
are not lost. Missing, truncated or unorderable records fail runtime recovery.</span>

Then collect the recovered observation window, including fresh attributable AI
CPU/memory samples from the replacement pod and successful probes. Finish with
a fresh passing preflight. Report request-to-ready and request-to-runtime
recovery times separately. Restoring the desired count successfully remains
reported separately if later runtime or evidence checks fail.

Overall live success requires passing eligibility/baseline, verified outage for
the requested hold, application continuity, evidence coverage for eligible
components, restoration, runtime recovery, and final preflight.

## 6. Failure handling and interruption recovery

Attempt restoration in `finally` after any possibly applied fault, including
HTTP/monitoring failures, exceptions, SIGINT, SIGTERM and SIGHUP. Once cleanup
starts, a repeated ordinary signal must not cancel the bounded restoration
attempt. Keep transport access and owned port-forwards alive until restoration
observations finish, then terminate only forwards owned by this invocation.
Use bounded calls and monotonic deadlines for control flow, with UTC timestamps
for evidence. Use the preflight call bounds unless stricter bounds are needed.

Do not promise automatic restoration after SIGKILL, a runner-machine failure or
loss of API connectivity. Persist the journal so a separate command can recover:

```bash
bash experiments/scripts/qualify_ai_module_recovery.sh \
  --restore-from /path/to/interrupted-output --execute
```

Explicit recovery checks the saved target UID and configuration fingerprint,
is idempotent if the original count is already restored, and writes a new
recovery receipt/output directory linked to the original journal hash. Preserve
the original evidence and its checksum manifest. Print the precise target,
original replica count and recovery command if automatic restoration cannot
complete. Do not remove a lock belonging to another active run. Stale locks
require a recorded ownership/liveness check before recovery can claim them.

Exit `0` means a passed live qualification, or a successfully generated dry-run
plan explicitly marked as non-live. Exit `1` means qualification/evidence
failure with restoration confirmed. Exit `2` means invalid arguments or
configuration before mutation. Exit `3` means restoration is unconfirmed or
blocked and operator action is required. The restoration status takes priority
over the original failure code. An explicit recovery operation reports its own
restoration outcome and never claims the interrupted qualification passed.

<span style="color: #0000FF">Clarification: exit 1 also covers eligibility or
baseline failures before any mutation, when restoration is not required.
A successful explicit recovery returns exit 0 with operation=restore,
executed=true, restoration_confirmed=true and qualification_passed=null.
Without --execute, --restore-from produces only a recovery dry-run, returns 0,
and records executed=false and qualification_passed=null. A qualification
dry-run similarly has qualification_passed=null. Automation must inspect the
operation and executed fields, not interpret exit 0 alone as live qualification
success. Recovery that restores replicas but cannot confirm readiness returns
exit 3 and retains the separate replica-restoration result.</span>

## 7. Local tests and VM acceptance

Use fixture-backed tests in `experiments/tests/test_ai_module_recovery.py`.
Cover baseline refusal, dry-run with no mutation, ambiguous selection, autoscaler
conflicts, failed shutdown, terminating pods, accurate phase timing, unrelated
probe/metric failures, expected AI absence, stale old-pod series, new-pod
recovery, missing runtime markers, configuration/UID conflicts and changed
replica ownership. Test every possibly applied mutation path for restoration.

Test interruption, a timed-out but applied scale command, persistent journals,
idempotent explicit recovery, output collisions, cooperative/stale locks,
bounded waits, partial reports, secret omission and owned-forward cleanup.
Add shell argument/exit-status regression checks and rerun existing preflight
fixtures. Use injected clocks/transports locally. The live Linux signal path
also needs VM acceptance because this development machine runs Windows.

Update the reproduction guide with dry-run, execute, report interpretation and
explicit recovery commands. Preserve the independent preflight interface. No
live fault is performed from the local development session.

After design approval, implementation and local review, commit/push the changes
for the VM to pull. Run a dry-run there, then one live qualification using the
passing monitoring configuration. Inspect all phase evidence and verify the
final AI state and checksums. Keep new evidence separate from the original
passing preflight and the measured controller archive. A local green fixture
suite is implementation evidence, not a claim of live recovery success.
