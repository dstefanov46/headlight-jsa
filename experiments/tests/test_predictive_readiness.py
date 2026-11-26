"""Readiness evidence must describe fresh predictions from the current instance."""
import json
import copy
import io
from pathlib import Path
import tempfile
from contextlib import redirect_stdout
from unittest.mock import patch
import unittest

from experiments.scripts import predictive_readiness as check


def logs(reason="predictive-hold", input_status="fresh", stamp=995):
    records = [
        {"event": "HEADLIGHT_V2_DECISION_INTERVAL", "timestamp": stamp,
         "bundle_id": "bundle", "shadow_mode": False,
         "decisions": [{"service": "ts-auth", "reason": reason}]},
        {"event": "HEADLIGHT_V2_DIAGNOSTIC", "input_status": input_status,
         "model_status": "ok", "decision": {"timestamp": stamp, "service": "ts-auth",
             "bundle_id": "bundle", "masks": {"missing": [], "stale": []}},
         "capture_error": None, "inference_error": None, "secret": "private-token"}]
    return "\n".join("1970-01-01T00:16:36Z " + json.dumps(r) for r in records)


class ReadinessTests(unittest.TestCase):
    def assess(self, text=None, **kwargs):
        return check.assess_logs(logs() if text is None else text, now=1000, birth=900,
                                 expected_bundle="bundle", max_age=60, **kwargs)

    def test_fresh_current_predictions_pass_without_scaling(self):
        result = self.assess()
        self.assertTrue(result["passed"], result)
        self.assertNotIn("private-token", json.dumps(result))

    def test_stale_or_incomplete_or_wrong_identity_never_passes(self):
        for text in (logs(input_status="predictive-input-stale"), logs(stamp=800),
                     logs().replace('"bundle"', '"wrong"'), "", logs(stamp=1010)):
            with self.subTest(text=text[:90]):
                self.assertFalse(self.assess(text)["passed"])

    def test_old_instance_logs_are_rejected(self):
        result = check.assess_logs(logs(), now=1000, birth=998,
                                   expected_bundle="bundle", max_age=60)
        self.assertFalse(result["passed"])

    def test_old_good_interval_cannot_hide_latest_bad_interval(self):
        text = logs(stamp=980) + "\n" + logs(input_status="predictive-input-stale")
        self.assertFalse(self.assess(text)["passed"])

    def test_diagnostics_must_match_decision_interval(self):
        text = logs().splitlines()[0] + "\n" + logs(stamp=980).splitlines()[1]
        result = self.assess(text)
        self.assertFalse(result["passed"])
        self.assertEqual(result["services"][0]["status"], "diagnostic-missing")

    def test_masked_inputs_can_be_usable_but_inference_failure_cannot(self):
        self.assertTrue(self.assess(logs(input_status="masked-inputs"))["passed"])
        text = logs().replace('"inference_error": null', '"inference_error": "private-token"')
        result = self.assess(text)
        self.assertFalse(result["passed"])
        self.assertNotIn("private-token", json.dumps(result))

    def test_only_absent_or_fixed_services_does_not_establish_prediction(self):
        self.assertFalse(self.assess(logs(reason="fixed-service"))["passed"])
        self.assertFalse(self.assess(logs(reason="absent-service"))["passed"])

    def test_endpoint_failure_and_no_replica_fail_report(self):
        pod = {"metadata": {"name": "ai", "uid": "uid"}, "spec": {"containers": [{"name": "ai-module-v2", "env": [
                {"name": "HEADLIGHT_V2_BUNDLE_ID", "value": "bundle"}]}]}, "status": {
            "containerStatuses": [{"name": "ai-module-v2", "ready": True,
                "containerID": "container://new", "state": {"running": {
                    "startedAt": "1970-01-01T00:15:00Z"}}}]}}
        class IO:
            time = staticmethod(lambda: 1000)
            changed = False
            fail_endpoint = False
            calls = 0
            def pods(self, target):
                self.calls += 1
                value = copy.deepcopy(pod)
                if self.changed and self.calls % 2 == 0:
                    value["status"]["containerStatuses"][0]["containerID"] = "container://restarted"
                return [value]
            def logs(self, *args):
                return logs()
            def endpoints(self, *args):
                return [{"kind": "prometheus", "passed": not self.fail_endpoint},
                        {"kind": "actions-handler-tcp", "passed": True}]
        original_env = pod['spec']['containers'][0]['env']
        pod['spec']['containers'][0]['env'] = [{'name': 'HEADLIGHT_V2_BUNDLE_ID',
            'valueFrom': {'configMapKeyRef': {'name': 'runtime-lock', 'key': 'bundle_id'}}}]
        with patch.object(IO, 'kubectl', create=True, return_value={'data': {'bundle_id': 'bundle'}}):
            self.assertTrue(check.inspect(IO(), 'cluster3', 'trainticket', 'ai-module-v2', 1000, 60)['passed'])
        pod['spec']['containers'][0]['env'] = original_env
        normal = IO()
        self.assertTrue(check.inspect(normal, "cluster3", "trainticket", "ai-module-v2", 1000, 60)["passed"])
        normal.changed = True
        self.assertFalse(check.inspect(normal, "cluster3", "trainticket", "ai-module-v2", 1000, 60)["passed"])
        normal.changed = False
        normal.fail_endpoint = True
        result = check.inspect(normal, "cluster3", "trainticket", "ai-module-v2", 1000, 60)
        self.assertFalse(result["passed"])
        self.assertTrue(result["pods"][0]["runtime"]["passed"])
        pod["status"]["containerStatuses"][0]["ready"] = False
        self.assertFalse(check.inspect(IO(), "cluster3", "trainticket", "ai-module-v2", 1000, 60)["passed"])


class ProbeTests(unittest.TestCase):
    def test_container_probe_uses_cli_overrides_and_never_exports_credentials(self):
        class Response:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, limit): return b'{"status":"success"}'
        with patch("sys.argv", ["probe", json.dumps([
            "--prometheus-url=http://prom:9090",
            "--action-handler-url", "http://user:private-token@handler:8080/placements?token=private-token"])]), \
             patch("urllib.request.urlopen", return_value=Response()) as http, \
             patch("socket.create_connection") as tcp, redirect_stdout(io.StringIO()) as output:
            exec(check.PROBE, {})
        rows = json.loads(output.getvalue())
        self.assertTrue(all(r["passed"] for r in rows))
        self.assertNotIn("private-token", output.getvalue())
        self.assertEqual(http.call_args.args[0], "http://prom:9090/api/v1/query?query=time()")
        self.assertEqual(tcp.call_args.args[0], ("handler", 8080))

    def test_endpoint_errors_do_not_export_exception_messages(self):
        with patch("sys.argv", ["probe", "[]"]), \
             patch.dict("os.environ", {"HEADLIGHT_PROMETHEUS_URL": "http://prom:9090", 
                                      "HEADLIGHT_ACTION_HANDLER_URL": "http://handler:8080"}), \
             patch("urllib.request.urlopen", side_effect=OSError("private-token")), \
             patch("socket.create_connection", side_effect=OSError("private-token")), \
             redirect_stdout(io.StringIO()) as output:
            exec(check.PROBE, {})
        self.assertTrue(all(not r["passed"] for r in json.loads(output.getvalue())))
        self.assertNotIn("private-token", output.getvalue())

    def test_cli_writes_reports_for_unavailable_cluster_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            destination = Path(folder) / "new"
            with patch.object(check, "inspect", side_effect=check.EvidenceError("private-token")):
                self.assertEqual(check.main(["--output", str(destination)]), 1)
            self.assertTrue((destination / "report.md").exists())
            self.assertNotIn("private-token", (destination / "summary.json").read_text())
            with patch.object(check, "inspect") as inspect:
                self.assertEqual(check.main(["--output", str(destination)]), 2)
                inspect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
