# Matched LSTM telemetry availability
Evidence note: Dry-run validation is not measured evidence; any measured results here apply only to the run and scope explicitly described.

The frozen LSTM feature schema represents missing observations as zero
values with explicit missing and stale masks. The live adapter preserves
those masks; it does not treat absent observations as measured zero traffic.

MongoDB services have no HTTP demand, HTTP latency, or HTTP error metrics.
Never-observed HTTP fields on these fixed services may enter the model with
their masks. Readable deployment state and fresh CPU telemetry remain required.

For applications, never-observed HTTP fields may enter the model with their
masks only when both clusters have successful sidecar scrape coverage for
the ready replicas. The sidecar PodMonitor must cover every scalable service
in the profile, including `ts-basic` and `ts-ticketinfo`.

A fresh observed demand of zero allows missing latency/error observations
to remain masked when sidecar scrapes are healthy. Previously observed
demand that becomes stale, missing CPU telemetry, failed required scrape
coverage, or unreadable deployment state still prevents shared forecasting.

An application without its own required HTTP inputs remains held by the
target policy, even when other applications can receive predictions.
Successful forecasting and candidate scoring do not imply a replica change:
the selected policy may choose the existing placement.

Validate changes with a non-evaluation seed before starting a fresh result
directory. Preserve failed/interrupted attempts, record the runtime image
and source hashes, and retain the original model, policy, and holdout gate
outcomes. A runtime correction does not qualify the model or waive failed
prediction checks.
