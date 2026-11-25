# Predictive readiness check

Approved scope: short read-only inspection before measured experiments. No additional interruption qualification or deployment changes.

1. Add fixture tests for current decisions, stale inputs, missing diagnostics, pod replacement, endpoint failure, and secret-free reports.
2. Implement a Python CLI using kubectl get/logs and a bounded Python probe inside the existing AI container. Check Prometheus query access and Actions Handler TCP connectivity only. Inspect the latest decision interval and corresponding per-service diagnostics. Preserve a compact JSON/Markdown report, without raw logs or environment exports.
3. Document one VM command and limitations. Run focused and broader experiment tests. Commit and push.

Pass means the observed running AI instance has a fresh decision interval and fresh predictive inputs with usable inference for active scalable services, and the configured dependencies respond to the stated read-only probes. Idle workloads with absent request metrics may fail this check without implying a broken deployment. The check does not establish forecast accuracy, successful actuation, or manuscript-wide readiness.

Local fixture and dry-run validation are implementation checks, not measured evidence.
