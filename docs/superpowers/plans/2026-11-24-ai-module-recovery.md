# AI Module Recovery Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a reversible AI Deployment stop/restore qualification with attributable evidence, explicit recovery and offline tests.

**Architecture:** Keep target identity, guarded mutation, locking and journaling separate from phase observation. A small orchestrator runs the baseline, shutdown, outage, startup, recovered window and final preflight. Reuse preflight primitives without changing its standalone readiness rules.

**Tech Stack:** Python standard library, Bash, kubectl, Prometheus HTTP API, unittest. Develop on Windows and perform live acceptance on the Linux VM.

Dry-run validation and fixture tests are separate from measured VM evidence.

**Spec:** [Approved design](../specs/2026-11-24-ai-module-recovery-design.md).

## Global constraints

- Default target: `cluster3/trainticket/ai-module-v2`. Discover the live UID and original positive desired count.
- Dry-run by default. Only `--execute` permits live access and mutations. Preserve policy, images, actuation and emergency modes.
- Default observation cadence: 15 seconds. Baseline/recovered windows: 150 seconds, with existing preflight configuration overrides accepted.
- Outage: 90 seconds from confirmed absence. Shutdown deadline: 120 seconds. Shared readiness/runtime recovery deadline: 300 seconds from restoration request.
- Observation windows extend for scrape coverage, up to 300 seconds. Three distinct source scrapes span at least two applicable intervals.
- Limits: 32 MiB per metric response, 250,000 samples per phase, 8 MiB of log input per AI container, 256 MiB raw output plus 4 MiB reserved for recovery/reporting.
- Journal before mutation. Atomic UID/resource-version/replica preconditions protect both scaling directions.
- Restore only the saved count, with unchanged Deployment UID and template. Conflicts require exit 3, not an unconditional patch.
- Exits: 0 successful operation, 1 qualification failure with no unresolved mutation, 2 invalid input, 3 unconfirmed restoration. Distinguish operation, executed, qualification_passed and restoration_confirmed.
- Preserve partial evidence and old captures. Export no credentials, complete templates, arbitrary environment or arbitrary runtime log text.
- Existing local edits to `results/README.md` and `scripts/check_docs.py` register the imported preflight archive. Preserve them and keep them separate from runner changes.

## Review focus

- Timed-out scale requests may have applied. Task 1 and Task 3 must prove journal-first restoration.
- A Deployment can change between inspection and patch. Task 1 tests optimistic concurrency in both directions.
- Same-name replacement pods and short-lived application pods must not borrow old measurements. Task 2 tests lifetime attribution and insufficient evidence.
- A second signal during cleanup must not leave a possibly modified target unresolved. Task 3 tests protected cleanup and exit-code priority.
- A recovery receipt must not invalidate the original capture's checksums or turn a successful dry-run into a live pass. Task 4 tests these contracts.

## File responsibilities

- `experiments/scripts/ai_module_recovery_state.py`: immutable target snapshots, fingerprints, scale guards, locks, durable restoration journal and safe mutation transport.
- `experiments/scripts/ai_module_recovery_observation.py`: phase observations, instance lifetimes, resource coverage, bounded runtime markers and evidence budgets.
- `experiments/scripts/ai_module_recovery.py`: CLI, qualification/recovery orchestration and final reports.
- `experiments/scripts/qualify_ai_module_recovery.sh`: argument and exit-status forwarding only.
- `experiments/tests/test_ai_module_recovery.py`: fixture-backed state, observation, orchestration and CLI tests. Keep fake transports/clocks here.
- `experiments/tests/test_ai_module_recovery_shell.sh`: executable shell contract regression.
- `docs/reproduction.md`: targeted usage and recovery instructions, with added prose marked blue.

## Task 1: Guarded target state and durable restoration

**Files:** Create `ai_module_recovery_state.py` and the state test cases in `test_ai_module_recovery.py`.

**Interfaces:** Produce `Target(context, namespace, deployment)`, `TargetSnapshot`, `SafetyError`, `snapshot_target(deployment: dict, pods: list[dict]) -> TargetSnapshot`, `guarded_scale(io, target, saved, desired: int) -> dict`, `write_journal(path: Path, payload: dict) -> None`, and a context-managed `TargetLock`. The transport supplies bounded `read_deployment`, `list_target_pods` and `patch_deployment` calls. `TargetSnapshot` includes UID, template SHA-256, original replicas, selector, generation, container/image identities and explicit actuation/emergency booleans. Serialized snapshots exclude templates and arbitrary environment.

- [x] Write failing tests for stopped/unready/paused targets, absent modes, unchanged snapshots, changed UID/template/count and concurrency conflicts. Pin the main guard assertions:

```python
self.assertEqual(saved.original_replicas, 1)
self.assertNotIn("private-token", json.dumps(saved.to_dict()))
with self.assertRaises(SafetyError):
    guarded_scale(io_with_changed_uid, target, saved, 0)
self.assertEqual(io_with_changed_uid.mutations, [])
```

- [x] Run `python -m unittest experiments.tests.test_ai_module_recovery.StateTests -v`. Expected: failure because target-state behavior is absent.
- [x] Implement canonical template hashing and snapshot extraction. Resolve known runtime mode sources conservatively. Compare complete template hashes in memory and send a Deployment JSON Patch containing UID, resource-version and replica-count tests before replacing only `/spec/replicas`. Re-read/revalidate conflicts within a bounded deadline.
- [x] Add failing tests for a timed-out but applied patch, journal persistence before patch dispatch, competing live locks, proven stale lock ownership, and recovery on another host being refused when ownership cannot be established. A read showing the original count at the same resource version after an uncertain request does not prove that a delayed scale-to-zero cannot still apply. Keep that outcome unresolved (exit 3) unless guarded state/version evidence establishes cancellation or completed restoration.
- [x] Implement atomic journal replacement with flush/fsync. Store lock owner host/boot/process identity and journal/run identity. Never reclaim an active or unverifiable lock. Explicit recovery may reclaim a proven dead owner matching the journal.
- [x] Run the StateTests command again. Expected: all pass, including refusal paths with zero mutations and idempotent restoration of an already restored count.
- [x] Commit the state module and its tests as `feat(recovery): guard target state and restoration`.

## Task 2: Phase observations and replacement-instance evidence

**Files:** Create `ai_module_recovery_observation.py`. Add `ObservationTests` to `test_ai_module_recovery.py`.

**Interfaces:** Consume Task 1 snapshots/target. Produce `Observer(io, config, output, target, saved)`, with `sample(phase: str) -> None`, `assess_window(phase, start, end, excluded_components=()) -> dict`, and `runtime_recovered(pods, restore_requested_at) -> bool`. Expose discovered scrape intervals and continuity/evidence status to the orchestrator. Consume `assess_samples`, safe inventory/probe conventions and endpoint transports from the existing preflight helper.

- [x] Write failing table-driven tests for raw source timestamp freshness, zero CPU, stale old-pod data, UID/name reuse, short-lived application instances, missing non-AI signals, and expected AI absence only in the approved phases. Assert an absent AI is `expected-absent` during confirmed outage and never receives numeric zero coverage.
- [x] Run `python -m unittest experiments.tests.test_ai_module_recovery.ObservationTests -v`. Expected: failure because observation behavior is absent.
- [x] Implement timestamped phase evidence and instance tracking. Join Kubernetes ownership/UID/container identity with raw Prometheus labels and lifetimes. Do not merge ambiguous old/new instance samples. Gate baseline, confirmed outage and recovered windows independently. Transition phases retain observations without separate three-scrape quotas.
- [x] Add failing runtime tests: new container with ordered ready/decision markers passes, old UID or pre-restoration logs fail, missing markers in any one replica fail, finite current timestamps are required, and a no-change decision is valid. Use Kubernetes log timestamps to date the ready marker.
- [x] Implement bounded log retrieval and whitelist parsed runtime fields. Check frozen IDs, image IDs and unchanged modes per replacement instance. Keep all runtime checks within the orchestrator's shared 300-second deadline.
- [x] Add budget tests at and beyond response/sample/log/raw-output limits. Confirm completeness fails when truncation removes required evidence and restoration records still fit the reserved budget. Implement counters before parsing/persisting oversized inputs.
- [x] Run ObservationTests and StateTests. Expected: all pass. Commit as `feat(recovery): capture phase and runtime evidence`.

## Task 3: Qualification state machine and protected cleanup

**Files:** Create `ai_module_recovery.py`. Add `QualificationTests` to `test_ai_module_recovery.py`.

**Interfaces:** Consume Task 1 state/lock/journal and Task 2 Observer. Produce `Options`, `run_qualification(options, io) -> int`, and `run_restore(options, io) -> int`. Inject wall/monotonic clocks and transports. Live transport adapts bounded kubectl/HTTP calls. Use a separate preflight transport lifecycle for baseline/final captures so their cleanup cannot terminate the active qualification's forwards.

- [x] Write the happy-path fixture before implementation. Assert baseline precedes mutation, zero pods precedes outage start, hold lasts at least 90 seconds, scale operations are `[0, original_count]`, replacement markers precede recovered-window start, final preflight passes, and qualification_passed is true only after all gates pass.
- [x] Run `python -m unittest experiments.tests.test_ai_module_recovery.QualificationTests -v`. Expected: failure because orchestration is absent.
- [x] Implement a single mutation owner and a bounded observation loop. Slow mutation/readiness waits must not monopolize gateway observation. Use a serialized mutation worker plus independently scheduled bounded observations or an equivalent architecture with the same observable contract. Keep journal state authoritative before dispatching a potentially applied patch.
- [x] Reject HPA/KEDA control of the target, ambiguous target selection and detected concurrent campaigns. Treat missing KEDA resource discovery differently from denied inspection. Abort failed eligibility/baseline without scaling.
- [x] Add failing cases for terminating pods, failed shutdown, unexpected AI reappearance, applied-but-timed-out scaling, probe failure, monitoring loss, UID/template conflicts, replica ownership changes, and recovery deadline exhaustion. Assert each possibly applied fault attempts guarded restoration and returns 3 if restoration cannot be confirmed.
- [x] Add interruption cases for exceptions and ordinary termination signals. Install a cleanup guard that prevents a repeated signal from cancelling bounded restoration. Wait for any mutation worker to reach a known outcome before final restoration resolution. Record unresolved work as exit 3, never a clean pass.
- [x] Implement explicit recovery: validate the source journal and ownership, restore idempotently, confirm readiness, and write a separate receipt linked to the source journal hash. Do not rewrite original evidence. Successful recovery sets operation=restore, executed=true, restoration_confirmed=true, qualification_passed=null.
- [x] Run QualificationTests plus prior task tests. Expected: all pass. Commit as `feat(recovery): qualify AI shutdown and restart`.

## Task 4: CLI, shell entry point and complete reports

**Files:** Extend `ai_module_recovery.py`. Create `qualify_ai_module_recovery.sh` and `test_ai_module_recovery_shell.sh`. Add `CommandTests` to `test_ai_module_recovery.py`.

**Interfaces:** Produce `main(argv=None) -> int`. Flags: `--execute`, `--config PATH`, `--output DIR`, `--context`, `--namespace`, `--deployment`, `--outage-seconds`, `--shutdown-timeout`, `--recovery-timeout`, `--restore-from DIR`. Reuse the existing preflight configuration schema. Distinguish CLI timing overrides from config defaults. Observation/hold durations are positive and at most 300 seconds, shutdown timeout at most 120, recovery timeout at most 300.

- [x] Write failing tests that default dry-run and recovery dry-run never invoke Kubernetes, HTTP, forwards or mutations. Assert operation/executed/qualification_passed fields distinguish dry-run, live qualification and explicit recovery even when all return 0.
- [x] Run `python -m unittest experiments.tests.test_ai_module_recovery.CommandTests -v`. Expected: missing CLI/report behavior fails.
- [x] Implement input validation before side effects and unique output selection. Preserve original files on collision. Produce summary/report/provenance, phase evidence and a recursive checksum manifest covering nested baseline/final reports. Record actual outcomes and partial evidence after every failure path.
- [x] Add report tests for eligibility exit 1 with no restoration needed, invalid input exit 2, and cleanup exit 3 taking priority. Verify all declared checksums and ensure secrets do not occur in persisted evidence. Recovery receipts preserve source capture checksums byte for byte.
- [x] Write and run the shell regression with a controlled Python executable. Test arguments containing spaces and exit codes 0/1/2/3. The shim must not require a real VM. Implement the shell wrapper with the repository's Python selection convention.
- [x] Run `python -m unittest experiments.tests.test_ai_module_recovery experiments.tests.test_preflight_capture -v`. Expected: all new cases and all 36 preflight regressions pass. Commit as `feat(recovery): expose dry-run and recovery CLI`.

## Task 5: Documentation, verification and VM handoff

**Files:** Modify `docs/reproduction.md` within the approved Stage 2 scope. Record verification in ignored execution scratch, without changing captured VM evidence.

- [x] Add dry-run, execute, report and explicit recovery commands. Explain original-state restoration, expected AI absence, concurrency conflicts, exit semantics, timing bounds and the SIGKILL/API-loss limitation. Mark added prose blue under the user's revision preference.
- [x] Run Python compilation, Bash syntax checks, `python scripts/check_docs.py`, and `git diff --check`. Expected: no errors.
- [x] Run both complete repository Python suites, capturing full logs. Expected: no new failures. On native Windows, separately identify existing Unix `fcntl` and legacy shell-fixture limitations by name, rather than claiming a green full suite. Validate the new shell regression through Git Bash when necessary.
- [x] Create a dry-run using the committed VM monitoring configuration. Expected: exit 0, executed=false, qualification_passed=null, and no live access.
- [x] Obtain one fresh read-only whole-change review against the approved design, focusing on the five risks above. Fix Important/Critical findings with reproducing tests, then rerun affected and complete checks. Preserve any unresolved VM-only acceptance requirements in the handoff.
- [x] Commit the guide as `docs(recovery): describe qualification and recovery`. Keep the earlier archive-index/checker fix in a separate commit if committing it in this execution.
- [ ] Report the reviewed commit(s) and commands for the VM. Push only within the user's authorized repository workflow. Do not run a live fault locally or claim VM acceptance. The VM pulls the changes, dry-runs, then performs one explicitly selected live qualification and verifies its resulting state/evidence.

## Execution handoff

<span style="color: #0000FF">Approved method:</span> native execution in this existing feature worktree, with
one fresh final reviewer. State and observation interfaces are closely coupled,
so per-task implementer handoffs would add substantial repeated context.

<span style="color: #0000FF">The user approved the design and implementation plan
on 24 November 2026. Implementation uses the selected AI module interruption.
The fresh Luna review found a worker/lock race, missing baseline lifetime gating,
and incomplete persisted runtime evidence. Each was fixed with a reproducing
test. A separate lifetime-aware baseline window preserves the existing
preflight interface and adds its configured observation duration to the run.</span>
