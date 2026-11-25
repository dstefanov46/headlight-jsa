# Remaining manuscript revision experiments

## Scope and evidence

Implement the reduced minimum-evidence plan in the manuscript reviewer status log (23 November audit), not a new 60-run campaign. The later October review is the current basis. Keep existing 60-run results and accepted AI interruption evidence unchanged.

One matched flash-crowd seed (default 101) compares Headlight with native HPA using the frozen model/policy, the same workload trace, 480-second warmup, 1200-second measurement and 15-second sampling. Capture application and predeclared controller/control-plane CPU and memory, effective settings and member state. Preserve forecast/action evidence from the existing harness and mark unavailable lifecycle or calibration outcomes unknown rather than fabricate associations.

Run the same CRP placement transition (5,5) to (2,8), maxUnavailable=0, once in normal operation and each of four fault scenarios: stale status, insufficient destination capacity, controller restart, and member/control-plane partition. Record actual injection and restoration, member availability, client outcomes, convergence or observed stall. Synthetic injection mechanisms and collateral effects must be disclosed. These are local testbed observations, not general availability guarantees.

## Implementation tasks

1. Startup repair: start existing testbed, refresh NodePort addresses and AI dependencies, preserve settings and safe rollback evidence. No rebuilds or deletion.
2. Shared measured observer: source-timestamp CPU and working-set samples joined to observed pod/container lifetimes, deployment/config snapshots, explicit accounting boundaries and incomplete coverage. Use the workload measurement window, not setup time.
3. Matched-pair launcher: reuse frozen runners and seed/config checks, isolate outputs, journal before launch, collect terminal outcomes and cleanup evidence.
4. CRP trials: guarded snapshots and undo journal, verified injection, bounded observation and recovery, explicit restoration command. No following fault while cleanup is uncertain.
5. Batch orchestration: offline plan by default, explicit execute, sequential stages, per-attempt ledger, immutable resume evidence, consolidated report and checksums. Stop if restoration is unconfirmed.
6. Tests and runbook: fixture verification, dry-run checks, complete local checks and review. Document one batch command, expected evidence, limitations and VM debugging/resume.

## Acceptance and limitations

Technical acceptance concerns valid collection and verified cleanup. Client errors, guard failures, stalls and slow recovery remain scientific outcomes. A dry-run is implementation validation, not measured evidence. Missing monitoring, failed injection or missing observation is incomplete evidence. Keep every attempt, including failures. Never claim the original reviewer requests are fully closed merely because the batch exits zero. Manuscript integration and reviewer response happen after VM evidence is assessed.
