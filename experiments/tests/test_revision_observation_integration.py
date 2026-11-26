"""ArmObservation integration with real Capture and read-only fixture I/O."""
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from experiments.scripts import revision_observation as observation
from experiments.tests.test_preflight_capture import FixtureIO


class CaptureIO(FixtureIO):
    def __init__(self):
        super().__init__()
        self.cleanup_safe = True
        for context, resources in self.inventory.items():
            for pod in resources.get("pods", []):
                for status in pod["status"]["containerStatuses"]:
                    status["state"]["running"]["startedAt"] = "1970-01-01T00:15:00Z"
                    status["containerID"] = "containerd://" + context + "-" + pod["metadata"]["name"]

    def http(self, url, *args, **kwargs):
        code, payload = super().http(url, *args, **kwargs)
        if "/api/v1/targets" in url:
            for target in payload["data"]["activeTargets"]:
                target["labels"]["instance"] = "node:10250"
        if "/api/v1/query?" in url:
            for row in payload["data"]["result"]:
                row["metric"].update(job="kubelet", instance="node:10250")
        return code, payload

    def kubectl(self, context, *args):
        if args[:2] == ("get", "deployments") and "--field-selector=metadata.name=ai-module-v2" in args:
            if self.cleanup_safe is None:
                return {"items": []}
            return {"items": [{"spec": {"replicas": 0 if self.cleanup_safe else 1},
                    "status": {"replicas": 0 if self.cleanup_safe else 1}}]}
        if args[:2] == ("get", "hpa"):
            return {"items": []}
        return super().kubectl(context, *args)


class NoBackgroundThread:
    def __init__(self, **kwargs):
        pass
    def start(self):
        pass
    def join(self):
        pass


class IntegrationTests(unittest.TestCase):
    def run_observation(self, *, arm="headlight-v2", absent=None, gap=False, cleanup=True):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        config = root / "config.json"
        config.write_text("{}")
        io = CaptureIO()
        io.cleanup_safe = cleanup
        if absent:
            io.inventory["karmada-host"]["pods"] = [p for p in io.inventory["karmada-host"]["pods"]
                if p["metadata"]["name"] != absent]
        class Logs:
            def logs(self, *args):
                stamp = datetime.fromtimestamp(io.now, timezone.utc).isoformat()
                decision = {"event": "HEADLIGHT_V2_DECISION_INTERVAL", "timestamp": io.now,
                    "bundle_id": "bundle-fixture", "decisions": [{"service": "ts-auth", "reason": "forecast"}]}
                diagnostic = {"event": "HEADLIGHT_V2_DIAGNOSTIC", "input_status": "fresh", "model_status": "ok",
                    "decision": {"service": "ts-auth", "timestamp": io.now, "bundle_id": "bundle-fixture"}}
                return "\n".join(stamp + " " + json.dumps(row) for row in (decision, diagnostic))
        original_http = io.http
        if gap:
            def http(url, *args, **kwargs):
                code, payload = original_http(url, *args, **kwargs)
                if "/api/v1/query?" in url:
                    for row in payload["data"]["result"]:
                        row["values"] = [row["values"][0], row["values"][-1]]
                return code, payload
            io.http = http
        with patch.object(observation.preflight, "git_state", return_value={}), \
             patch.object(observation.preflight, "LiveIO", return_value=io), \
             patch.object(observation, "InspectionIO", Logs), \
             patch.object(observation.threading, "Thread", NoBackgroundThread):
            obs = observation.ArmObservation(config, root / "arm", arm, 101).start()
            self.assertTrue(obs.capture.required)
            self.assertTrue(all(isinstance(r["components"], list) for r in obs.capture.required.values()))
            self.assertTrue(all(i["birth"] == 900 for i in obs.instances.values()))
            self.assertTrue(all(i["container_id"].startswith("containerd://") for i in obs.instances.values()))
            for now in range(1015, 1091, 15):
                io.now = now
                obs.sample()
            raw = root / "arm/seed-101/raw"
            raw.mkdir(parents=True)
            (raw / "measurement_window.json").write_text(json.dumps({"started_at_unix": 1000, "finished_at_unix": 1090}))
            result = obs.finish()
        self.assertTrue(io.closed)
        raw_samples = [json.loads(line) for line in (root / "arm/revision-observation/prometheus.jsonl").read_text().splitlines()]
        matrices = [row for row in raw_samples if "signal" in row]
        self.assertTrue(matrices)
        self.assertEqual(matrices[0]["data"]["result"][0]["values"][0][0], 1000)
        return result

    def test_real_capture_preserves_identity_timestamps_and_complete_measurements(self):
        result = self.run_observation()
        self.assertEqual(result["status"], "complete", result)
        self.assertTrue(result["cleanup_verified"])
        self.assertEqual(result["predictive_observations"], {"count": 7, "passed": 7})
        self.assertFalse(result["missing_components"])

    def test_missing_component_never_satisfies_complete(self):
        result = self.run_observation(absent="karmada-scheduler")
        self.assertEqual(result["status"], "incomplete")
        self.assertIn("karmada-scheduler", result["missing_components"])

    def test_full_span_with_large_scrape_gap_is_incomplete(self):
        result = self.run_observation(gap=True)
        self.assertEqual(result["status"], "incomplete")
        self.assertFalse(result["resources"]["complete"])

    def test_deleted_ai_deployment_is_safe_hpa_cleanup(self):
        result = self.run_observation(arm="hpa", cleanup=None)
        self.assertTrue(result["cleanup_verified"])
        self.assertNotEqual(result["status"], "restoration-unconfirmed")

    def test_unsafe_cleanup_overrides_complete_resources(self):
        result = self.run_observation(cleanup=False)
        self.assertEqual(result["status"], "restoration-unconfirmed")
        self.assertFalse(result["cleanup_verified"])

    def test_hpa_uses_native_shared_control_plane_without_ai_attribution(self):
        result = self.run_observation(arm="hpa")
        self.assertEqual(result["status"], "complete", result)
        self.assertNotIn("ai-module", {row["component"] for row in result["resources"]["components"]})
        self.assertIn("kube-controller-manager:cluster2", {row["component"] for row in result["resources"]["components"]})


if __name__ == "__main__":
    unittest.main()
