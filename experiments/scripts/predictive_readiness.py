#!/usr/bin/env python3
"""Inspect current predictions and dependencies without changing the testbed."""
from datetime import datetime
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import time
import uuid

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.scripts.preflight_capture import LiveIO, EvidenceError


def timestamp(value):
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except (ValueError, TypeError, AttributeError):
        return None


def assess_logs(text, *, now, birth, expected_bundle, max_age):
    records = []
    for line in text.splitlines():
        try:
            stamp, payload = line.split(" ", 1)
            when = timestamp(stamp)
            if not payload.startswith("{"):
                marker, payload = payload.split(" ", 1)
            row = json.loads(payload)
            if isinstance(row, dict) and when is not None and birth <= when <= now + 1:
                records.append((when, row))
        except (ValueError, TypeError):
            continue
    decisions = [(t, r) for t, r in records if r.get("event") == "HEADLIGHT_V2_DECISION_INTERVAL"]
    if not decisions:
        return {"passed": False, "status": "decision-missing-or-old-instance", "services": []}
    when, latest = max(reversed(decisions), key=lambda pair: pair[0])
    source = latest.get("timestamp")
    fresh = (type(source) in (int, float) and math.isfinite(source)
             and max(birth, now - max_age) <= source <= now + 1 and now - when <= max_age)
    identity = bool(expected_bundle) and latest.get("bundle_id") == expected_bundle
    services = []
    for decision in latest.get("decisions", []):
        if decision.get("reason") in ("fixed-service", "absent-service"):
            continue
        service = decision.get("service")
        diagnostics = [r for _, r in records if r.get("event") == "HEADLIGHT_V2_DIAGNOSTIC"
                       and r.get("decision", {}).get("service") == service
                       and r.get("decision", {}).get("timestamp") == source]
        diag = diagnostics[-1] if diagnostics else {}
        detail = diag.get("decision", {})
        masks = detail.get("masks", {})
        passed = (bool(diag) and detail.get("bundle_id") == expected_bundle
                  and diag.get("input_status") in ("fresh", "masked-inputs")
                  and diag.get("model_status") == "ok"
                  and not diag.get("capture_error") and not diag.get("inference_error"))
        services.append({"service": service, "passed": passed,
                         "status": diag.get("input_status", "diagnostic-missing"),
                         "model_status": diag.get("model_status"),
                         "decision_reason": decision.get("reason"),
                         "missing_fields": masks.get("missing", []), "stale_fields": masks.get("stale", []),
                         "capture_error": bool(diag.get("capture_error")),
                         "inference_error": bool(diag.get("inference_error"))})
    return {"passed": fresh and identity and bool(services) and all(r["passed"] for r in services),
            "status": "observed", "fresh_decision": fresh, "bundle_matches": identity,
            "decision_timestamp": source, "log_timestamp": when,
            "shadow_mode": latest.get("shadow_mode"), "services": services}


# Runs inside the existing AI container. No environment or response bodies leave it.
PROBE = r'''
import json, os, socket, sys
from urllib.parse import urlsplit, urlunsplit
from urllib.request import urlopen
args = json.loads(sys.argv[1])
def option(flag, env, default):
    for i, arg in enumerate(args):
        if arg.startswith(flag + '='): return arg.split('=', 1)[1]
        if arg == flag and i + 1 < len(args): return args[i + 1]
    return os.environ.get(env, default)
prom = option('--prometheus-url', 'HEADLIGHT_PROMETHEUS_URL',
              'http://prometheus-kube-prometheus-prometheus.monitoring.svc.cluster.local:9090')
handler = option('--action-handler-url', 'HEADLIGHT_ACTION_HANDLER_URL',
                 'http://actions-handler.actions-handler-system.svc.cluster.local:8080/placements')
rows = []
for kind, url in [('prometheus', u.strip()) for u in prom.split(',')] + [('actions-handler-tcp', handler)]:
    row = {'kind': kind, 'passed': False}
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in ('http', 'https') or not parsed.hostname: raise ValueError()
        row['host'] = parsed.hostname
        row['port'] = parsed.port or (443 if parsed.scheme == 'https' else 80)
        if kind == 'prometheus':
            probe = urlunsplit((parsed.scheme, parsed.netloc, parsed.path.rstrip('/') + '/api/v1/query', 'query=time()', ''))
            with urlopen(probe, timeout=4) as response:
                body = json.loads(response.read(65536))
                row['passed'] = response.status == 200 and body.get('status') == 'success'
        else:
            with socket.create_connection((parsed.hostname, row['port']), timeout=4):
                row['passed'] = True
    except Exception as exc:
        row['error_type'] = type(exc).__name__
    rows.append(row)
print(json.dumps(rows))
'''


class InspectionIO(LiveIO):
    def pods(self, target):
        context, namespace, deployment = target
        dep = self.kubectl(context, "get", "deployment", deployment, "-n", namespace, "-o", "json")
        selector = dep["spec"]["selector"]
        if not selector.get("matchLabels") or selector.get("matchExpressions"):
            raise EvidenceError("unsupported-deployment-selector")
        labels = ",".join(f"{k}={v}" for k, v in selector["matchLabels"].items())
        return self.kubectl(context, "get", "pods", "-n", namespace, "-l", labels, "-o", "json")["items"]

    def text(self, context, *args):
        try:
            result = subprocess.run(self.command(context) + list(args), capture_output=True, timeout=25)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise EvidenceError("kubectl-unavailable-or-timeout") from exc
        if result.returncode or len(result.stdout) > 8 * 1024 * 1024:
            raise EvidenceError("kubectl-failed-or-output-limit")
        return result.stdout.decode("utf-8", errors="replace")

    def logs(self, target, pod, container):
        return self.text(target[0], "logs", pod, "-n", target[1], "-c", container,
                         "--timestamps=true", "--since=120s", "--limit-bytes=8388608")

    def endpoints(self, target, pod, container, args):
        return json.loads(self.text(target[0], "exec", pod, "-n", target[1], "-c", container,
                                    "--", "python3", "-c", PROBE, json.dumps(args)))


def inspect(io, context, namespace, deployment, now, max_age):
    target = (context, namespace, deployment)
    rows = []
    initial = io.pods(target)
    for pod in initial:
        meta = pod["metadata"]
        row = {"pod": meta["name"], "uid": meta["uid"], "passed": False}
        rows.append(row)
        status = next((s for s in pod.get("status", {}).get("containerStatuses", [])
                       if s["name"] == deployment), {})
        birth = timestamp(status.get("state", {}).get("running", {}).get("startedAt"))
        if meta.get("deletionTimestamp") or not status.get("ready") or birth is None:
            row["status"] = "container-not-ready"
            continue
        spec = next(c for c in pod["spec"]["containers"] if c["name"] == deployment)
        bundle = next((e.get("value") for e in spec.get("env", []) if e["name"] == "HEADLIGHT_V2_BUNDLE_ID"), None)
        try:
            if bundle is None:
                entry = next((e for e in spec.get('env', []) if e['name'] == 'HEADLIGHT_V2_BUNDLE_ID'), {})
                ref = entry.get('valueFrom', {}).get('configMapKeyRef')
                if ref:
                    configmap = io.kubectl(context, 'get', 'configmap', ref['name'], '-n', namespace, '-o', 'json')
                    bundle = configmap.get('data', {}).get(ref['key'])
            text = io.logs(target, meta["name"], deployment)
            row["runtime"] = assess_logs(text, now=io.time(),
                birth=birth, expected_bundle=bundle, max_age=max_age)
            row["endpoints"] = io.endpoints(target, meta["name"], deployment,
                                             spec.get("command", []) + spec.get("args", []))
            kinds = {e["kind"] for e in row["endpoints"]}
            row["passed"] = (row["runtime"]["passed"] and kinds == {"prometheus", "actions-handler-tcp"}
                             and all(e["passed"] for e in row["endpoints"]))
        except (EvidenceError, ValueError) as exc:
            row["status"] = type(exc).__name__
    # Reject a snapshot spanning a restart, even when the pod name is reused.
    def instances(pods):
        return {(p["metadata"]["uid"], s.get("containerID"),
                 s.get("state", {}).get("running", {}).get("startedAt"))
                for p in pods for s in p.get("status", {}).get("containerStatuses", [])
                if s["name"] == deployment}
    stable = instances(initial) == instances(io.pods(target))
    return {"instance_stable": stable, "passed": stable and bool(rows) and all(r["passed"] for r in rows), "pods": rows,
            "context": context, "namespace": namespace, "deployment": deployment,
            "max_age_seconds": max_age, "timestamp": now}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", default="cluster3")
    parser.add_argument("--namespace", default="trainticket")
    parser.add_argument("--deployment", default="ai-module-v2")
    parser.add_argument("--max-age-seconds", type=float, default=60)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if not math.isfinite(args.max_age_seconds) or not 0 < args.max_age_seconds <= 120:
        parser.error("max-age-seconds must be in (0, 120]")
    output = args.output or Path("results/predictive-readiness") / (
        time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid.uuid4().hex[:10])
    try:
        output.mkdir(parents=True, exist_ok=False)
    except OSError:
        print("Output must be a new writable directory.", file=sys.stderr)
        return 2
    try:
        result = inspect(InspectionIO(), args.context, args.namespace, args.deployment,
                         time.time(), args.max_age_seconds)
    except (EvidenceError, ValueError, KeyError, StopIteration) as exc:
        result = {"passed": False, "error_type": type(exc).__name__}
    (output / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    lines = ["# Predictive readiness inspection", "", f"Passed: {result['passed']}", "",
             "Read-only snapshot. Prometheus is queried from the AI container. Actions Handler is tested for TCP connectivity only.",
             "This does not prove forecast accuracy, successful actuation, or full experiment readiness.", "",
             "Idle request metrics can be missing. Use representative traffic before interpreting predictive readiness.", "",
             "See summary.json for per-service freshness and dependency results."]
    for pod in result.get("pods", []):
        lines += ["", f"Pod: {pod['pod']} | passed={pod['passed']} | {pod.get('status', '')}"]
        for endpoint in pod.get("endpoints", []):
            lines.append(f"- {endpoint['kind']}: {endpoint.get('host', '?')}:{endpoint.get('port', '?')} "
                         f"passed={endpoint['passed']} {endpoint.get('error_type', '')}")
        for service in pod.get("runtime", {}).get("services", []):
            lines.append(f"- {service['service']}: {service['status']} / {service['model_status']} "
                         f"passed={service['passed']} missing={service['missing_fields']} stale={service['stale_fields']}")
    (output / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    code = 0 if result["passed"] else 1
    print(f"PREDICTIVE_READINESS exit={code} output={output}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
