#!/usr/bin/env python3
"""Run one descriptive Headlight/HPA flash crowd pair in a fresh directory.

The default writes an offline plan only. This is not a replacement for the
archived matrix or evidence of host equivalence with the historical runs.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
DEFAULT_CONFIG = ROOT / "results/preflight-ai-restoration/proposed-capture-config.json"
GATEWAY = ROOT / "experiments/configs/gateway-protocols/research-v4-gateway.yaml"
TRACE_HASH = "015943997cc853524e85ae0aeb965bcdf92da58e4d1be2003a0ae6a485f73116"


def save(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def journal(output, event, **fields):
    with (output / "attempts.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"event": event, "timestamp_unix": time.time(), **fields}) + "\n")


def effective_environment(output):
    """Explicit frozen settings. Never serialize inherited credentials."""
    retained = json.loads((ROOT / "experiments/assets/headlight-v2/execution-environment.json").read_text())
    return {
        **retained,
        "HEADLIGHT_CONTROLLER_CONTEXT": "cluster3",
        "HEADLIGHT_NAMESPACE": "trainticket",
        "HEADLIGHT_GATEWAY_PROTOCOL_PATH": str(GATEWAY),
        "HEADLIGHT_EVALUATION_CAPACITY": "4",
        "HEADLIGHT_TRAINTICKET_PATH": "advanced-ticket",
        "HEADLIGHT_TRAINTICKET_RESOURCE_PROFILE": "capacity-vm",
        "HEADLIGHT_TRAINTICKET_MONGO_STORAGE": "image-defined",
        "HEADLIGHT_V2_DISABLE_REACTIVE_EMERGENCY": "1",
        "HEADLIGHT_V2_BUNDLE_DIR": str(ROOT / "results/headlight-v2-live/bundle-full-seed-601"),
        "HEADLIGHT_V2_POLICY_CONFIG": str(ROOT / "experiments/configs/models/headlight-v2-closed-loop-policy.json"),
        "HEADLIGHT_V2_RUNTIME_LOCK": str(ROOT / "experiments/configs/live-v2/runtime-lock.json"),
        "HEADLIGHT_V2_DIAGNOSTIC_DIR": "/artifacts/diagnostics",
        "HEADLIGHT_V2_METRIC_DIAGNOSTICS": "1",
        "HEADLIGHT_PREFLIGHT_ARTIFACT_DIR": str(output / "preflight"),
    }


def make_plan(output, seed, config_path):
    headlight = (ROOT / "experiments/configs/qualification" /
                 f"headlight-v2-emergency-disabled-flash-crowd-seed-{seed}-20261004.yaml"
                 if seed < 104 else ROOT / "experiments/configs/headlight-v2-extension" /
                 f"headlight-v2-emergency-disabled-flash-crowd-seed-{seed}.yaml")
    hpa = ROOT / "experiments/configs/runs/hpa-flash-crowd-multi-cluster-headlight.yaml"
    settings = effective_environment(output)
    return {
        "schema_version": "headlight.revision-measured-pair/v1", "seed": seed,
        "claim_scope": "descriptive-single-pair-not-full-matrix",
        "environment_equivalence_established": False,
        "workload": "flash-crowd", "capacity_users": 4,
        "warmup_seconds": 480, "measurement_seconds": 1200, "sampling_interval_seconds": 15,
        "expected_load_trace_sha256": TRACE_HASH,
        "observation_config": str(config_path), "effective_environment": settings,
        "required_environment": ["KUBECONFIG or HEADLIGHT_KUBECONFIG",
                                 "HEADLIGHT_PREFLIGHT_PROMETHEUS_URL",
                                 "HEADLIGHT_CONTROLLER_PROMETHEUS_URL",
                                 "HEADLIGHT_V2_SHADOW_EVIDENCE (matching frozen bundle)"],
        "missing_environment": [name for name in (
            "HEADLIGHT_PREFLIGHT_PROMETHEUS_URL", "HEADLIGHT_CONTROLLER_PROMETHEUS_URL"
        ) if not os.environ.get(name)] + (
            [] if os.environ.get("KUBECONFIG") or os.environ.get("HEADLIGHT_KUBECONFIG")
            else ["KUBECONFIG or HEADLIGHT_KUBECONFIG"]),
        "arms": [
            {"arm": "headlight-v2", "source_config": str(headlight),
             "source_config_sha256": hashlib.sha256(headlight.read_bytes()).hexdigest(),
             "output": str(output / "headlight-v2"),
             "command": [sys.executable, str(ROOT / "experiments/run_headlight_v2_live.py"),
                         "--run", str(headlight), "--output-dir", str(output / "headlight-v2")]},
            {"arm": "hpa", "source_config": str(hpa),
             "source_config_sha256": hashlib.sha256(hpa.read_bytes()).hexdigest(),
             "output": str(output / "hpa"),
             "command": [sys.executable, str(ROOT / "experiments/run_experiment.py"),
                         "--run", str(hpa), "--seeds", str(seed)]},
        ],
        "limitations": ["One pair supplies descriptive evidence only.",
                        "Native HPA control-plane CPU is shared and cannot be attributed wholly to HPA.",
                        "Forecast, action and workload evidence remain in the original child bundles.",
                        "No inferred measurements replace missing resource samples."],
    }


class RealIO:
    def preflight(self, plan, env, config_path):
        from experiments.scripts.frozen_headlight_v2_source import verify_assets
        verify_assets(ROOT)
        config = json.loads(config_path.read_text(encoding="utf-8"))
        if not isinstance(config.get("prometheus"), list) or not config["prometheus"]:
            raise ValueError("explicit monitoring configuration is required")
        kube = env.get("HEADLIGHT_KUBECONFIG") or env.get("KUBECONFIG")
        if not kube or not Path(kube).is_file():
            raise ValueError("missing configured kubeconfig")
        for name in ("HEADLIGHT_PREFLIGHT_PROMETHEUS_URL", "HEADLIGHT_CONTROLLER_PROMETHEUS_URL"):
            if not env.get(name):
                raise ValueError("missing required environment: " + name)
        evidence = Path(env.get("HEADLIGHT_V2_SHADOW_EVIDENCE", str(
            ROOT / "results/headlight-v2-live/shadow-smoke/shadow-smoke.ok")))
        lock = json.loads((ROOT / "experiments/configs/live-v2/runtime-lock.json").read_text())
        if not evidence.is_file() or "bundle_id=" + lock["bundle"]["bundle_id"] not in evidence.read_text():
            raise ValueError("matching shadow-smoke evidence is required")
        env["KUBECONFIG"] = str(Path(kube).resolve())
        env["HEADLIGHT_V2_SHADOW_EVIDENCE"] = str(evidence.resolve())

    def observe_arm(self, config_path, output_dir, arm, seed):
        from experiments.scripts.revision_observation import observe_arm
        return observe_arm(config_path, output_dir, arm, seed)

    def run(self, command, env, output):
        with (output / "runner.log").open("w", encoding="utf-8") as log:
            return subprocess.run(command, cwd=ROOT, env=env, stdout=log,
                                  stderr=subprocess.STDOUT, check=False).returncode


def validate_arm(output, arm, seed):
    raw = output / f"seed-{seed}" / "raw"
    with (output / f"seed-{seed}/summaries/summary.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if (len(rows) != 1 or rows[0].get("technical_validity") != "valid"
            or rows[0].get("controller") != arm or rows[0].get("seed") != str(seed)
            or rows[0].get("workload") != "flash-crowd"):
        raise ValueError("child did not produce a valid matching workload summary")
    if hashlib.sha256((raw / "load_profile.csv").read_bytes()).hexdigest() != TRACE_HASH:
        raise ValueError("child workload trace differs from frozen flash crowd")
    window = json.loads((raw / "measurement_window.json").read_text())
    if (window.get("warmup_seconds"), window.get("measurement_seconds")) != (480, 1200):
        raise ValueError("child measurement timing differs from predeclared pair")
    if window["finished_at_unix"] - window["started_at_unix"] != 1200:
        raise ValueError("child measurement window is truncated")
    phases = json.loads((raw / "phase_timestamps.json").read_text())
    shutdown = phases.get("controller_shutdown", {})
    return {"summary": rows[0], "measurement_window": window,
            "controller_shutdown_recorded": bool(shutdown.get("finished_at_unix")),
            "observation_summary": str(output / "revision-observation/summary.json")}


def run_pair(output, execute=False, seed=101, config_path=DEFAULT_CONFIG, io=None):
    if type(seed) is not int or seed not in (101, 102, 103, 104, 105):
        raise ValueError("seed must be a frozen evaluation seed 101 through 105")
    output, config_path = Path(output).resolve(), Path(config_path).resolve()
    output.mkdir(parents=True, exist_ok=False)
    journal(output, "attempt-started", seed=seed, execute=execute)
    result = {"status": "incomplete", "seed": seed, "arms": [], "cleanup_verified": True,
              "claim_scope": "descriptive-single-pair-not-full-matrix"}
    stage = "planning"
    try:
        plan = make_plan(output, seed, config_path)
        save(output / "plan.json", plan)
        if not execute:
            result["status"] = "dry-run"
            return result
        io = io or RealIO()
        # Only the declared safe settings are written to plan.json. Inherited
        # credentials are passed to child processes without being serialized.
        env = {**os.environ, **plan["effective_environment"]}
        stage = "preflight"
        io.preflight(plan, env, config_path)
        for arm in plan["arms"]:
            stage = arm["arm"] + ":observation-and-workload"
            arm_output = Path(arm["output"])
            arm_output.mkdir(exist_ok=False)
            save(arm_output / "revision-effective-config.json", {
                "arm": arm["arm"], "seed": seed, "command": arm["command"],
                "actual_output_dir": str(arm_output),
                "source_config": arm["source_config"],
                "source_config_sha256": arm["source_config_sha256"],
                "effective_environment": plan["effective_environment"],
                "warmup_seconds": 480, "measurement_seconds": 1200,
                "sampling_interval_seconds": 15,
                "runner_manifest_output_dir_note": (
                    "The v2 runner retains its frozen output_dir label in manifest.yaml. "
                    "The --output-dir argument above determines the actual fresh destination."
                ) if arm["arm"] == "headlight-v2" else "",
            })
            journal(output, "arm-started", arm=arm["arm"])
            child_env = {**env, "HEADLIGHT_EXPERIMENT_OUTPUT_DIR": str(arm_output)}
            result["cleanup_verified"] = False
            with io.observe_arm(config_path, arm_output, arm["arm"], seed):
                code = io.run(arm["command"], child_env, arm_output)
            journal(output, "arm-finished", arm=arm["arm"], returncode=code)
            observation_path = arm_output / "revision-observation/summary.json"
            observation = json.loads(observation_path.read_text()) if observation_path.is_file() else {}
            result["cleanup_verified"] = observation.get("cleanup_verified") is True
            # Reconcile ownership before starting another controller, including
            # when the first workload failed. Never continue on unknown cleanup.
            if observation.get("cleanup_verified") is not True:
                result["status"] = "restoration-unconfirmed"
                result["unconfirmed_arm"] = arm["arm"]
                raise RuntimeError("arm terminal state could not be verified")
            if code:
                raise RuntimeError(f"{arm['arm']} child failed with return code {code}")
            # Incomplete resource coverage is evidence to retain. Safe cleanup
            # allows collection of the comparator arm without concealing the gap.
            stage = arm["arm"] + ":bundle-validation"
            evidence = validate_arm(arm_output, arm["arm"], seed)
            result["arms"].append({"arm": arm["arm"], **evidence})
        # The observation collector may explicitly verify safe terminal state.
        # A successful child alone cannot establish shutdown or sample coverage.
        complete = True
        cleanup_verified = True
        stage = "pair-validation"
        for arm in result["arms"]:
            path = Path(arm["observation_summary"])
            obs = json.loads(path.read_text()) if path.is_file() else {}
            complete = complete and obs.get("status") == "complete"
            cleanup_verified = cleanup_verified and obs.get("cleanup_verified") is True
        result["status"] = ("incomplete" if not complete else
                            "complete" if cleanup_verified else "restoration-unconfirmed")
    except BaseException as exc:
        result["error_type"] = type(exc).__name__
        result["failure_stage"] = stage
        # Do not copy exception text: external tools can include credential data.
        result["status"] = "incomplete" if result["cleanup_verified"] else "restoration-unconfirmed"
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            result["interrupted"] = True
    finally:
        save(output / "status.json", result)
        journal(output, "attempt-finished", status=result["status"])
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="new directory, never reused")
    parser.add_argument("--execute", action="store_true", help="explicitly run Kubernetes workload")
    parser.add_argument("--seed", type=int, choices=range(101, 106), default=101)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args(argv)
    try:
        result = run_pair(args.output, args.execute, args.seed, args.config)
    except (FileExistsError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps({"status": result["status"], "output": str(args.output.resolve())}))
    return 0 if result["status"] in ("dry-run", "complete") else 1


if __name__ == "__main__":
    raise SystemExit(main())
