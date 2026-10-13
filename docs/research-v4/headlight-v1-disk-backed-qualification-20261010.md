# Headlight v1 disk-backed qualification rerun — 2026-10-10
Evidence note: Dry-run validation is not measured evidence; any measured results here apply only to the run and scope explicitly described.

## Outcome

The rebuilt testbed completed the bounded active Headlight v1 recorder qualification on seed 21000. The run is technically valid as a development/readiness run. It is not a calibration or evaluation run, and it does not validate a revised capacity estimate or forecast policy.

The virtual machine reboot had left Docker empty and configured with `/tmp/headlight-docker` as its data root. `/tmp` is a 24 GiB tmpfs. Docker was moved to `/var/lib/docker` on the expanded ext4 root disk before rebuilding; the qualification therefore used persistent disk-backed Docker storage. At completion, `/` had about 48.7 GiB available and `/tmp` had about 23.5 GiB available.

## Rebuild and readiness

The four Kind clusters and Karmada testbed were rebuilt, with the v1 runtime image rebuilt from the unchanged checkout. The frozen model bundle, research-v3 policy, and profile hashes matched the prior run. The MongoDB workload used the existing `pod-emptydir-v1` configuration. Prometheus was ready in both workload clusters. A 60-second gateway smoke run completed without errors.

The qualification used the same frozen v1 bundle and active C=4 flash-crowd readiness load. It included a six-minute history fill and 780 seconds of active traffic. Although the run plan specified a 180-second forecast horizon and outcome tail, the runner stopped the controller at workload completion and then applied only the ordinary 60-second cooldown. Therefore, no 180-second observation tail was collected; the end-of-run forecasts are not all scoreable.

## Run results

- Seed: 21000; active window: 780 seconds.
- Requests: 2,423 successful of 2,423; zero failed requests.
- p95 latency: 206.9 ms; SLA violation rate: 0.70% against the 1,000 ms SLA.
- Recorder: 162 records (54 each of observation, decision, and actuation); zero recording errors.
- Memory guard: 6 GiB `MemAvailable` threshold with 30-second grace; passed. Minimum observed active-phase `MemAvailable` was 9.54 GiB. OOM-kill counter delta was zero.
- End state: baseline restored, 18 deployments per workload cluster with 18 ready and zero restarts; the 18 CRPs target one replica in each workload cluster and have `maxUnavailable: 0`. The testbed is left running at this baseline.

See `attempt-result.json` (`results/headlight-v1-revised/qualification-rerun-20261010T094257Z/attempt-result.json`) and `qualification-plan.json` (`results/headlight-v1-revised/qualification-rerun-20261010T094257Z/qualification-plan.json`) for the machine-readable summary and plan.

## Forecast scoring caveat

Offline matching produced 2,790 forecast/outcome rows: 722 had an observed target, 988 lacked future-feature coverage, and 1,080 lacked a future observation. The latter 1,080 are the 12 end-of-run prediction timestamps per forecast type (18 services each) with no 180-second target observation. For request-rate and latency forecasts, only five traffic-bearing services returned Istio metric series; Prometheus queries succeeded in both clusters, and the other 13 services remained missing rather than being assumed to have zero traffic. CPU forecasts had target samples for all 18 services at the 19 scoreable target timestamps. This identifies workload coverage and runner-tail gaps, rather than an outcome-join failure. See the `root-cause audit` (`results/headlight-v1-revised/qualification-rerun-20261010T094257Z/active-analysis/root-cause-audit.json`), `forecast-outcomes.csv` (`results/headlight-v1-revised/qualification-rerun-20261010T094257Z/active-analysis/forecast-outcomes.csv`), and `summary.json` (`results/headlight-v1-revised/qualification-rerun-20261010T094257Z/active-analysis/summary.json`). The scored rows are a small, overlapping one-seed diagnostic sample and do not establish independent-run calibration or general forecast accuracy.

## Interpretation

The rerun shows that, after the VM restart, rebuilding with Docker on persistent ext4 storage completed the bounded qualification without an OOM event or guard abort. The earlier interruption does not by itself establish that the controller or workload caused memory exhaustion; changing the Docker storage location and rebuilding changes the environment, so this run isolates the practical remediation rather than proving a single root cause.

The experiment runner now supports an opt-in `spec.run.diagnostic_observation_tail_seconds` setting. It keeps the controller sampling after load ends and before controller shutdown, records the tail as a separate phase, and leaves measured workload duration and the frozen research-v3 protocol unchanged. The default is zero. This fix was unit-tested but was not retroactively applied to this completed run. A future diagnostic run should explicitly set the field to 180 seconds. The five-service traffic coverage gap requires workload design that exercises the other services (or an explicitly narrower service-level accuracy scope); missing telemetry must not be converted to zero without validating that interpretation.

This is readiness evidence only. Before a new evaluation campaign, inspect the forecast coverage gaps and verify that future features/outcomes are consistently available, then freeze and document any changed capacity or forecast procedure. Keep these results separate from evaluation and calibration results.
