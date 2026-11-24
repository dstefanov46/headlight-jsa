"""Offline safety and orchestration tests for the AI interruption qualification."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import tempfile
import unittest

from experiments.scripts import ai_module_recovery_state as state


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


if __name__ == "__main__":
    unittest.main()
