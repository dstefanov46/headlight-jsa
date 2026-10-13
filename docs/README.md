# Headlight documentation

This is the canonical documentation index for users, reviewers, and
reproducers.

- [Architecture](architecture.md): components, boundaries, and data flow.
- [Reproduction](reproduction.md): deterministic dry run and strong-VM procedure.
- [Experiments](experiments.md): configs, baselines, workloads, seeds, and artifacts.
- [Matched LSTM telemetry](lstm-telemetry.md): missing metrics, scrape coverage, and validation rules.
- [SoftwareX readiness](softwarex.md): availability, limitations, and evidence policy.
- [Release](release.md): versioning, Zenodo, citation, and release checks.
- [Components](components/): Actions Handler, CRP, and AI Module references.

The dry-run path validates configuration and orchestration contracts. It does
not produce measured evidence; measured claims require validated result bundles.
