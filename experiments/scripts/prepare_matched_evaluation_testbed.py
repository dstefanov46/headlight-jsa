#!/usr/bin/env python3
"""Rebuild one idle VM testbed for provisional static or LSTM evaluation."""
from __future__ import annotations

import argparse
import fcntl
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
from datetime import datetime, timezone

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from experiments.lib.matched_baselines import read_json, sha256

TOOLS = ("docker", "kind", "kubectl", "karmadactl", "helm", "istioctl", "jq", "curl", "envsubst")


def preparation_plan(controller: str, state_dir: Path) -> dict:
    state_dir = state_dir.resolve()
    base = ROOT / "results/matched-baselines-v2/testbeds"
    if not state_dir.is_relative_to(base) or state_dir == base:
        raise ValueError(f"state directory must be a subdirectory of {base}")
    return {
        "controller": controller, "state_dir": str(state_dir),
        "rebuilds_clusters": ["karmada-host", "cluster1", "cluster2", "cluster3"],
        "repository_mount": {"hostPath": str(ROOT), "containerPath": str(ROOT), "readOnly": True},
        "resource_profile": "capacity-vm", "workload_capacity": 4,
        "mongo_storage": "image-defined", "gateway_protocol": "research-v4-gateway-v1",
        "creates_lstm_kubeconfig_secret": controller == "lstm",
        "builds_lstm_image": controller == "lstm",
        "launches_policy_search": False, "launches_evaluation": False,
        "required_tools": list(TOOLS),
    }


def mounted_kind_config() -> dict:
    config = yaml.safe_load((ROOT / "experiments/testbed/kind/single-node.yaml").read_text())
    for node in config["nodes"]:
        node.setdefault("extraMounts", []).append({"hostPath": str(ROOT), "containerPath": str(ROOT), "readOnly": True})
    return config


def prepare(controller: str, state_dir: Path) -> None:
    plan = preparation_plan(controller, state_dir)
    state_dir = Path(plan["state_dir"])
    if state_dir.exists():
        raise ValueError("preparation requires a new state directory; existing evidence is preserved")
    missing = [name for name in TOOLS if shutil.which(name) is None]
    if missing:
        raise RuntimeError("install these host tools before preparation: " + ", ".join(missing))
    if not (ROOT / ".venv/bin/python").is_file():
        raise RuntimeError("install the repository .venv before preparation")
    assets = ROOT / "experiments/assets/matched-baselines-v2"
    archive = read_json(assets / "archive-manifest.json")
    for name, digest in archive["files"].items():
        if sha256(assets / name) != digest:
            raise ValueError(f"frozen preparation input hash mismatch: {name}")
    from headlight.bundle_lstm_matched import MatchedLSTMBundle
    if MatchedLSTMBundle.load(assets / "lstm-bundle").bundle_id != archive["lstm_bundle_id"]:
        raise ValueError("frozen LSTM bundle identity mismatch")

    shared_lock = ROOT / "results/headlight-v2-live/qualification-seed102-103-20261004/campaign.lock"
    shared_lock.parent.mkdir(parents=True, exist_ok=True)
    with shared_lock.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("another campaign holds the testbed lock; preparation did nothing") from exc
        state_dir.mkdir(parents=True, exist_ok=False)
        (state_dir / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
        kind_config = state_dir / "kind.yaml"
        kind_config.write_text(yaml.safe_dump(mounted_kind_config(), sort_keys=False))
        runtime = {
            "KUBECONFIG": str(ROOT / ".kube/headlight-testbed.config"),
            "HEADLIGHT_KUBECONFIG": str(ROOT / ".kube/headlight-testbed.config"),
            "HEADLIGHT_INTERNAL_KUBECONFIG": str(ROOT / ".kube/headlight-members-internal.config"),
            "HEADLIGHT_POD_KUBECONFIG": str(ROOT / ".kube/headlight-members-internal.config"),
            "HEADLIGHT_KARMADA_DATA": str(ROOT / ".karmada"),
            "HEADLIGHT_KIND_CONFIG": str(kind_config),
            "HEADLIGHT_PYTHON": str(ROOT / ".venv/bin/python"),
            "HEADLIGHT_TRAINTICKET_PATH": "advanced-ticket",
            "HEADLIGHT_TRAINTICKET_NAMESPACE": "trainticket",
            "HEADLIGHT_TRAINTICKET_RESOURCE_PROFILE": "capacity-vm",
            "HEADLIGHT_TRAINTICKET_MONGO_STORAGE": "image-defined",
            "HEADLIGHT_EVALUATION_CAPACITY": "4",
            "HEADLIGHT_GATEWAY_PROTOCOL_PATH": str(ROOT / "experiments/configs/gateway-protocols/research-v4-gateway.yaml"),
            "HEADLIGHT_CONTROLLER_CONTEXT": "cluster3",
            "HEADLIGHT_V2_PROMETHEUS_CLUSTERS": "cluster2,cluster3",
            "HEADLIGHT_SERVICE_PROFILE_FILE": str(ROOT / "ai-module/configs/service_profiles/advanced-ticket.json"),
            "HEADLIGHT_MATCHED_LIVE_POLICY": str(ROOT / "experiments/configs/models/lstm-matched-live-policy.json"),
            "HEADLIGHT_MATCHED_FREEZE_DIR": str(ROOT / "results/matched-baselines-v2" / (
                "static-14-three-case-amendment-001" if controller == "static" else "lstm-provisional-three-case-001")),
            "HEADLIGHT_MINIMAL_TRAINTICKET_MANIFEST": str(state_dir / "rendered-advanced-ticket.yaml"),
            "HEADLIGHT_PREFLIGHT_ARTIFACT_DIR": str(state_dir / "preflight"),
        }
        env = {key: value for key, value in os.environ.items() if not key.startswith("HEADLIGHT_") and key != "KUBECONFIG"}
        env.update(runtime)
        env["PATH"] = str(ROOT / ".venv/bin") + os.pathsep + env.get("PATH", "")

        def run(command: list[str], **kwargs):
            return subprocess.run(command, cwd=ROOT, env=env, check=True, text=True,
                                  pass_fds=(lock.fileno(),), **kwargs)

        def output(command: list[str]) -> str:
            return run(command, capture_output=True).stdout.strip()

        print("Rebuilding karmada-host, cluster1, cluster2, cluster3 on this VM", flush=True)
        run(["bash", str(ROOT / "experiments/rebuild_local_testbed.sh")])
        run(["bash", str(ROOT / "experiments/install_prometheus_monitoring.sh")])
        run(["bash", str(ROOT / "experiments/scripts/deploy_trainticket_gateway.sh")])
        prometheus = []
        for cluster in ("cluster2", "cluster3"):
            command = ["kubectl", "--context=" + cluster, "-n", "monitoring"]
            run(command + ["patch", "service", "prometheus-kube-prometheus-prometheus", "--type=merge", "-p", '{"spec":{"type":"NodePort"}}'])
            node = json.loads(output(["kubectl", "--context=" + cluster, "get", "nodes", "-o", "json"]))["items"][0]
            address = next(row["address"] for row in node["status"]["addresses"] if row["type"] == "InternalIP")
            service = json.loads(output(command + ["get", "service", "prometheus-kube-prometheus-prometheus", "-o", "json"]))
            port = next(row["nodePort"] for row in service["spec"]["ports"] if row["port"] == 9090)
            url = f"http://{address}:{port}"
            run(["docker", "exec", "cluster3-control-plane", "curl", "-fsS", "--max-time", "10", url + "/-/ready"])
            prometheus.append(url)
        runtime.update(HEADLIGHT_CONTROLLER_PROMETHEUS_URL=",".join(prometheus), HEADLIGHT_PROMETHEUS_URL=",".join(prometheus), HEADLIGHT_PREFLIGHT_PROMETHEUS_URL=",".join(prometheus))

        if controller == "lstm":
            image = "headlight-lstm-matched:preparation"
            run(["docker", "build", "-f", "ai-module/baselines/Dockerfile.lstm-matched", "-t", image, "."])
            run(["kind", "load", "docker-image", image, "--name", "cluster3"])
            runtime["HEADLIGHT_MATCHED_LSTM_IMAGE"] = image
            secret = output(["kubectl", "--context=cluster3", "-n", "trainticket", "create", "secret", "generic", "pod-kubeconfig-trainticket", "--from-file=config=" + runtime["HEADLIGHT_POD_KUBECONFIG"], "--dry-run=client", "-o", "yaml"])
            run(["kubectl", "--context=cluster3", "apply", "-f", "-"], input=secret)
            run(["kubectl", "--context=karmada-host", "-n", "actions-handler-system", "patch", "service", "actions-handler", "--type=merge", "-p", '{"spec":{"type":"NodePort"}}'])
            node = json.loads(output(["kubectl", "--context=karmada-host", "get", "nodes", "-o", "json"]))["items"][0]
            address = next(row["address"] for row in node["status"]["addresses"] if row["type"] == "InternalIP")
            service = json.loads(output(["kubectl", "--context=karmada-host", "-n", "actions-handler-system", "get", "service", "actions-handler", "-o", "json"]))
            port = next(row["nodePort"] for row in service["spec"]["ports"] if row["port"] == 8080)
            runtime["HEADLIGHT_ACTION_HANDLER_URL"] = f"http://{address}:{port}/placements"
            status = output(["docker", "exec", "cluster3-control-plane", "curl", "-sS", "--max-time", "10", "-o", "/dev/null", "-w", "%{http_code}", runtime["HEADLIGHT_ACTION_HANDLER_URL"]])
            # The API registers POST /placements only; GET tests reachability
            # without queuing a placement batch or changing the testbed.
            if status not in {"404", "405"}:
                raise RuntimeError(f"unexpected actions-handler GET response: {status}")

        env.update(runtime)
        run(["bash", str(ROOT / "experiments/scripts/preflight_headlight_v2_vm.sh")])
        lines = ["#!/usr/bin/env bash", "# Generated for this VM testbed; regenerate after any rebuild.",
                 'for matched_name in ${!HEADLIGHT_@}; do unset "$matched_name"; done',
                 "export PATH=" + shlex.quote(str(ROOT / ".venv/bin")) + ':"$PATH"']
        lines.extend("export " + name + "=" + shlex.quote(value) for name, value in sorted(runtime.items()))
        environment_file = state_dir / "campaign-env.sh"
        environment_file.write_text("\n".join(lines) + "\n")
        environment_file.chmod(0o600)
        (state_dir / "preparation.json").write_text(json.dumps({
            **plan, "status": "infrastructure-prepared", "campaign_environment": str(environment_file),
            "policy_selection_and_live_controller_validation_pending": True,
        }, indent=2) + "\n")
        print(f"MATCHED_TESTBED_PREPARED controller={controller} environment={environment_file}", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("controller", choices=("static", "lstm"))
    parser.add_argument("--state-dir", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="print the rebuild plan without writing files or contacting the testbed")
    args = parser.parse_args()
    state = args.state_dir or ROOT / "results/matched-baselines-v2/testbeds" / (args.controller + "-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    if args.dry_run:
        print(json.dumps({"execution": False, **preparation_plan(args.controller, state)}, indent=2))
    else:
        prepare(args.controller, state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
