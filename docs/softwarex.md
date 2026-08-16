# SoftwareX readiness

This checkout is a software distribution prepared for reproducibility review,
not a completed publication artifact.

## Availability

Source code, experiment configuration, test scripts, deployment manifests, and
the Apache-2.0 license are in this repository. Model bundles and large measured
data are expected to be supplied as release artifacts when they pass validation;
they are not implied by the presence of configuration files. A future release
may deposit raw traces, validated summaries, model bundles, plots, and version
capture in Zenodo.

## Evidence policy

Configuration checks, tests, YAML validation, and the reproduction dry run are
available now. They establish implementation and contract status only. Measured
performance evidence requires a complete run matrix, explicit seeds, recorded
environment, CRP invariant checks, and a successful artifact-validator report.
Until then, do not report comparative performance, energy, or SLA results as
validated.

Known limitations include dependence on a Karmada/Kind testbed, Prometheus and
Istio metric availability, immutable bundle compatibility, and the need for a
stronger VM for the full measured matrix. These limitations do not affect the
dry-run contract, but they do constrain measured evidence.
