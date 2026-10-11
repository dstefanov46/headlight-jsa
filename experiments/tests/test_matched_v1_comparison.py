from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from experiments.lib.matched_comparison import (
    MatchedComparisonError,
    validate_matched_baseline_pair,
)
from experiments.lib.config import REPO_ROOT, resolve_run
from experiments.lib.gateway_protocol import gateway_protocol_from_env


class MatchedV1ComparisonTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.gateway_reference = {
            "version": "research-v4-gateway-v1",
            "path": "experiments/configs/gateway-protocols/research-v4-gateway.yaml",
            "sha256": "gateway-hash",
            "base_protocol_sha256": "base-hash",
        }
        self.workload = {
            "pattern": "gradual-ramp",
            "duration_seconds": 1200,
            "warmup_seconds": 480,
            "capacity_users": 10,
            "capacity_users_env": "HEADLIGHT_EVALUATION_CAPACITY",
            "locust": {
                "spawn_rate": 15,
                "start_users": "0.2C",
                "end_users": "C",
                "ramp_seconds": 900,
                "hold_seconds": 300,
            },
        }
        self.sla = {
            "p95_latency_ms": 1000,
            "minimum_success_rate": 0.99,
            "max_violation_window_seconds": 60,
        }

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def _source_manifest(self, *, gateway_hash: str = "gateway-hash", split_trace: bool = False, seed: int = 101) -> Path:
        sources = []
        for controller in ("hpa", "keda"):
            output = self.root / controller
            raw = output / f"seed-{seed}" / "raw"
            summary = output / f"seed-{seed}" / "summaries" / "summary.csv"
            raw.mkdir(parents=True)
            summary.parent.mkdir(parents=True)
            baseline_workload = {
                **self.workload,
                "locust": dict(self.workload["locust"]),
            }
            run_manifest = {
                "spec": {
                    "controller": {"controller": controller},
                    "workload": baseline_workload,
                    "run": {
                        "duration_seconds": 1200,
                        "warmup_seconds": 480,
                        "sampling_interval_seconds": 15,
                        "sla": self.sla,
                    },
                }
            }
            (output / "manifest.yaml").write_text(yaml.safe_dump(run_manifest), encoding="utf-8")
            (output / "environment.json").write_text(
                json.dumps({"git_commit": f"{controller}-fixture"}), encoding="utf-8"
            )

            profile = raw / "load_profile.csv"
            # Independent C=4 fixture, pinned to the archived ramp trace hash.
            rows = ["elapsed_seconds,users,spawn_rate\r\n"]
            for elapsed in range(0, 1681, 15):
                progress = min(900, max(0, elapsed - 480)) / 900
                rows.append(f"{elapsed},{round(1 + 3 * progress)},15\r\n")
            profile.write_bytes("".join(rows).encode("utf-8"))
            self.assertEqual(hashlib.sha256(profile.read_bytes()).hexdigest(),
                             "b1a3d85fce1cd8a4ce44bef382794c8c12fcb2647f389ae789a284cc19cb00ca")
            profile_hash = hashlib.sha256(profile.read_bytes()).hexdigest()
            if split_trace and controller == "keda":
                profile.write_text(profile.read_text(encoding="utf-8").replace(",4,15", ",5,15", 1), encoding="utf-8")
                profile_hash = hashlib.sha256(profile.read_bytes()).hexdigest()

            request_events = raw / "request_events.csv"
            request_events.write_text(
                "timestamp,method,endpoint,status,response_time_ms,exception\n"
                "1481,GET,route.list,200,50,\n", encoding="utf-8")
            summary.write_text(
                "seed,controller,workload,technical_validity,performance_outcome\n"
                f"{seed},{controller},gradual-ramp,valid,measured\n",
                encoding="utf-8",
            )
            (raw / "measurement_window.json").write_text(
                json.dumps({"warmup_seconds": 480, "measurement_seconds": 1200,
                            "locust_started_at_unix": 1000,
                            "started_at_unix": 1480, "finished_at_unix": 2680}), encoding="utf-8"
            )
            (raw / "gateway_protocol.json").write_text(
                json.dumps({"reference": {**self.gateway_reference, "sha256": gateway_hash}}), encoding="utf-8"
            )
            (raw / "workload_manifest_hashes.json").write_text("{}", encoding="utf-8")
            (raw / "protocol.json").write_text(
                json.dumps({"protocol": {"version": "research-v3"}}), encoding="utf-8"
            )
            sources.append({
                "controller": controller,
                "seed": seed,
                "workload": "gradual-ramp",
                "load_trace_sha256": profile_hash,
                "output_dir": str(output),
                "measurement_window_json": str(raw / "measurement_window.json"),
                "request_events_csv": str(request_events),
                "summary_csv": str(summary),
                "technical_validity": "valid",
                "performance_outcome": "measured",
            })
        path = self.root / "source-manifest.json"
        path.write_text(json.dumps({"sources": sources}), encoding="utf-8")
        return path

    def _validate(self, path: Path, *, controller: str = "headlight", seed: int = 101) -> dict:
        with patch.dict(os.environ, {"HEADLIGHT_EVALUATION_CAPACITY": "4"}):
            return validate_matched_baseline_pair(
                path,
                controller=controller,
                workload_pattern="gradual-ramp",
                seed=seed,
                capacity=4,
                workload=self.workload,
                measurement_seconds=1200,
                warmup_seconds=480,
                sampling_interval_seconds=15,
                sla=self.sla,
                gateway_reference=self.gateway_reference,
                workload_manifest_hashes={},
            )

    def test_accepts_matching_valid_hpa_and_keda_traces(self) -> None:
        evidence = self._validate(self._source_manifest())
        self.assertEqual(set(evidence["baselines"]), {"hpa", "keda"})
        self.assertEqual(evidence["capacity_users"], 4)

    def test_threshold_accepts_extension_seeds_and_records_comparison_controller(self) -> None:
        evidence = self._validate(self._source_manifest(seed=104), controller="threshold", seed=104)
        self.assertEqual(evidence["comparison_controller"], "threshold")
        self.assertEqual(evidence["seed"], 104)
        self.assertEqual(set(evidence["baselines"]), {"hpa", "keda"})

    def test_threshold_retains_poor_but_valid_baselines(self) -> None:
        path = self._source_manifest(seed=105)
        payload = json.loads(path.read_text())
        for row in payload["sources"]:
            row["performance_outcome"] = "poor_but_valid"
            summary = Path(row["summary_csv"])
            summary.write_text(summary.read_text().replace("valid,measured", "valid,poor_but_valid"))
        path.write_text(json.dumps(payload))
        evidence = self._validate(path, controller="threshold", seed=105)
        self.assertEqual(evidence["seed"], 105)

    def test_threshold_requires_capacity_contract_for_effective_gateway(self) -> None:
        from experiments import run_experiment as runner
        from experiments.lib.capacity_contract import CapacityContractError
        manifest = {"spec": {"controller": {"controller": "threshold"},
                             "workload": self.workload, "run": {}}}
        env = {key: value for key, value in os.environ.items() if key != "HEADLIGHT_CAPACITY_CONTRACT"}
        with patch.dict(os.environ, env, clear=True), patch.object(runner, "GATEWAY_PROTOCOL", {"reference": self.gateway_reference}):
            with patch.object(runner, "validate_capacity_contract", side_effect=[
                CapacityContractError("gateway protocol reference"), ({"selected_capacity": 4}, [])
            ]) as validator:
                with self.assertRaises(CapacityContractError):
                    runner.prepare_capacity_contract(manifest, False, self.root, matched_baselines=True)
                self.assertEqual(validator.call_count, 1)

    def test_rejects_baselines_with_different_gateway_reference(self) -> None:
        with self.assertRaisesRegex(MatchedComparisonError, "gateway protocol"):
            self._validate(self._source_manifest(gateway_hash="different-gateway"))

    def test_rejects_unmatched_load_trace(self) -> None:
        with self.assertRaisesRegex(MatchedComparisonError, "load trace"):
            self._validate(self._source_manifest(split_trace=True))

    def test_rejects_different_rendered_workload_manifests(self) -> None:
        source_path = self._source_manifest()
        payload = json.loads(source_path.read_text(encoding="utf-8"))
        keda_raw = Path(payload["sources"][1]["measurement_window_json"]).parent
        (keda_raw / "workload_manifest_hashes.json").write_text(
            json.dumps({"trainticket_path": "different-workload"}), encoding="utf-8"
        )
        with self.assertRaisesRegex(MatchedComparisonError, "workload manifests"):
            self._validate(source_path)

    def test_rejects_missing_controller_baseline(self) -> None:
        path = self._source_manifest()
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["sources"] = [row for row in payload["sources"] if row["controller"] == "hpa"]
        path.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaisesRegex(MatchedComparisonError, "exactly one HPA and one KEDA"):
            self._validate(path)

    def test_rejects_duplicate_controller_baseline(self) -> None:
        path = self._source_manifest()
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["sources"].append(payload["sources"][0])
        path.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaises(MatchedComparisonError):
            self._validate(path)

    def test_rejects_empty_request_evidence(self) -> None:
        path = self._source_manifest()
        payload = json.loads(path.read_text(encoding="utf-8"))
        Path(payload["sources"][0]["request_events_csv"]).write_text(
            "timestamp,method,endpoint,status,response_time_ms,exception\n", encoding="utf-8")
        with self.assertRaisesRegex(MatchedComparisonError, "request evidence"):
            self._validate(path)

    def test_rejects_wrong_actual_measurement_window(self) -> None:
        path = self._source_manifest()
        payload = json.loads(path.read_text(encoding="utf-8"))
        window_path = Path(payload["sources"][0]["measurement_window_json"])
        window = json.loads(window_path.read_text(encoding="utf-8"))
        window["finished_at_unix"] = 1500
        window_path.write_text(json.dumps(window), encoding="utf-8")
        with self.assertRaisesRegex(MatchedComparisonError, "measured window"):
            self._validate(path)

    def test_rejects_actual_warmup_mismatch(self) -> None:
        path = self._source_manifest()
        payload = json.loads(path.read_text(encoding="utf-8"))
        window_path = Path(payload["sources"][0]["measurement_window_json"])
        window = json.loads(window_path.read_text(encoding="utf-8"))
        window["locust_started_at_unix"] = 1400
        window_path.write_text(json.dumps(window), encoding="utf-8")
        with self.assertRaisesRegex(MatchedComparisonError, "warmup"):
            self._validate(path)

    def test_rejects_mixed_request_artifacts(self) -> None:
        path = self._source_manifest()
        payload = json.loads(path.read_text(encoding="utf-8"))
        row = payload["sources"][0]
        original = Path(row["request_events_csv"])
        foreign = self.root / "another-run" / "request_events.csv"
        foreign.parent.mkdir()
        shutil.copyfile(original, foreign)
        row["request_events_csv"] = str(foreign)
        path.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaisesRegex(MatchedComparisonError, "same seed bundle"):
            self._validate(path)

    def test_rejects_missing_workload_hash_evidence(self) -> None:
        path = self._source_manifest()
        payload = json.loads(path.read_text(encoding="utf-8"))
        raw = Path(payload["sources"][0]["measurement_window_json"]).parent
        (raw / "workload_manifest_hashes.json").unlink()
        with self.assertRaisesRegex(MatchedComparisonError, "workload_manifest_hashes"):
            self._validate(path)

    def test_matched_cli_dry_run_generates_c4_and_persists_mode(self) -> None:
        self._check_matched_cli_dry_run("headlight", 101)

    def test_threshold_cli_dry_run_validates_extension_seed_bundle(self) -> None:
        self._check_matched_cli_dry_run("threshold", 104)

    def _check_matched_cli_dry_run(self, controller: str, seed: int) -> None:
        from experiments.run_experiment import _rendered_workload_hashes
        path = self._source_manifest(seed=seed)
        payload = json.loads(path.read_text(encoding="utf-8"))
        run_path = f"experiments/configs/runs/{controller}-gradual-ramp-multi-cluster-headlight.yaml"
        manifest = resolve_run(Path(run_path))
        with patch.dict(os.environ, {
            "HEADLIGHT_GATEWAY_PROTOCOL_PATH": "experiments/configs/gateway-protocols/research-v4-gateway.yaml"
        }):
            gateway = gateway_protocol_from_env()
        workload_hashes = _rendered_workload_hashes(manifest)
        for row in payload["sources"]:
            raw = Path(row["measurement_window_json"]).parent
            (raw / "gateway_protocol.json").write_text(json.dumps(gateway), encoding="utf-8")
            (raw / "workload_manifest_hashes.json").write_text(json.dumps(workload_hashes), encoding="utf-8")
        output = self.root / "matched-run"
        env = os.environ.copy()
        for key in ("HEADLIGHT_EVALUATION_CAPACITY", "HEADLIGHT_SELECTED_CAPACITY"):
            env.pop(key, None)
        env["HEADLIGHT_GATEWAY_PROTOCOL_PATH"] = "experiments/configs/gateway-protocols/research-v4-gateway.yaml"
        env["HEADLIGHT_EXPERIMENT_OUTPUT_DIR"] = str(output)
        result = subprocess.run(
            [sys.executable, "experiments/run_experiment.py", "--run", run_path,
             "--seeds", str(seed), "--dry-run", "--matched-baseline-manifest", str(path)],
            cwd=REPO_ROOT, env=env, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        raw = output / f"seed-{seed}" / "raw"
        evidence = json.loads((raw / "matched_baseline_comparison.json").read_text(encoding="utf-8"))
        self.assertEqual(hashlib.sha256((raw / "load_profile.csv").read_bytes()).hexdigest(),
                         evidence["load_trace_sha256"])
        saved = yaml.safe_load((output / "manifest.yaml").read_text(encoding="utf-8"))
        self.assertEqual(saved["spec"]["run"]["matched_baseline_manifest"], str(path.resolve()))
        from experiments.lib.quality import BundleQualityError, validate_bundle
        changed = dict(evidence, load_trace_sha256="wrong-trace")
        (raw / "matched_baseline_comparison.json").write_text(json.dumps(changed), encoding="utf-8")
        with self.assertRaisesRegex(BundleQualityError, "matched comparison evidence"):
            validate_bundle(output / f"seed-{seed}", saved, dry_run=True)
        (raw / "matched_baseline_comparison.json").unlink()
        with self.assertRaisesRegex(BundleQualityError, "matched_baseline_comparison"):
            validate_bundle(output / f"seed-{seed}", saved, dry_run=True)

    def test_explicit_capacity_does_not_change_ordinary_shapes_or_environment(self) -> None:
        from experiments.lib.workloads import generate_shape
        with patch.dict(os.environ, {"HEADLIGHT_EVALUATION_CAPACITY": "10"}):
            ordinary = generate_shape(self.workload, 101, 15, 480, 1200)
            matched = generate_shape(self.workload, 101, 15, 480, 1200, capacity_users=4)
            self.assertEqual(max(p.users for p in ordinary), 10)
            self.assertEqual(max(p.users for p in matched), 4)
            self.assertEqual(os.environ["HEADLIGHT_EVALUATION_CAPACITY"], "10")

    def test_capacity_fallback_is_limited_to_matched_default_contract(self) -> None:
        from experiments import run_experiment as runner
        from experiments.lib.capacity_contract import CapacityContractError
        manifest = {"spec": {"controller": {"controller": "headlight"},
                             "workload": self.workload, "run": {}}}
        env = os.environ.copy()
        env.pop("HEADLIGHT_CAPACITY_CONTRACT", None)
        env.pop("HEADLIGHT_EVALUATION_CAPACITY", None)
        contract = {"selected_capacity": 4}
        with patch.dict(os.environ, env, clear=True), patch.object(runner, "GATEWAY_PROTOCOL", {"reference": self.gateway_reference}):
            with patch.object(runner, "validate_capacity_contract", side_effect=[
                CapacityContractError("gateway protocol reference"), (contract, [])
            ]) as validator:
                result = runner.prepare_capacity_contract(manifest, False, self.root, matched_baselines=True)
                self.assertEqual(result, contract)
                self.assertEqual(validator.call_args_list[0].kwargs["expected_gateway_protocol"], self.gateway_reference)
                self.assertIsNone(validator.call_args_list[1].kwargs["expected_gateway_protocol"])
            for matched, explicit in ((False, ""), (True, "explicit-contract.json")):
                os.environ["HEADLIGHT_CAPACITY_CONTRACT"] = explicit
                with patch.object(runner, "validate_capacity_contract", side_effect=CapacityContractError("invalid contract")) as validator:
                    with self.assertRaises(CapacityContractError):
                        runner.prepare_capacity_contract(manifest, False, self.root, matched_baselines=matched)
                    self.assertEqual(validator.call_count, 1)

    def test_matched_capacity_fallback_does_not_accept_invalid_or_non_c4_contract(self) -> None:
        from experiments import run_experiment as runner
        from experiments.lib.capacity_contract import CapacityContractError
        manifest = {"spec": {"controller": {"controller": "headlight"},
                             "workload": self.workload, "run": {}}}
        env = os.environ.copy()
        env.pop("HEADLIGHT_CAPACITY_CONTRACT", None)
        env.pop("HEADLIGHT_EVALUATION_CAPACITY", None)
        with patch.dict(os.environ, env, clear=True), patch.object(runner, "GATEWAY_PROTOCOL", {"reference": self.gateway_reference}):
            for second_result in (CapacityContractError("invalid contract"), ({"selected_capacity": 5}, [])):
                with patch.object(runner, "validate_capacity_contract", side_effect=[
                    CapacityContractError("gateway protocol reference"), second_result
                ]):
                    with self.assertRaises(CapacityContractError):
                        runner.prepare_capacity_contract(manifest, False, self.root, matched_baselines=True)

    def test_unmatched_gateway_live_evaluation_remains_rejected(self) -> None:
        env = os.environ.copy()
        env["HEADLIGHT_GATEWAY_PROTOCOL_PATH"] = "experiments/configs/gateway-protocols/research-v4-gateway.yaml"
        env["HEADLIGHT_EXPERIMENT_OUTPUT_DIR"] = str(self.root / "unmatched")
        result = subprocess.run(
            [sys.executable, "experiments/run_experiment.py", "--run",
             "experiments/configs/runs/headlight-gradual-ramp-multi-cluster-headlight.yaml", "--seeds", "101"],
            cwd=REPO_ROOT, env=env, capture_output=True, text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("research-v4-gateway is exploratory", result.stderr)

    def test_cli_rejects_reused_outputs_and_unsupported_cells_before_writing(self) -> None:
        source = self._source_manifest()
        cases = (
            ("headlight", "101", "occupied", "new and empty"),
            ("headlight", "104", "bad-seed", "only evaluation seeds"),
            ("headlight", "101,101", "duplicate", "must not contain duplicates"),
            ("hpa", "101", "wrong-controller", "only supported for Headlight-v1"),
        )
        occupied = self.root / "occupied"
        occupied.mkdir()
        sentinel = occupied / "retained.txt"
        sentinel.write_text("retain this file", encoding="utf-8")
        for controller, seeds, name, message in cases:
            with self.subTest(name=name):
                output = self.root / name
                env = os.environ.copy()
                env["HEADLIGHT_GATEWAY_PROTOCOL_PATH"] = "experiments/configs/gateway-protocols/research-v4-gateway.yaml"
                env["HEADLIGHT_EXPERIMENT_OUTPUT_DIR"] = str(output)
                result = subprocess.run(
                    [sys.executable, "experiments/run_experiment.py", "--run",
                     f"experiments/configs/runs/{controller}-gradual-ramp-multi-cluster-headlight.yaml",
                     "--seeds", seeds, "--dry-run", "--matched-baseline-manifest", str(source)],
                    cwd=REPO_ROOT, env=env, capture_output=True, text=True,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)
                if name != "occupied":
                    self.assertFalse(output.exists())
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "retain this file")

    def test_matched_preflight_rejects_shadow_and_conflicting_gateway_settings(self) -> None:
        from experiments import run_experiment as runner
        gateway = {"spec": {"load_generator_cluster": "cluster1", "gateway_url": "http://gateway"}}
        invalid = (("HEADLIGHT_SHADOW_MODE", "1", "shadow mode"),
                   ("HEADLIGHT_LOCUST_CLUSTER", "cluster2", "Locust in cluster1"),
                   ("HEADLIGHT_TRAINTICKET_GATEWAY_URL", "http://other", "gateway URL"),
                   ("HEADLIGHT_TRAINTICKET_LOCUST_MODE", "login-route", "Locust mode"))
        valid = {"HEADLIGHT_SHADOW_MODE": "0", "HEADLIGHT_LOCUST_CLUSTER": "cluster1",
                 "HEADLIGHT_TRAINTICKET_GATEWAY_URL": "http://gateway",
                 "HEADLIGHT_TRAINTICKET_LOCUST_MODE": "advanced-ticket",
                 "HEADLIGHT_TRAINTICKET_PATH": "advanced-ticket"}
        with patch.object(runner, "GATEWAY_PROTOCOL", gateway):
            for key, value, message in invalid:
                with self.subTest(key=key), patch.dict(os.environ, {**valid, key: value}):
                    with self.assertRaisesRegex(RuntimeError, message):
                        runner.validate_matched_runtime_settings()

    def test_verifies_deployed_controller_is_active(self) -> None:
        from experiments import run_experiment as runner
        manifest = {"spec": {"topology": {"namespace": "trainticket"}}}
        (self.root / "raw").mkdir()
        deployment = {"spec": {"replicas": 1, "template": {"spec": {"containers": [{
            "name": "ai-module", "image": "headlight-test",
            "env": [{"name": "HEADLIGHT_SHADOW_MODE", "value": "0"}],
        }]}}}, "status": {"availableReplicas": 1}}
        with patch.object(runner, "kubectl_json", return_value=deployment):
            runner.verify_matched_controller_active(manifest, self.root)
            evidence = json.loads((self.root / "raw" / "matched_controller_runtime.json").read_text())
            self.assertTrue(evidence["active_actuation"])
            deployment["spec"]["template"]["spec"]["containers"][0]["env"][0]["value"] = "1"
            with self.assertRaisesRegex(RuntimeError, "active actuation"):
                runner.verify_matched_controller_active(manifest, self.root)
            deployment["spec"]["template"]["spec"]["containers"][0]["env"][0]["value"] = "0"
            deployment["status"]["availableReplicas"] = 0
            with self.assertRaisesRegex(RuntimeError, "available"):
                runner.verify_matched_controller_active(manifest, self.root)

    def test_threshold_runtime_requires_expected_deployed_image_digest(self) -> None:
        from experiments import run_experiment as runner
        manifest = {"spec": {"controller": {"controller": "threshold"}, "topology": {"namespace": "trainticket"}}}
        (self.root / "raw").mkdir()
        image = "local/threshold:source-hash"
        deployment = {"spec": {"replicas": 1, "template": {"spec": {"containers": [{
            "name": "autoscaler", "image": image,
            "env": [{"name": "HEADLIGHT_SHADOW_MODE", "value": "0"}],
        }]}}}, "status": {"availableReplicas": 1}}
        pod = {"metadata": {"name": "threshold-pod"}, "status": {"containerStatuses": [{
            "name": "autoscaler", "ready": True, "imageID": "registry/import@sha256:expected",
        }]}}
        env = {"HEADLIGHT_THRESHOLD_IMAGE": image, "HEADLIGHT_THRESHOLD_IMAGE_ID": "sha256:expected"}
        with patch.dict(os.environ, env), patch.object(runner, "kubectl_json", side_effect=[deployment, {"items": [pod]}]):
            runner.verify_matched_controller_active(manifest, self.root)
        evidence = json.loads((self.root / "raw/matched_controller_runtime.json").read_text())
        self.assertEqual(evidence["pod_images"][0]["image_id"], "registry/import@sha256:expected")
        pod["status"]["containerStatuses"][0]["imageID"] = "registry/import@sha256:other"
        with patch.dict(os.environ, env), patch.object(runner, "kubectl_json", side_effect=[deployment, {"items": [pod]}]):
            with self.assertRaisesRegex(RuntimeError, "image digest"):
                runner.verify_matched_controller_active(manifest, self.root)

    def test_matched_telemetry_requires_full_window_and_actual_warmup(self) -> None:
        from experiments.lib import quality
        raw = self.root / "raw"
        raw.mkdir()
        (raw / "prometheus_range_data.json").write_text("{}", encoding="utf-8")
        run = {"warmup_seconds": 480, "smoke_validation": True, "matched_baseline_manifest": "source.json"}
        summary = {"requests": 1, "first_timestamp": 1480, "last_timestamp": 2680}
        with patch.object(quality, "request_summary", return_value=summary):
            for locust_started, finished in ((1000, 2600), (1400, 2680)):
                with self.subTest(locust_started=locust_started, finished=finished):
                    (raw / "measurement_window.json").write_text(json.dumps({
                        "locust_started_at_unix": locust_started, "started_at_unix": 1480,
                        "finished_at_unix": finished,
                    }), encoding="utf-8")
                    _, issues, _, _ = quality._validate_bundle_telemetry(self.root, run, 1200, 15)
                    self.assertIn("matched_timing", {issue.code for issue in issues})


if __name__ == "__main__":
    unittest.main()
