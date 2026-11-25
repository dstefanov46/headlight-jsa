"""Offline checks for the separately identified revision pair."""
import json
from contextlib import contextmanager
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from experiments.scripts import revision_measured_pair as pair


class PairTests(unittest.TestCase):
    def test_default_is_offline_and_records_exact_pair(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "new"
            result = pair.run_pair(output, False, 101, pair.DEFAULT_CONFIG)
            self.assertEqual(result["status"], "dry-run")
            plan = json.loads((output / "plan.json").read_text())
            self.assertEqual(plan["warmup_seconds"], 480)
            self.assertEqual(plan["measurement_seconds"], 1200)
            self.assertEqual(plan["sampling_interval_seconds"], 15)
            self.assertEqual([a["arm"] for a in plan["arms"]], ["headlight-v2", "hpa"])
            self.assertEqual(plan["effective_environment"]["HEADLIGHT_V2_DISABLE_REACTIVE_EMERGENCY"], "1")
            self.assertIn("--output-dir", plan["arms"][0]["command"])
            self.assertNotIn("--execute", plan["arms"][1]["command"])
            self.assertFalse((output / "headlight-v2").exists())

    def test_rejects_reusing_even_empty_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileExistsError):
                pair.run_pair(Path(tmp), False, 101, pair.DEFAULT_CONFIG)

    def test_rejects_nonfrozen_seed_without_creating_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "new"
            with self.assertRaises(ValueError):
                pair.run_pair(output, False, 401, pair.DEFAULT_CONFIG)
            self.assertFalse(output.exists())

    def test_preflight_failure_is_journalled(self):
        class IO:
            def preflight(self, *args):
                raise RuntimeError("fixture failure")
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "new"
            result = pair.run_pair(output, True, 101, pair.DEFAULT_CONFIG, io=IO())
            self.assertEqual(result["status"], "incomplete")
            entries = [json.loads(s) for s in (output / "attempts.jsonl").read_text().splitlines()]
            self.assertEqual(entries[0]["event"], "attempt-started")
            self.assertEqual(entries[-1]["event"], "attempt-finished")

    def test_observer_wraps_child_and_failure_stops_pair(self):
        events = []
        class IO:
            def preflight(self, *args):
                events.append("preflight")
            @contextmanager
            def observe_arm(self, config, output, arm, seed):
                events.append("observe-start")
                try:
                    yield
                finally:
                    events.append("observe-stop")
                    observation = output / "revision-observation"
                    observation.mkdir()
                    (observation / "summary.json").write_text(json.dumps({
                        "status": "incomplete", "cleanup_verified": False}))
            def run(self, command, env, output):
                events.append("child")
                return 7
        with tempfile.TemporaryDirectory() as tmp:
            result = pair.run_pair(Path(tmp) / "new", True, 101, pair.DEFAULT_CONFIG, io=IO())
            self.assertEqual(result["status"], "restoration-unconfirmed")
            self.assertEqual(events, ["preflight", "observe-start", "child", "observe-stop"])

    def test_complete_requires_both_measured_arms_and_verified_cleanup(self):
        events = []
        class IO:
            def preflight(self, *args):
                pass
            @contextmanager
            def observe_arm(self, config, output, arm, seed):
                events.append((arm, "start"))
                yield
                observation = output / "revision-observation"
                observation.mkdir()
                (observation / "summary.json").write_text(json.dumps({
                    "status": "complete", "cleanup_verified": True}))
                events.append((arm, "stop"))
            def run(self, command, env, output):
                events.append((output.name, "child"))
                self.assert_frozen = env["HEADLIGHT_EVALUATION_CAPACITY"] == "4"
                return 0
        def validation(output, arm, seed):
            return {"controller_shutdown_recorded": True,
                    "observation_summary": str(output / "revision-observation/summary.json")}
        with tempfile.TemporaryDirectory() as tmp, patch.object(pair, "validate_arm", side_effect=validation):
            io = IO()
            result = pair.run_pair(Path(tmp) / "new", True, 101, pair.DEFAULT_CONFIG, io=io)
            self.assertEqual(result["status"], "complete")
            self.assertEqual(len(result["arms"]), 2)
            self.assertTrue(io.assert_frozen)
            self.assertEqual(events, [(arm, event) for arm in ("headlight-v2", "hpa")
                                     for event in ("start", "child", "stop")])


    def test_incomplete_resources_do_not_skip_safe_comparator(self):
        calls=[]
        class IO:
            def preflight(self,*args): pass
            @contextmanager
            def observe_arm(self,config,output,arm,seed):
                yield
                directory=output/"revision-observation"
                directory.mkdir()
                (directory/"summary.json").write_text(json.dumps({"status":"incomplete","cleanup_verified":True}))
            def run(self,command,env,output):
                calls.append(output.name)
                return 0
        def validation(output,arm,seed):
            return {"observation_summary":str(output/"revision-observation/summary.json")}
        with tempfile.TemporaryDirectory() as tmp, patch.object(pair,"validate_arm",side_effect=validation):
            result=pair.run_pair(Path(tmp)/"new",True,101,pair.DEFAULT_CONFIG,io=IO())
        self.assertEqual(calls,["headlight-v2","hpa"])
        self.assertEqual(result["status"],"incomplete")
        self.assertTrue(result["cleanup_verified"])


if __name__ == "__main__":
    unittest.main()
