"""Offline safety and orchestration tests for the AI interruption qualification."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import tempfile
import unittest

from experiments.scripts import ai_module_recovery_state as state
from experiments.scripts import ai_module_recovery_observation as observation
from experiments.tests.test_preflight_capture import FixtureIO
from experiments.scripts import preflight_capture as preflight


def deployment(replicas=1):
    return {"metadata": {"name": "ai-module-v2", "namespace": "trainticket", "uid": "deployment-uid",
        "generation": 7, "resourceVersion": "100"}, "spec": {"replicas": replicas,
        "selector": {"matchLabels": {"app": "ai-module-v2"}}, "template": {
            "metadata": {"labels": {"app": "ai-module-v2"}}, "spec": {"containers": [{
                "name": "ai-module-v2", "image": "headlight:frozen", "args": ["--enable-actuation"],
                "env": [{"name": "HEADLIGHT_V2_DISABLE_REACTIVE_EMERGENCY", "value": "1"},
                    {"name": "SECRET", "value": "private-token"}]}]}}},
        "status": {"observedGeneration": 7, "readyReplicas": replicas, "availableReplicas": replicas,
                   "replicas": replicas}}


def ai_pod(uid="pod-old", name="ai-old", stamp=900):
    from datetime import datetime, timezone
    return {"metadata": {"name": name, "namespace": "trainticket", "uid": uid,
        "labels": {"app": "ai-module-v2"}, "ownerReferences": [{"uid": "rs-uid", "kind": "ReplicaSet", "name": "ai-rs"}]},
        "spec": {"containers": [{"name": "ai-module-v2", "image": "headlight:frozen", "env": [
            {"name": "HEADLIGHT_V2_BUNDLE_ID", "value": "bundle"},
            {"name": "HEADLIGHT_V2_POLICY_SHA256", "value": "policy"}]}]},
        "status": {"phase": "Running", "conditions": [{"type": "Ready", "status": "True"}],
            "containerStatuses": [{"name": "ai-module-v2", "imageID": "sha256:frozen", "containerID": "container://"+uid,
                "ready": True, "state": {"running": {"startedAt": datetime.fromtimestamp(stamp, timezone.utc).isoformat()}}}]}}


class StateIO:
    def __init__(self):
        self.dep = deployment()
        self.mutations = []
        self.conflict = False
        self.timed_out = False

    def read_deployment(self, target):
        return copy.deepcopy(self.dep)

    def patch_deployment(self, target, patch):
        if self.conflict:
            self.conflict = False
            self.dep["metadata"]["resourceVersion"] = "101"
            raise state.ConflictError("conflict")
        for operation in patch:
            if operation["op"] == "test":
                value = self.dep
                for field in operation["path"].strip("/").split("/"):
                    value = value[field]
                if value != operation["value"]:
                    raise state.ConflictError("conflict")
        self.mutations.append(copy.deepcopy(patch))
        self.dep["spec"]["replicas"] = patch[-1]["value"]
        self.dep["metadata"]["resourceVersion"] = str(int(self.dep["metadata"]["resourceVersion"]) + 1)
        if self.timed_out:
            raise state.SafetyError("request-timeout")
        return copy.deepcopy(self.dep)


class StateTests(unittest.TestCase):
    def setUp(self):
        self.target = state.Target("cluster3", "trainticket", "ai-module-v2")
        self.io = StateIO()
        self.saved = state.snapshot_target(self.io.dep, [ai_pod()])

    def test_snapshot_omits_secret_and_preserves_explicit_modes(self):
        self.assertEqual(self.saved.original_replicas, 1)
        self.assertTrue(self.saved.actuation)
        self.assertFalse(self.saved.reactive_emergency)
        self.assertNotIn("private-token", json.dumps(self.saved.to_dict()))

    def test_invalid_target_cannot_be_snapshotted(self):
        for change in ("zero", "unready", "paused", "terminating", "unknown-mode"):
            with self.subTest(change=change):
                d = deployment()
                if change == "zero": d["spec"]["replicas"] = 0
                if change == "unready": d["status"]["readyReplicas"] = 0
                if change == "paused": d["spec"]["paused"] = True
                if change == "terminating": d["metadata"]["deletionTimestamp"] = "now"
                if change == "unknown-mode": d["spec"]["template"]["spec"]["containers"][0]["env"] = []
                with self.assertRaises(state.SafetyError):
                    state.snapshot_target(d, [ai_pod()])

    def test_both_scaling_directions_are_guarded_and_only_change_replicas(self):
        state.guarded_scale(self.io, self.target, self.saved, 0)
        state.guarded_scale(self.io, self.target, self.saved, 1)
        self.assertEqual([p[-1]["value"] for p in self.io.mutations], [0, 1])
        for patch in self.io.mutations:
            self.assertEqual({p["path"] for p in patch if p["op"] == "test"},
                {"/metadata/uid", "/metadata/resourceVersion", "/spec/replicas"})
            self.assertEqual([p["path"] for p in patch if p["op"] != "test"], ["/spec/replicas"])

    def test_other_actor_changes_are_not_overwritten(self):
        for change in ("uid", "template", "replicas"):
            with self.subTest(change=change):
                io = StateIO()
                if change == "uid": io.dep["metadata"]["uid"] = "another"
                if change == "template": io.dep["spec"]["template"]["spec"]["containers"][0]["image"] = "changed"
                if change == "replicas": io.dep["spec"]["replicas"] = 2
                with self.assertRaises(state.SafetyError):
                    state.guarded_scale(io, self.target, self.saved, 1)
                self.assertEqual(io.mutations, [])

    def test_conflict_rereads_before_retry_and_idempotent_restore(self):
        self.io.conflict = True
        state.guarded_scale(self.io, self.target, self.saved, 0)
        self.assertEqual(self.io.mutations[0][1]["value"], "101")
        state.guarded_scale(self.io, self.target, self.saved, 1)
        state.guarded_scale(self.io, self.target, self.saved, 1)
        self.assertEqual(len(self.io.mutations), 2)

    def test_journal_is_durable_and_lock_cannot_be_stolen(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            journal = root / "journal.json"
            state.write_journal(journal, {"saved": self.saved.to_dict(), "run_id": "run"})
            self.assertEqual(json.loads(journal.read_text())["saved"]["uid"], "deployment-uid")
            with state.TargetLock(root / "locks", "target", "run"):
                with self.assertRaises(state.SafetyError):
                    with state.TargetLock(root / "locks", "target", "run-two"):
                        pass
            with state.TargetLock(root / "locks", "target", "run-three"):
                pass

    def test_foreign_host_lock_is_not_assumed_stale(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            lock = state.TargetLock(root, "target", "run")
            lock.path.mkdir(parents=True)
            (lock.path / "owner.json").write_text(json.dumps({"host": "another-host", "pid": 99999999,
                "run_id": "old", "token": "old", "boot": "unknown", "start": "unknown"}))
            with self.assertRaises(state.SafetyError):
                with state.TargetLock(root, "target", "new", recover_run="old"):
                    pass


class ObservationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.io = FixtureIO()
        # Fixture clock is Unix second 1000, not the actual calendar date.
        for data in self.io.inventory.values():
            for p in data.get("pods", []):
                for c in p["status"]["containerStatuses"]:
                    c["state"]["running"]["startedAt"] = "1970-01-01T00:15:00+00:00"
        self.saved = state.snapshot_target(deployment(), [ai_pod()])
        self.target = state.Target()
        self.observer = observation.Observer(self.io, preflight.load_config(None), Path(self.temp.name), self.target, self.saved)

    def window(self, phase="recovered"):
        start = self.io.time()
        for _ in range(7):
            self.observer.sample(phase)
            if self.io.time() < start + 90:
                self.io.sleep(15)
        return self.observer.assess_window(phase, start, self.io.time())

    def test_original_scrapes_and_zero_cpu_establish_coverage(self):
        result = self.window()
        self.assertTrue(result["passed"], result)
        self.assertTrue(self.observer.continuity)

    def test_stale_or_nonfinite_or_missing_series_do_not_pass(self):
        for mode in ("stale", "nonfinite", "missing"):
            with self.subTest(mode=mode):
                self.io.metric_mode = mode
                result = self.window()
                self.assertFalse(result["passed"])

    def test_ai_absence_is_only_expected_during_outage(self):
        data = self.io.inventory["cluster3"]
        data["pods"] = [p for p in data["pods"] if p["metadata"]["name"] != "ai-module-v2"]
        data["deployments"][-1]["spec"]["replicas"] = 0
        result = self.window("outage")
        self.assertTrue(result["passed"], result)
        self.assertEqual(result["ai_status"], "expected-absent")
        recovered = self.observer.assess_window("recovered", result["start"], result["end"])
        self.assertFalse(recovered["passed"])

    def test_reused_pod_name_cannot_borrow_old_instance_samples(self):
        start = self.io.time()
        self.observer.sample("recovered")
        self.io.sleep(15)
        self.io.inventory["cluster3"]["pods"][-1]["metadata"]["uid"] = "replacement-uid"
        self.observer.sample("recovered")
        self.io.sleep(75)
        self.observer.sample("recovered")
        result = self.observer.assess_window("recovered", start, self.io.time())
        self.assertFalse(result["passed"])

    def test_runtime_markers_need_current_instance_order_and_every_replica(self):
        p = ai_pod("new-uid", "ai-new", 1001)
        self.io.runtime_logs = lambda *_: (
            '1970-01-01T00:16:42Z HEADLIGHT_V2_RUNTIME_READY {"bundle_id":"bundle","policy_sha256":"policy","shadow_mode":false,"effective_policy":{"reactive_emergency_enabled":false}}\n'
            '1970-01-01T00:16:43Z HEADLIGHT_V2_DECISION_INTERVAL {"timestamp":1003,"bundle_id":"bundle","shadow_mode":false,"decisions":[]}\n')
        self.io.time = lambda: 1010
        self.observer.expected_identities = {"bundle_id": "bundle", "policy_sha256": "policy"}
        self.assertTrue(self.observer.runtime_recovered([p], 1000))
        self.assertFalse(self.observer.runtime_recovered([p], 1004))
        self.io.runtime_logs = lambda *_: '1970-01-01T00:16:43Z HEADLIGHT_V2_DECISION_INTERVAL {"timestamp":1003}\n'
        self.assertFalse(self.observer.runtime_recovered([p], 1000))

    def test_evidence_limit_leaves_reserved_space_for_recovery(self):
        writer = observation.EvidenceWriter(Path(self.temp.name) / "budget", limit=10, reserve=1000)
        with self.assertRaises(state.SafetyError):
            writer.record("large", {"payload": "too big"})
        writer.record("restore", {"confirmed": True}, essential=True)
        self.assertTrue((Path(self.temp.name) / "budget/restore.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
