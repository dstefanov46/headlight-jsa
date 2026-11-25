# AI module interruption qualification

Operation: qualify
Executed: True
Qualification passed: False
Restoration confirmed: True
Exit code: 1

This qualification is separate from measured load experiments. A dry-run is not live recovery evidence.

## Checks

- eligibility: True
- baseline: True
- baseline-coverage: True
- fault-verified: True
- outage-coverage: True
- runtime-recovery: True
- recovered-coverage: False
- application-continuity: True

## Errors and recovery

- recovered-resource-coverage-failed

Expected AI absence during the verified outage is not zero resource usage.
See events.jsonl, coverage.jsonl, runtime.jsonl and phase-tagged raw evidence.
Old instance samples cannot establish replacement-instance coverage.
Normal termination attempts restoration. SIGKILL, host failure or API loss can require explicit recovery.
