"""Offline safety and orchestration tests for the AI interruption qualification."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
import hashlib
import shutil
import subprocess
import threading
import time

from experiments.scripts import ai_module_recovery_state as state
from experiments.scripts import ai_module_recovery_observation as observation
from experiments.tests.test_preflight_capture import FixtureIO
from experiments.scripts import preflight_capture as preflight
from experiments.scripts import ai_module_recovery as recovery
from unittest.mock import patch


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


class ScrapeIntervalTests(unittest.TestCase):
    def test_honor_labels_namespace_does_not_hide_target_interval(self):
        labels = {"job": "kubelet", "instance": "node:10250", "namespace": "trainticket",
                  "metrics_path": "/metrics/cadvisor", "service": "kubelet"}
        target = {"labels": dict(labels, namespace="kube-system"), "scrapeInterval": "30s"}
        self.assertEqual(preflight.scrape_interval(labels, [target]), 30)
        self.assertTrue(preflight.assess_samples([[0, 1], [20, 1], [60, 1], [80, 1]],
                                               0, 121, preflight.scrape_interval(labels, [target]))["passed"])

    def test_other_instance_or_ambiguous_interval_is_not_used(self):
        labels = {"job": "kubelet", "instance": "node:10250"}
        self.assertIsNone(preflight.scrape_interval(labels, [
            {"labels": dict(labels, instance="other:10250"), "scrapeInterval": "30s"}]))
        self.assertIsNone(preflight.scrape_interval(labels, [
            {"labels": labels, "scrapeInterval": "30s"},
            {"labels": labels, "scrapeInterval": "60s"}]))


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

    def test_ready_marker_survives_rotation_only_for_same_container_instance(self):
        self.io.time = lambda: 1010
        self.observer.expected_identities = {"bundle_id": "bundle", "policy_sha256": "policy"}
        pod = ai_pod("new", "ai-new", 1001)
        ready = ('1970-01-01T00:16:42Z HEADLIGHT_V2_RUNTIME_READY '
                 '{"bundle_id":"bundle","policy_sha256":"policy","shadow_mode":false,'
                 '"effective_policy":{"reactive_emergency_enabled":false}}\n')
        decision = ('1970-01-01T00:16:43Z {"event":"HEADLIGHT_V2_DECISION_INTERVAL",'
                    '"timestamp":1003,"bundle_id":"bundle","shadow_mode":false,"decisions":[]}\n')
        self.io.runtime_logs = lambda *_: ready
        self.assertFalse(self.observer.runtime_recovered([pod], 1000))
        self.io.runtime_logs = lambda *_: decision
        self.assertTrue(self.observer.runtime_recovered([pod], 1000))
        self.assertEqual(self.observer.runtime_records["new"]["ready_at"], 1002)
        for change in ("uid", "container", "birth", "restore", "policy"):
            with self.subTest(change=change):
                other = copy.deepcopy(pod)
                restored = 1000
                self.observer.expected_identities["policy_sha256"] = "policy"
                if change == "uid":
                    other["metadata"]["uid"] = "another"
                elif change == "container":
                    other["status"]["containerStatuses"][0]["containerID"] = "container://restart"
                elif change == "birth":
                    other["status"]["containerStatuses"][0]["state"]["running"]["startedAt"] = "1970-01-01T00:16:42Z"
                elif change == "restore":
                    restored = 1000.5
                else:
                    self.observer.expected_identities["policy_sha256"] = "different"
                self.assertFalse(self.observer.runtime_recovered([other], restored))

    def test_evidence_limit_leaves_reserved_space_for_recovery(self):
        writer = observation.EvidenceWriter(Path(self.temp.name) / "budget", limit=10, reserve=1000)
        with self.assertRaises(state.SafetyError):
            writer.record("large", {"payload": "too big"})
        writer.record("restore", {"confirmed": True}, essential=True)
        self.assertTrue((Path(self.temp.name) / "budget/restore.jsonl").exists())

    def test_actual_json_event_runtime_output_is_accepted(self):
        self.io.time = lambda: 1010
        self.observer.expected_identities = {"bundle_id": "bundle", "policy_sha256": "policy"}
        self.io.runtime_logs = lambda *_: (
            '1970-01-01T00:16:42Z HEADLIGHT_V2_RUNTIME_READY {"bundle_id":"bundle","policy_sha256":"policy",'
            '"shadow_mode":false,"effective_policy":{"reactive_emergency_enabled":false}}\n'
            '1970-01-01T00:16:43Z {"event":"HEADLIGHT_V2_DECISION_INTERVAL","timestamp":1003,'
            '"bundle_id":"bundle","shadow_mode":false,"decisions":[]}\n')
        self.assertTrue(self.observer.runtime_recovered([ai_pod("new", "ai-new", 1001)], 1000))

    def test_runtime_reports_rejected_decision_without_raw_payload(self):
        self.test_actual_json_event_runtime_output_is_accepted()
        self.io.runtime_logs = lambda *_: (
            '1970-01-01T00:16:44Z {"event":"HEADLIGHT_V2_DECISION_INTERVAL",'
            '"timestamp":999,"bundle_id":"bundle","shadow_mode":false,"decisions":[],"secret":"private-token"}\n')
        self.assertFalse(self.observer.runtime_recovered([ai_pod("new", "ai-new", 1001)], 1000))
        result = self.observer.runtime_records["new"]
        self.assertEqual(result["rejection_reasons"], {"decision-timestamp-out-of-range": 1})
        self.assertNotIn("private-token", json.dumps(result))

    def test_runtime_evidence_retains_only_verified_identity_and_mode_fields(self):
        self.test_actual_json_event_runtime_output_is_accepted()
        result = self.observer.runtime_records["new"]
        self.assertEqual(result["observed_ready"], {"bundle_id": "bundle", "policy_sha256": "policy",
            "actuation": True, "reactive_emergency": False})
        self.assertEqual(result["observed_decision"]["bundle_id"], "bundle")
        self.assertEqual(result["image_ids"]["ai-module-v2"], "sha256:frozen")
        self.assertEqual(result["template_sha256"], self.saved.template_sha256)
        persisted = (Path(self.temp.name) / "runtime.jsonl").read_text()
        self.assertNotIn("effective_policy", persisted)


class RecoveryFixtureIO(FixtureIO, StateIO):
    def __init__(self):
        FixtureIO.__init__(self)
        StateIO.__init__(self)
        self.monotonic = self.time
        self.invalid_during_outage = False
        self.deny_eligibility = False
        self.restore_conflict = False
        self.no_runtime = False
        self.timeout_shutdown = False
        self.timeout_without_apply = False
        self.baseline_failure = False
        self.interrupt_outage = False
        self.final_called = False
        self.preflights = []
        self.inventory["cluster3"]["pods"][-1] = ai_pod(name="ai-module-v2-old")
        for data in self.inventory.values():
            for p in data.get("pods", []):
                for c in p["status"]["containerStatuses"]:
                    c["state"]["running"]["startedAt"] = "1970-01-01T00:15:00Z"

    def kubectl(self, context, *args):
        result = FixtureIO.kubectl(self, context, *args)
        if context == "cluster3" and args[:2] == ("get", "deployments"):
            result["items"] = [self.read_deployment(state.Target()) if d["metadata"]["name"] == "ai-module-v2" else d
                               for d in result["items"]]
        return result

    def list_target_pods(self, target):
        return copy.deepcopy([p for p in self.inventory["cluster3"]["pods"] if p["metadata"]["labels"].get("app") == "ai-module-v2"])

    def eligibility(self, *_):
        if self.deny_eligibility:
            raise state.SafetyError("autoscaler-or-permission-conflict")

    def patch_deployment(self, target, patch):
        desired = patch[-1]["value"]
        if desired == 0 and self.timeout_without_apply:
            raise state.SafetyError("request-timeout")
        if desired and self.restore_conflict:
            self.dep["metadata"]["uid"] = "different-deployment"
            raise state.SafetyError("identity-conflict")
        result = StateIO.patch_deployment(self, target, patch)
        self.dep["status"].update(replicas=desired, readyReplicas=desired, availableReplicas=desired)
        data = self.inventory["cluster3"]
        data["pods"] = [p for p in data["pods"] if p["metadata"]["labels"].get("app") != "ai-module-v2"]
        if desired:
            self.restored_at = self.now
            data["pods"].append(ai_pod("new-pod-uid", "ai-module-v2-new", self.now))
        if not desired and self.timeout_shutdown:
            raise state.SafetyError("request-timeout")
        return result

    def runtime_logs(self, *_):
        if self.no_runtime or not hasattr(self, "restored_at"):
            return ""
        from datetime import datetime, timezone
        t = self.restored_at
        stamp = lambda n: datetime.fromtimestamp(n, timezone.utc).isoformat()
        return (stamp(t) + ' HEADLIGHT_V2_RUNTIME_READY {"bundle_id":"bundle","policy_sha256":"policy",'
            '"shadow_mode":false,"effective_policy":{"reactive_emergency_enabled":false}}\n' +
            stamp(t + 0.1) + ' HEADLIGHT_V2_DECISION_INTERVAL ' + json.dumps({"timestamp": t + .1,
                "bundle_id": "bundle", "shadow_mode": False, "decisions": []}) + '\n')

    def preflight(self, output, config):
        self.preflights.append(str(output))
        if self.baseline_failure and len(self.preflights) == 1:
            return 1
        with patch.object(preflight, "verify_checkout", return_value={"verified": True,
            "bundle_id": "bundle", "policy_sha256": "policy"}):
            # Separate close lifecycle, matching the real transport contract.
            original_close = self.close
            self.close = lambda: None
            try:
                return preflight.run_capture(output, config, self)
            finally:
                self.close = original_close

    def http(self, url, *args, **kwargs):
        old = self.invalid_app
        self.invalid_app = self.invalid_during_outage and self.dep["spec"]["replicas"] == 0
        try:
            return FixtureIO.http(self, url, *args, **kwargs)
        finally:
            self.invalid_app = old

    def sleep(self, seconds):
        FixtureIO.sleep(self, seconds)
        if self.interrupt_outage and self.dep["spec"]["replicas"] == 0:
            self.interrupt_outage = False
            raise KeyboardInterrupt


class QualificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.output = Path(self.temp.name) / "run"
        self.io = RecoveryFixtureIO()
        config = preflight.load_config(None)
        config["duration_seconds"] = 90
        self.options = recovery.Options(output=self.output, config=config, execute=True,
                                        lock_root=Path(self.temp.name) / "locks")

    def run_qualification(self):
        code = recovery.run_qualification(self.options, self.io)
        return code, json.loads((self.output / "summary.json").read_text())

    def test_complete_qualification_restores_original_count_and_runtime(self):
        code, summary = self.run_qualification()
        self.assertEqual(code, 0, summary)
        self.assertTrue(summary["qualification_passed"])
        self.assertTrue(summary["restoration_confirmed"])

        self.assertEqual([p[-1]["value"] for p in self.io.mutations], [0, 1])
        self.assertEqual(len(self.io.preflights), 2)
        events = [json.loads(x) for x in (self.output / "events.jsonl").read_text().splitlines()]
        onset = next(e["timestamp"] for e in events if e["event"] == "outage-confirmed")
        end = next(e["timestamp"] for e in events if e["event"] == "outage-completed")
        self.assertGreaterEqual(end - onset, 90)
        self.assertNotIn("private-token", "".join(p.read_text() for p in self.output.rglob("*") if p.is_file()))

    def test_failed_eligibility_or_baseline_never_scales(self):
        for reason in ("deny_eligibility", "baseline_failure"):
            with self.subTest(reason=reason):
                self.output = Path(self.temp.name) / reason
                self.options.output = self.output
                self.io = RecoveryFixtureIO()
                setattr(self.io, reason, True)
                code, summary = self.run_qualification()
                self.assertEqual(code, 1)
                self.assertEqual(self.io.mutations, [])
                self.assertIsNone(summary["restoration_confirmed"])

    def test_probe_failure_and_interruption_still_restore(self):
        for reason in ("invalid_during_outage", "interrupt_outage", "timeout_shutdown"):
            with self.subTest(reason=reason):
                self.output = Path(self.temp.name) / reason
                self.options.output = self.output
                self.io = RecoveryFixtureIO()
                setattr(self.io, reason, True)
                code, summary = self.run_qualification()
                self.assertEqual(code, 1, summary)
                self.assertEqual(self.io.dep["spec"]["replicas"], 1)
                self.assertTrue(summary["restoration_confirmed"], summary)

    def test_conflict_or_unknown_mutation_outcome_requires_operator_recovery(self):
        for reason in ("restore_conflict", "timeout_without_apply"):
            with self.subTest(reason=reason):
                self.output = Path(self.temp.name) / reason
                self.options.output = self.output
                self.io = RecoveryFixtureIO()
                setattr(self.io, reason, True)
                code, summary = self.run_qualification()
                self.assertEqual(code, 3, summary)
                self.assertFalse(summary["restoration_confirmed"])
                self.assertTrue((self.output / "restoration-journal.json").exists())

    def test_missing_runtime_marker_fails_even_when_replica_ready(self):
        self.io.no_runtime = True
        code, summary = self.run_qualification()
        self.assertEqual(code, 1, summary)
        self.assertTrue(summary["restoration_confirmed"])
        self.assertFalse(summary["checks"].get("runtime-recovery", False))

    def test_explicit_recovery_is_idempotent_and_preserves_original_evidence(self):
        source = Path(self.temp.name) / "interrupted"
        source.mkdir()
        saved = state.snapshot_target(self.io.dep, self.io.list_target_pods(state.Target()))
        state.guarded_scale(self.io, state.Target(), saved, 0)
        journal = {"run_id": "interrupted-run", "target": {"context": "cluster3", "namespace": "trainticket",
            "deployment": "ai-module-v2"}, "saved": saved.to_dict(), "fault_attempted": True,
            "last_mutation": {"desired": 0, "acknowledged": True, "resource_version": "100"}}
        state.write_journal(source / "restoration-journal.json", journal)
        original = (source / "restoration-journal.json").read_bytes()
        self.options.restore_from = source
        for index in range(2):
            self.options.output = Path(self.temp.name) / f"recovery-{index}"
            self.assertEqual(recovery.run_restore(self.options, self.io), 0)
            summary = json.loads((self.options.output / "summary.json").read_text())
            self.assertEqual(summary["operation"], "restore")
            self.assertIsNone(summary["qualification_passed"])
            self.assertTrue(summary["restoration_confirmed"])
        self.assertEqual((source / "restoration-journal.json").read_bytes(), original)
        self.assertEqual([p[-1]["value"] for p in self.io.mutations], [0, 1])

    def test_shutdown_deadline_includes_scale_request_time(self):
        original_patch = self.io.patch_deployment
        original_pods = self.io.list_target_pods
        def patch_deployment(target, patch):
            if patch[-1]["value"] == 0:
                self.io.now += 100
                self.io.terminating_until = self.io.now + 45
            return original_patch(target, patch)
        def pods(target):
            if self.io.dep["spec"]["replicas"] == 0 and self.io.now < self.io.terminating_until:
                p = ai_pod(name="ai-module-v2-terminating")
                p["metadata"]["deletionTimestamp"] = "now"
                return [p]
            return original_pods(target)
        self.io.patch_deployment, self.io.list_target_pods = patch_deployment, pods
        code, summary = self.run_qualification()
        self.assertEqual(code, 1, summary)
        self.assertFalse(summary["checks"].get("fault-verified", False))
        self.assertTrue(summary["restoration_confirmed"])

    def test_lifetime_baseline_rejects_reused_application_pod_before_mutation(self):
        original = observation.Observer.sample
        seen = []
        def sample(observer, phase):
            if phase == "baseline":
                if len(seen) == 1:
                    self.io.inventory["cluster2"]["pods"][0]["metadata"]["uid"] = "new-app-uid"
                seen.append(phase)
            return original(observer, phase)
        with patch.object(observation.Observer, "sample", sample):
            code, summary = self.run_qualification()
        self.assertEqual(code, 1, summary)
        self.assertTrue(seen)
        self.assertEqual(self.io.mutations, [])

    def test_timed_out_worker_cannot_dispatch_after_target_lock_is_released(self):
        self.output.mkdir()
        session = recovery.Session(self.options, self.io)
        session.saved = state.snapshot_target(self.io.dep, self.io.list_target_pods(state.Target()))
        session.journal = {"run_id": session.run_id, "saved": session.saved.to_dict(), "fault_attempted": False}
        entered, release = threading.Event(), threading.Event()
        original = self.io.read_deployment
        def read(target):
            entered.set()
            self.io.now += 2
            if not release.wait(2):
                raise state.SafetyError("fixture-read-timeout")
            return original(target)
        self.io.read_deployment = read
        competing_acquired = []
        def contender():
            entered.wait(1)
            time.sleep(.15)
            try:
                with state.TargetLock(self.options.lock_root, "worker-race", "other"):
                    competing_acquired.append(True)
            except state.SafetyError:
                competing_acquired.append(False)
            finally:
                release.set()
        thread = threading.Thread(target=contender)
        thread.start()
        try:
            with state.TargetLock(self.options.lock_root, "worker-race", session.run_id):
                with self.assertRaises((state.SafetyError, OSError)):
                    session.mutate(0, "shutdown", self.io.monotonic() + 1)
        finally:
            thread.join(3)
            release.set()
            if session.worker:
                session.worker.join(3)
        self.assertEqual(competing_acquired, [False])
        self.assertEqual(self.io.mutations, [])
        self.assertTrue(session.worker_done.is_set())

    def test_evidence_write_error_does_not_release_a_live_mutation_worker(self):
        with patch.object(recovery.Session, "observe", side_effect=OSError("fixture evidence write failed")):
            self.test_timed_out_worker_cannot_dispatch_after_target_lock_is_released()


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_dry_run_never_accesses_live_services_and_checksums_its_plan(self):
        output = self.root / "dry run"
        with patch.object(recovery.RecoveryIO, "kubectl", side_effect=AssertionError("live access")), \
             patch.object(recovery.RecoveryIO, "read_deployment", side_effect=AssertionError("live access")), \
             patch.object(recovery.RecoveryIO, "forward", side_effect=AssertionError("forward")):
            self.assertEqual(recovery.main(["--output", str(output)]), 0)
        summary = json.loads((output / "summary.json").read_text())
        self.assertFalse(summary["executed"])
        self.assertIsNone(summary["qualification_passed"])
        for line in (output / "SHA256SUMS").read_text().splitlines():
            digest, name = line.split("  ", 1)
            self.assertEqual(digest, hashlib.sha256((output / name).read_bytes()).hexdigest())

    def test_recovery_deadline_covers_frozen_model_warmup(self):
        self.assertGreaterEqual(recovery.Options(output=self.root, target=state.Target()).recovery_timeout, 480)
        output = self.root / "warmup"
        self.assertEqual(recovery.main(["--output", str(output), "--recovery-timeout", "480"]), 0)

    def test_invalid_arguments_write_exit_two_and_never_access_live_services(self):
        for index, flags in enumerate((["--outage-seconds", "301"], ["--recovery-timeout", "0"],
            ["--context", "unknown"], ["--deployment", "--bad"], ["--unknown"])):
            output = self.root / f"invalid-{index}"
            with self.subTest(flags=flags), patch.object(recovery, "default_output", return_value=output):
                self.assertEqual(recovery.main(["--output", str(output), *flags]), 2)
                self.assertEqual(json.loads((output / "summary.json").read_text())["exit_code"], 2)

    def test_collision_does_not_overwrite_an_existing_report(self):
        output = self.root / "existing"
        output.mkdir()
        (output / "summary.json").write_text("keep")
        self.assertEqual(recovery.main(["--output", str(output)]), 2)
        self.assertEqual((output / "summary.json").read_text(), "keep")

    def test_restore_without_execute_only_plans_and_preserves_source(self):
        source, output = self.root / "source", self.root / "recovery dry"
        source.mkdir()
        saved = state.snapshot_target(deployment(), [ai_pod()])
        state.write_journal(source / "restoration-journal.json", {"run_id": "old", "saved": saved.to_dict(),
            "target": {"context": "cluster3", "namespace": "trainticket", "deployment": "ai-module-v2"}})
        before = (source / "restoration-journal.json").read_bytes()
        with patch.object(recovery.RecoveryIO, "read_deployment", side_effect=AssertionError("live access")):
            self.assertEqual(recovery.main(["--restore-from", str(source), "--output", str(output)]), 0)
        summary = json.loads((output / "summary.json").read_text())
        self.assertEqual(summary["operation"], "restore")
        self.assertFalse(summary["executed"])
        self.assertIsNone(summary["qualification_passed"])
        self.assertEqual((source / "restoration-journal.json").read_bytes(), before)

    def test_shell_arguments_and_all_exit_statuses(self):
        bash = shutil.which("bash")
        if not bash and os.name == "nt":
            path = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git/bin/bash.exe"
            bash = str(path) if path.exists() else None
        if not bash:
            self.skipTest("Bash unavailable")
        result = subprocess.run([bash, "experiments/tests/test_ai_module_recovery_shell.sh"],
            cwd=recovery.ROOT, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
