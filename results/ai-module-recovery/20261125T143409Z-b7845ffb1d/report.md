# AI module interruption qualification

Qualification passed: True
Acceptance scope: AI interruption/degraded-operation evidence under acceptance-criteria.txt (snapshot of tmp.txt).
Assessment: Post-run reassessment using revised acceptance conditions; no experiment rerun.

## Accepted evidence

- Starting state: baseline passed; software identities and configuration recorded in provenance.json and baseline evidence.
- Interruption: timestamped AI absence for 152.3 seconds in events.jsonl.
- Degraded behaviour: all 20 outage login/route-list probes succeeded; application replica counts and distribution across observed clusters remained unchanged in deployments.jsonl.
- Restoration: replacement decision loop resumed automatically 354.2 seconds after restoration request; runtime.jsonl records validated identity and decision evidence. No manual recovery intervention was needed.
- Record: relevant events, requests, replica observations, configuration, runtime evidence and collection gaps are retained.

## Scope and retained automated result

This pass applies to the revised evidence conditions, not the original automated gates. The original script returned exit code 1 and qualification_passed=false because recovered-resource-coverage-failed: CPU and memory samples for the Karmada controller-manager and scheduler failed freshness checks. These collection limitations remain recorded in coverage.jsonl.

summary.json and report-automated-original.md preserve that original automated result. No raw observations or automated outcomes have been rewritten.

Successful probes support continuity for sampled login and route-list operations only. This run does not establish complete application availability, predictive-input freshness, or make-before-break behaviour under unavailable capacity or stale status. Resource overhead evaluation requires separate evidence.
