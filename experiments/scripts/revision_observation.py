"""Source-timestamp resource accounting alongside existing workload runners."""
from contextlib import contextmanager
from collections import defaultdict
import json
import math
from pathlib import Path
import threading
import time

from experiments.scripts import preflight_capture as preflight
from experiments.scripts.predictive_readiness import timestamp, InspectionIO, assess_logs


def _samples(values, start, end):
    points = {}
    for pair in values:
        try:
            stamp, value = map(float, pair)
            if start <= stamp <= end:
                if not math.isfinite(value) or value < 0:
                    return None
                points[stamp] = value
        except (ValueError, TypeError):
            return None
    return sorted(points.items())


def summarize_resources(series, instances, start, end):
    """Conservative instance joins. Duplicate scrape streams are not summed."""
    if not all(math.isfinite(v) for v in (start, end)) or end <= start:
        raise ValueError("invalid measurement window")
    eligible = [i for i in instances if i["birth"] < end and (i.get("end") is None or i["end"] > start)]
    streams = defaultdict(list)
    ambiguous = 0
    for row in series:
        labels = row["metric"]
        context = labels.get("cluster") or labels.get("cluster_name") or labels.get("kubernetes_cluster") or row["source_context"]
        candidates = [i for i in eligible if i["context"] == context
            and i["namespace"] == (labels.get("namespace") or labels.get("exported_namespace"))
            and i["pod"] == (labels.get("pod") or labels.get("pod_name"))
            and i["container"] == (labels.get("container") or labels.get("container_name"))]
        uid = labels.get("pod_uid") or labels.get("uid")
        if uid:
            candidates = [i for i in candidates if i["uid"] == uid]
        identity = str(labels.get("id", "")) + str(labels.get("container_id", ""))
        specific = [i for i in candidates if i["container_id"] and i["container_id"].split("://")[-1] in identity]
        if specific:
            candidates = specific
        if len(candidates) != 1:
            ambiguous += bool(candidates)
            continue
        item = candidates[0]
        key = (item["context"], item["uid"], item["container"], item["container_id"])
        low, high = max(start, item["birth"]), min(end, item.get("end") or end)
        points = _samples(row.get("values", []), low, high)
        if points and len(points) >= 2:
            span = points[-1][0] - points[0][0]
            interval = row.get("scrape_interval_seconds")
            max_gap = max(b[0]-a[0] for a,b in zip(points,points[1:]))
            complete = (isinstance(interval,(float,int)) and interval > 0
                        and span >= .9 * (high-low) and max_gap <= 2*interval)
            value, resets = 0., 0
            for (ta, a), (tb, b) in zip(points, points[1:]):
                if row["signal"] == "cpu":
                    resets += b < a
                    value += b - a if b >= a else b
                else:
                    value += (tb - ta) * (a + b) / 2
            streams[key, row["signal"]].append({"value": value, "observed_span_seconds": span,
                "sample_count": len(points), "max_gap_seconds": max_gap, "scrape_interval_seconds": interval, "complete": complete, "counter_resets": resets})
    rows = []
    for item in eligible:
        key = (item["context"], item["uid"], item["container"], item["container_id"])
        out = {**item}
        for signal in ("cpu", "memory"):
            candidates = streams.get((key, signal), [])
            out[signal] = max(candidates, key=lambda c: c["observed_span_seconds"]) if candidates else None
        rows.append(out)
    components = []
    for component in sorted({c for i in rows for c in i["components"]}):
        group = [r for r in rows if component in r["components"]]
        values = {}
        for signal in ("cpu", "memory"):
            complete = all(r[signal] is not None and r[signal]["complete"] for r in group)
            total = sum(r[signal]["value"] for r in group) if complete else None
            values["cpu_seconds" if signal == "cpu" else "mean_working_set_bytes"] = (
                total if signal == "cpu" or total is None else total / (end - start))
        components.append({"component": component, **values})
    return {"complete": bool(components) and all(c["cpu_seconds"] is not None and c["mean_working_set_bytes"] is not None for c in components),
        "window": {"start": start, "end": end}, "components": components, "instances": rows,
        "ambiguous_series": ambiguous,
        "method": "source counter deltas with reset handling; trapezoidal working-set integral divided by measurement duration; >=90% observed lifetime span required",
        "accounting_boundary": "Per-component observed containers. Shared control-plane totals are not incremental costs attributable solely to HPA or Headlight."}


class ArmObservation:
    def __init__(self, config_path, output_dir, arm, seed):
        self.parent, self.arm, self.seed = Path(output_dir), arm, seed
        self.output = self.parent / "revision-observation"
        self.output.mkdir(parents=True, exist_ok=False)
        self.io = preflight.LiveIO()
        self.capture = preflight.Capture(self.output, preflight.load_config(Path(config_path)), self.io)
        self.stop_event = threading.Event()
        self.instances, self.errors = {}, []
        self.discovery_samples, self.runtime_samples = [], []
        self.expected_components = set(preflight.COMPONENTS) - ({"ai-module"} if arm == "hpa" else set())
        self.thread = None
        self.summary = {}

    def sample(self):
        cap = self.capture
        cap.checks={k:v for k,v in cap.checks.items() if not k.startswith("final-inventory:")}
        cap.refresh_inventory()
        cap.required = {}
        cap.components()
        now = self.io.time()
        inventory_ok = all(v["passed"] for k,v in cap.checks.items() if k.startswith("final-inventory:"))
        actual = {c for r in cap.required.values() for c in r["components"]}
        self.discovery_samples.append({"timestamp": now, "inventory_ok": inventory_ok,
            "missing_components": sorted(self.expected_components-actual)})
        alive = set()
        for context, data in cap.inventory.items():
            for pod in data.get("pods", []):
                meta = pod["metadata"]
                for status in pod.get("status", {}).get("containerStatuses", []):
                    name = status["name"]
                    required = cap.required.get((context, meta.get("namespace", "default"), meta["name"], name))
                    birth = timestamp(status.get("state", {}).get("running", {}).get("startedAt"))
                    if not required or birth is None:
                        continue
                    components = required["components"]
                    if self.arm == "hpa" and "ai-module" in components:
                        continue
                    key = (context, meta["uid"], name, status.get("containerID"))
                    if not status.get("containerID"):
                        self.errors.append("container-id-missing")
                    alive.add(key)
                    self.instances.setdefault(key, {"context": context, "namespace": meta.get("namespace", "default"),
                        "pod": meta["name"], "container": name, "uid": meta["uid"],
                        "container_id": status.get("containerID"), "birth": birth, "end": None,
                        "image_id": status.get("imageID"),
                        "effective_resources": next((c.get("resources",{}) for c in pod["spec"].get("containers",[]) if c["name"]==name),{}),
                        "components": list(set(components))})
        for key, item in self.instances.items():
            if key not in alive and item["end"] is None:
                item["end"] = now
        if self.arm == "headlight-v2":
            logs_io = InspectionIO()
            for context, pod in cap.ai_pods:
                status = next((c for c in pod.get("status",{}).get("containerStatuses",[]) if c["name"] == "ai-module-v2"),{})
                born = timestamp(status.get("state",{}).get("running",{}).get("startedAt"))
                bundle = next((e.get("value") for c in pod["spec"].get("containers",[]) for e in c.get("env",[]) if e["name"]=="HEADLIGHT_V2_BUNDLE_ID"),None)
                if born is not None:
                    evidence = assess_logs(logs_io.logs((context, pod["metadata"].get("namespace","trainticket"), "ai-module-v2"), pod["metadata"]["name"], "ai-module-v2"),
                        now=self.io.time(), birth=born, expected_bundle=bundle,max_age=60)
                    record={"timestamp":self.io.time(),"context":context,"pod":pod["metadata"]["name"],"uid":pod["metadata"]["uid"],**evidence}
                    self.runtime_samples.append(record)
                    cap.record("predictive-readiness",record)
        cap.snapshots()
        for context in preflight.MEMBERS:
            hpas=self.io.kubectl(context,"get","hpa","-n",cap.config["namespace"],"-o","json")["items"]
            cap.record("effective-hpa", {"context":context,"items":[{
                "uid":h["metadata"].get("uid"),"name":h["metadata"]["name"],
                "spec":{k:v for k,v in h.get("spec",{}).items() if k in ("scaleTargetRef","minReplicas","maxReplicas","metrics","behavior")}}
                for h in hpas]})
        # These probes add a small fixed observation stream to both arms.
        cap.probes()

    def loop(self):
        while not self.stop_event.wait(self.capture.config["interval_seconds"]):
            try:
                self.sample()
            except Exception as exc:
                self.errors.append(type(exc).__name__)

    def start(self):
        try:
            self.capture.discover()
            for context in preflight.MEMBERS:
                self.expected_components.update("trainticket:"+context+":"+d["metadata"]["name"]
                    for d in self.capture.inventory[context].get("deployments",[]) if d["metadata"]["name"].startswith("ts-"))
            self.capture.endpoints()
            if not self.capture.monitors:
                raise preflight.EvidenceError("monitoring-endpoints-unavailable")
            self.capture.scrape_intervals()
            self.sample()
            self.thread = threading.Thread(target=self.loop, name="revision-observation", daemon=False)
            self.thread.start()
        except BaseException:
            self.io.close()
            raise
        return self

    def cleanup_verified(self):
        namespace = self.capture.config["namespace"]
        for context in preflight.MEMBERS:
            pods = self.io.kubectl(context, "get", "pods", "-n", namespace, "-o", "json")["items"]
            if any("locust" in p["metadata"]["name"].lower() and p.get("status", {}).get("phase") in ("Pending", "Running") for p in pods):
                return False
            if self.arm == "hpa":
                hpas = self.io.kubectl(context, "get", "hpa", "-n", namespace, "-o", "json")["items"]
                if hpas:
                    return False
        deps = self.io.kubectl("cluster3", "get", "deployments", "-n", namespace,
                               "--field-selector=metadata.name=ai-module-v2", "-o", "json")["items"]
        return all(dep.get("spec", {}).get("replicas", 1) == 0
                   and dep.get("status", {}).get("replicas", 0) == 0 for dep in deps)

    def finish(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join()  # Drain bounded read-only requests before closing forwards.
        result = {"status": "incomplete", "cleanup_verified": False, "arm": self.arm, "seed": self.seed,
                  "errors": self.errors, "extra_probe_stream": "same login/route probes every observation interval in both arms"}
        try:
            result["cleanup_verified"] = self.cleanup_verified()
            files = list(self.parent.glob(f"seed-{self.seed}/raw/measurement_window.json"))
            if len(files) != 1:
                raise ValueError("missing-child-measurement-window")
            window = json.loads(files[0].read_text())
            start, end = window["started_at_unix"], window["finished_at_unix"]
            if not isinstance(start, (float, int)) or not isinstance(end, (float, int)) or end <= start:
                raise ValueError("missing-child-measurement-times")
            series = []
            for monitor in self.capture.monitors:
                for signal, metric in preflight.SIGNALS.items():
                    data = self.capture.prometheus_api(monitor, "query", {"query": f"{metric}[{math.ceil(end-start)+1}s]", "time": end})
                    if data.get("resultType") != "matrix":
                        raise ValueError("original-source-samples-required")
                    self.capture.record("prometheus", {"source_context": monitor["context"], "signal": signal,
                        "window": {"start": start, "end": end}, "data": data})
                    series.extend({"source_context": monitor["context"], "signal": signal,
                        "scrape_interval_seconds": preflight.scrape_interval(s.get("metric",{}), monitor.get("targets",[])), **s} for s in data.get("result", []))
            result["resources"] = summarize_resources(series, list(self.instances.values()), start, end)
            discoveries=[r for r in self.discovery_samples if start <= r["timestamp"] <= end]
            runtime=[r for r in self.runtime_samples if start <= r["timestamp"] <= end]
            result["discovery_observations"]=discoveries
            result["predictive_observations"]={"count":len(runtime),"passed":sum(bool(r["passed"]) for r in runtime)}
            observed={c["component"] for c in result["resources"]["components"]}
            result["missing_components"]=sorted(self.expected_components-observed)
            good_discovery=bool(discoveries) and all(r["inventory_ok"] and not r["missing_components"] for r in discoveries)
            good_runtime=self.arm!="headlight-v2" or any(r["passed"] for r in runtime)
            result["status"] = "complete" if result["resources"]["complete"] and good_discovery and good_runtime and not result["missing_components"] and not self.errors else "incomplete"
        except Exception as exc:
            result["errors"].append(type(exc).__name__)
        finally:
            self.io.close()
            if not result["cleanup_verified"]:
                result["status"] = "restoration-unconfirmed"
            self.summary = result
            (self.output / "summary.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        return result


@contextmanager
def observe_arm(config_path, output_dir, arm, seed):
    observation = ArmObservation(config_path, output_dir, arm, seed).start()
    try:
        yield observation
    finally:
        observation.finish()
