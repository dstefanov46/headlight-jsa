"""Phase evidence with original sample timestamps and per-instance attribution."""
from __future__ import annotations

from collections import Counter
from datetime import datetime
import json
import math
from pathlib import Path
from urllib.parse import urlencode

from experiments.scripts import preflight_capture as preflight
from experiments.scripts.ai_module_recovery_state import SafetyError


def timestamp(value):
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
        return result if math.isfinite(result) else None
    except (ValueError, TypeError, AttributeError):
        return None


class EvidenceWriter:
    def __init__(self, output, limit=256 * 1024 * 1024, reserve=4 * 1024 * 1024):
        self.output, self.limit, self.reserve = Path(output), limit, reserve
        self.output.mkdir(parents=True, exist_ok=True)

    def size(self):
        return sum(p.stat().st_size for p in self.output.rglob("*") if p.is_file())

    def record(self, name, payload, essential=False):
        data = (json.dumps(payload, allow_nan=False, sort_keys=True) + "\n").encode()
        if self.size() + len(data) > self.limit + (self.reserve if essential else 0):
            raise SafetyError("evidence-byte-limit")
        path = self.output / (name + ".jsonl")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("ab") as handle:
            handle.write(data)
            handle.flush()


class Observer:
    def __init__(self, io, config, output, target, saved):
        self.io, self.config, self.target, self.saved = io, config, target, saved
        self.writer = EvidenceWriter(output)
        self.phase = "setup"
        self.continuity = True
        self.evidence_complete = True
        self.instances = {}
        self.phase_samples = {}
        self.runtime_records = {}
        self.runtime_ready = {}
        self.capture = preflight.Capture(Path(output), config, io)
        self.capture.record = lambda name, payload: self.writer.record(name, {
            "timestamp": io.time(), "phase": self.phase, **payload})
        self.capture.discover()
        self.capture.components()
        self.capture.endpoints()
        self.capture.scrape_intervals()
        if not self.capture.gateway or not self.capture.monitors:
            raise SafetyError("observation-endpoints-unavailable")
        intervals = [preflight.parse_duration(t.get("scrapeInterval", "")) for m in self.capture.monitors
                     for t in m.get("targets", [])]
        self.scrape_interval = max([i for i in intervals if i] or [0])
        if self.scrape_interval * 3 > 300:
            raise SafetyError("scrape-interval-exceeds-window-limit")
        self.expected_identities = {}
        self.initial_ai_uids = set()
        self._inventory()
        self.initial_ai_uids = {v["uid"] for v in self.instances.values() if "ai-module" in v["components"]}

    def _inventory(self):
        now = self.io.time()
        raw = {}
        for context in preflight.PHYSICAL:
            data = self.io.kubectl(context, "get", "pods", "-A", "-o", "json")["items"]
            raw[context] = data
            self.capture.inventory[context]["pods"] = [preflight.safe_item(p) for p in data]
            self.writer.record("inventory", {"timestamp": now, "phase": self.phase, "context": context,
                "resource": "pods", "items": self.capture.inventory[context]["pods"]})
            for resource in ("deployments", "statefulsets", "daemonsets"):
                payload = self.io.kubectl(context, "get", resource, "-A", "-o", "json")["items"]
                self.capture.inventory[context][resource] = [preflight.safe_item(w) for w in payload]
        self.capture.required = {}
        self.capture.checks = {}
        self.capture.components()
        current = set()
        for context, pods in raw.items():
            for pod in pods:
                meta = pod["metadata"]
                statuses = {s["name"]: s for s in pod.get("status", {}).get("containerStatuses", [])}
                for c in pod.get("spec", {}).get("containers", []):
                    base = preflight.instance_key(context, pod, c["name"])
                    required = self.capture.required.get(base)
                    status = statuses.get(c["name"], {})
                    if not required:
                        continue
                    cid = status.get("containerID")
                    started = timestamp(status.get("state", {}).get("running", {}).get("startedAt"))
                    key = (*base, meta.get("uid"), cid or started)
                    current.add(key)
                    if key not in self.instances:
                        self.instances[key] = {"base": base, "uid": meta.get("uid"), "container_id": cid,
                            "birth": started if started is not None else now, "first_seen": now, "last_seen": now,
                            "end": None, "components": required["components"], "image_id": status.get("imageID")}
                    self.instances[key]["last_seen"] = now
                    if "ai-module" in required["components"]:
                        for e in c.get("env", []):
                            if e.get("name") in preflight.IDENTITIES and e.get("value"):
                                self.expected_identities.setdefault(preflight.IDENTITIES[e["name"]], e["value"])
        for key, value in self.instances.items():
            if key not in current and value["end"] is None:
                value["end"] = value["last_seen"]

    def sample(self, phase):
        self.phase = phase
        try:
            before = len(self.capture.probe_results)
            self.capture.probes()
            if not self.capture.probe_results[before:] or not all(self.capture.probe_results[before:]):
                self.continuity = False
            self.capture.snapshots()
            self._inventory()
            ignored = "component:ai-module"
            failures = [k for k, v in self.capture.checks.items() if not v["passed"] and
                        not (k == ignored and phase in ("shutdown", "outage", "startup", "cleanup"))]
            if failures:
                raise SafetyError("component-observation-failed")
            self._queries(phase, self.io.time() - max(30, self.config["interval_seconds"] * 2), self.io.time())
            if not self.continuity:
                raise SafetyError("application-continuity-failed")
        except (preflight.EvidenceError, KeyError, ValueError) as exc:
            self.evidence_complete = False
            raise SafetyError("observation-unavailable") from exc

    def _queries(self, phase, start, end):
        records = []
        for monitor in self.capture.monitors:
            for signal, metric in preflight.SIGNALS.items():
                data = self.capture.prometheus_api(monitor, "query", {
                    "query": f"{metric}[{max(1, math.ceil(end-start)+1)}s]", "time": end})
                if data.get("resultType") != "matrix":
                    raise SafetyError("raw-source-samples-required")
                samples = sum(len(s.get("values", [])) for s in data.get("result", []))
                self.phase_samples[phase] = self.phase_samples.get(phase, 0) + samples
                if self.phase_samples[phase] > 250000:
                    raise SafetyError("phase-sample-limit")
                self.writer.record("prometheus", {"timestamp": self.io.time(), "phase": phase,
                    "window": {"start": start, "end": end}, "source_context": monitor["context"],
                    "signal": signal, "data": data})
                records.append((monitor, signal, data.get("result", [])))
        return records

    def _candidates(self, labels, source, eligible):
        ns = labels.get("namespace") or labels.get("exported_namespace")
        name = labels.get("pod") or labels.get("pod_name")
        container = labels.get("container") or labels.get("container_name")
        clusters = {labels[k] for k in ("cluster", "cluster_name", "kubernetes_cluster") if labels.get(k)}
        if len(clusters) > 1:
            return []
        cluster = next(iter(clusters), source if source in preflight.MEMBERS else None)
        keys = [k for k in eligible if k[1:4] == (ns, name, container) and (not cluster or k[0] == cluster)]
        uid = labels.get("pod_uid") or labels.get("uid")
        if uid:
            keys = [k for k in keys if k[4] == uid]
        identity = str(labels.get("id", "")) + str(labels.get("container_id", ""))
        matched = [k for k in keys if (k[4] and str(k[4]).replace("-", "_") in identity.replace("-", "_"))]
        if matched:
            keys = matched
        cid_matches = [k for k in keys if self.instances[k]["container_id"] and
                       self.instances[k]["container_id"].split("://")[-1] in identity]
        return cid_matches or keys

    def assess_window(self, phase, start, end, excluded_components=()):
        excluded = set(excluded_components)
        if phase == "outage":
            excluded.add("ai-module")
        elif "ai-module" in excluded:
            raise SafetyError("AI-exclusion-outside-outage")
        eligible = {k: v for k, v in self.instances.items() if v["birth"] <= end
            and v["first_seen"] <= end and (v["end"] is None or v["end"] >= start)
            and not set(v["components"]) <= excluded}
        streams = {(key, signal): [] for key in eligible for signal in preflight.SIGNALS}
        for monitor, signal, series_list in self._queries(phase, start, end):
            for series in series_list:
                labels = series.get("metric", {})
                keys = self._candidates(labels, monitor["context"], eligible)
                if len(keys) != 1:
                    continue
                key = keys[0]
                life = eligible[key]
                interval = preflight.scrape_interval(labels, monitor.get("targets", []))
                result = preflight.assess_samples(series.get("values", []), max(start, life["birth"], life["first_seen"]),
                    min(end, life["end"] if life["end"] is not None else end), interval)
                streams[key, signal].append(result)
        rows = [{"context": key[0], "namespace": key[1], "pod": key[2], "container": key[3], "uid": key[4],
                 "components": eligible[key]["components"], "signal": signal,
                 "passed": any(s["passed"] for s in values), "streams": values}
                for (key, signal), values in streams.items()]
        has_ai = any("ai-module" in v["components"] for v in eligible.values())
        # The target must actually be absent for an expected-absent outage.
        ai_live = any("ai-module" in v["components"] and v["end"] is None for v in self.instances.values())
        passed = bool(rows) and all(r["passed"] for r in rows) and (
            not ai_live if phase == "outage" else has_ai)
        result = {"phase": phase, "start": start, "end": end, "passed": passed,
                  "ai_status": "expected-absent" if phase == "outage" and not ai_live else "required",
                  "instances": rows}
        self.writer.record("coverage", result)
        return result

    def runtime_recovered(self, pods, restore_requested_at):
        if len(pods) != self.saved.original_replicas:
            return False
        complete = True
        for pod in pods:
            uid = pod["metadata"].get("uid")
            statuses = {s["name"]: s for s in pod.get("status", {}).get("containerStatuses", [])}
            status = statuses.get(self.saved.container, {})
            birth = timestamp(status.get("state", {}).get("running", {}).get("startedAt"))
            if (uid in self.initial_ai_uids or not uid or birth is None or birth < restore_requested_at
                    or status.get("imageID") not in self.saved.images.get(self.saved.container, [])):
                complete = False
                continue
            # Every container image must retain its original identity, including sidecars.
            if any(statuses.get(name, {}).get("imageID") not in ids for name, ids in self.saved.images.items()):
                complete = False
                continue
            logs = self.io.runtime_logs(self.target, pod["metadata"]["name"], self.saved.container)
            if len(logs.encode()) > 8 * 1024 * 1024:
                raise SafetyError("runtime-log-byte-limit")
            # Logs can rotate between polls. Keep only validated readiness,
            # scoped to this exact runtime instance and restoration contract.
            identity = (uid, status.get("containerID"), birth, restore_requested_at,
                        tuple(sorted((name, statuses[name].get("imageID")) for name in self.saved.images)),
                        tuple(sorted(self.expected_identities.items())), self.saved.actuation,
                        self.saved.reactive_emergency, self.saved.template_sha256)
            cached = self.runtime_ready.get(identity) if status.get("containerID") else None
            ready, observed_ready = cached if cached else (None, None)
            decision = None
            observed_decision = None
            rejected = Counter()
            for line in logs.splitlines():
                try:
                    stamp, text = line.split(" ", 1)
                    when = timestamp(stamp)
                    if when is None or when < max(birth, restore_requested_at) or when > self.io.time() + 1:
                        rejected["log-timestamp-out-of-range"] += 1
                        continue
                    if text.startswith("{"):
                        record = json.loads(text)
                        if not isinstance(record, dict):
                            rejected["non-object-record"] += 1
                            continue
                        marker = record.get("event")
                    else:
                        marker, payload = text.split(" ", 1)
                        record = json.loads(payload)
                    if marker not in ("HEADLIGHT_V2_RUNTIME_READY", "HEADLIGHT_V2_DECISION_INTERVAL"):
                        continue
                    if record.get("bundle_id") != self.expected_identities.get("bundle_id") or not self.expected_identities.get("bundle_id"):
                        rejected["bundle-id-mismatch"] += 1
                        continue
                    if record.get("shadow_mode") is not (not self.saved.actuation):
                        rejected["shadow-mode-mismatch"] += 1
                        continue
                    if marker == "HEADLIGHT_V2_RUNTIME_READY":
                        if (record.get("policy_sha256") == self.expected_identities.get("policy_sha256")
                                and record.get("effective_policy", {}).get("reactive_emergency_enabled") is self.saved.reactive_emergency):
                            ready = when
                            decision = None
                            observed_ready = {"bundle_id": record["bundle_id"], "policy_sha256": record["policy_sha256"],
                                "actuation": not record["shadow_mode"],
                                "reactive_emergency": record["effective_policy"]["reactive_emergency_enabled"]}
                            observed_decision = None
                        else:
                            rejected["readiness-policy-mismatch"] += 1
                    elif ready is not None and when >= ready and isinstance(record.get("decisions"), list):
                        stamp = record.get("timestamp")
                        if type(stamp) in (int, float) and math.isfinite(stamp) and max(birth, restore_requested_at) <= stamp <= self.io.time() + 1:
                            decision = when
                            observed_decision = {"bundle_id": record["bundle_id"], "source_timestamp": stamp,
                                                 "actuation": not record["shadow_mode"]}
                        else:
                            rejected["decision-timestamp-out-of-range"] += 1
                    else:
                        reason = ("decision-before-readiness" if ready is None or when < ready
                                  else "decisions-not-list")
                        rejected[reason] += 1
                except (ValueError, TypeError):
                    rejected["malformed-log-record"] += 1
                    continue
            result = {"pod": pod["metadata"]["name"], "uid": uid, "container": self.saved.container,
                "rejection_reasons": dict(rejected),
                "ready_at": ready, "decision_at": decision, "passed": ready is not None and decision is not None,
                "observed_ready": observed_ready, "observed_decision": observed_decision,
                "image_ids": {name: statuses[name].get("imageID") for name in self.saved.images},
                "template_sha256": self.saved.template_sha256}
            if ready is not None and status.get("containerID"):
                self.runtime_ready[identity] = (ready, observed_ready)
            self.runtime_records[uid] = result
            self.writer.record("runtime", result)
            complete = complete and result["passed"]
        return complete
