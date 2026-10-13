# Telemetry correction and restart

Corrected masked HTTP telemetry handling and completed sidecar scrape coverage.
55 relevant tests passed and code review found no actionable issues.

Seed 711 live readiness validation passed: 14 forecasts, 84 candidate-scoring
events, and 3,478 successful requests out of 3,478. The frozen policy selected
existing placements. A separate transport-only probe invoked the actual
runtime actuator inside the controller pod, grew cluster2 auth from one to
two Ready replicas, and restored one Ready replica.

The first transport probe used a readiness timeout shorter than the service's
160-second initial readiness delay; its evidence is preserved separately.
The corrected probe passed. The initial launch used an unregistered config
path and was rejected before creating a trial or touching the testbed; its
log is preserved. The successful restart uses the repository's registered
configs with explicit fresh output directories and the corrected image.

The fresh 15-cell evaluation campaign runs under a detached supervisor holding
the shared testbed lock. Each trial updates campaign-status.json and stops the
campaign if its runner fails or its bundle is not technically valid. The
first gradual-ramp/seed-101 trial passed preflight and is deploying.

The original blocked run, model, selected policy, and failed holdout results
are preserved. The new evaluation remains provisional under the existing
amendment. No holdout gate was relaxed by this runtime correction.
