"""Registered research-v3 live-matrix enumeration and validation."""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from experiments.lib.config import REPO_ROOT
from experiments.lib.protocol import (
    common_topology,
    evaluation_seeds,
    load_protocol,
    primary_controllers,
    primary_workloads,
    protocol_reference,
    protocol_timing,
    replica_limits,
)
from experiments.scripts.render_minimal_trainticket import render as render_trainticket


RUN_CONFIGS = {
    ("headlight", "gradual-ramp"): "experiments/configs/runs/headlight-gradual-ramp-multi-cluster-headlight.yaml",
    ("headlight", "flash-crowd"): "experiments/configs/runs/headlight-flash-crowd-multi-cluster-headlight.yaml",
    ("headlight", "diurnal"): "experiments/configs/runs/headlight-diurnal-multi-cluster-headlight.yaml",
    ("lstm", "gradual-ramp"): "experiments/configs/runs/lstm-gradual-ramp-multi-cluster-headlight.yaml",
    ("lstm", "flash-crowd"): "experiments/configs/runs/lstm-flash-crowd-multi-cluster-headlight.yaml",
    ("lstm", "diurnal"): "experiments/configs/runs/lstm-diurnal-multi-cluster-headlight.yaml",
    ("threshold", "gradual-ramp"): "experiments/configs/runs/threshold-gradual-ramp-multi-cluster-headlight.yaml",
    ("threshold", "flash-crowd"): "experiments/configs/runs/threshold-flash-crowd-multi-cluster-headlight.yaml",
    ("threshold", "diurnal"): "experiments/configs/runs/threshold-diurnal-multi-cluster-headlight.yaml",
}
PRIMARY_MATRIX_CELL_COUNT = 45
ORDER_RULE = "research-v3/order/v1: seed-specific random.Random(seed) shuffle of controller-workload cells"


@dataclass(frozen=True)
class MatrixCell:
    ordinal: int
    controller: str
    workload: str
    seed: int
    run_config: str
    protocol_hash: str
    measurement_seconds: int
    warmup_seconds: int
    cooldown_seconds: int
    total_attempt_seconds: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "ordinal": self.ordinal,
            "controller": self.controller,
            "workload": self.workload,
            "seed": self.seed,
            "run_config": self.run_config,
            "protocol_hash": self.protocol_hash,
            "measurement_seconds": self.measurement_seconds,
            "warmup_seconds": self.warmup_seconds,
            "cooldown_seconds": self.cooldown_seconds,
            "total_attempt_seconds": self.total_attempt_seconds,
        }


def _manifest_hash(path: Path) -> str:
    manifest = _resolved_manifest(str(path))
    return hashlib.sha256(
        yaml.safe_dump(manifest, sort_keys=True).encode("utf-8")
    ).hexdigest()


def rendered_workload_manifest_hashes(protocol: dict[str, Any] | None = None) -> dict[str, str]:
    topology = common_topology(protocol)
    trainticket_path = str(topology["trainticket_path"])
    resource_profile = str(topology["resource_profile"])
    namespace = str(topology["namespace"])
    data_plane_docs = render_trainticket(
        trainticket_path,
        namespace,
        resource_profile,
        include_policies=False,
    )
    karmada_docs = render_trainticket(
        trainticket_path,
        namespace,
        resource_profile,
        include_policies=True,
    )
    return {
        "trainticket_path": trainticket_path,
        "resource_profile": resource_profile,
        "namespace": namespace,
        "data_plane_no_policies_sha256": hashlib.sha256(
            yaml.safe_dump_all(data_plane_docs, sort_keys=True).encode("utf-8")
        ).hexdigest(),
        "karmada_with_policies_sha256": hashlib.sha256(
            yaml.safe_dump_all(karmada_docs, sort_keys=True).encode("utf-8")
        ).hexdigest(),
    }


@lru_cache(maxsize=1)
def _resolved_manifests_by_name() -> dict[str, dict[str, Any]]:
    from experiments.validate_configs import validate_all

    manifests, _messages = validate_all()
    return {manifest["metadata"]["name"]: manifest for manifest in manifests}


@lru_cache(maxsize=None)
def _resolved_manifest(path_value: str) -> dict[str, Any]:
    path = REPO_ROOT / path_value
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    name = data["metadata"]["name"]
    return _resolved_manifests_by_name()[name]


def enumerate_primary_matrix() -> list[MatrixCell]:
    protocol = load_protocol()
    reference = protocol_reference(protocol)
    timing = protocol_timing(protocol)
    workloads = tuple(primary_workloads(protocol))
    controllers = tuple(primary_controllers(protocol))
    seeds = tuple(evaluation_seeds(protocol))
    cells: list[MatrixCell] = []
    ordinal = 1
    base_pairs = [(controller, workload) for controller in controllers for workload in workloads]
    for seed in seeds:
        seed_pairs = list(base_pairs)
        random.Random(seed).shuffle(seed_pairs)
        for controller, workload in seed_pairs:
            run_config = RUN_CONFIGS[(controller, workload)]
            manifest = _resolved_manifest(run_config)
            run = manifest["spec"]["run"]
            warmup = int(run.get("warmup_seconds", manifest["spec"]["workload"].get("warmup_seconds", 0)))
            measurement = int(run["duration_seconds"])
            cooldown = int(timing["cooldown_seconds"])
            cells.append(
                MatrixCell(
                    ordinal=ordinal,
                    controller=controller,
                    workload=workload,
                    seed=int(seed),
                    run_config=run_config,
                    protocol_hash=reference["hash"],
                    measurement_seconds=measurement,
                    warmup_seconds=warmup,
                    cooldown_seconds=cooldown,
                    total_attempt_seconds=warmup + measurement + cooldown,
                )
            )
            ordinal += 1
    return cells


def expected_runtime_seconds(cells: list[MatrixCell] | None = None) -> int:
    return sum(cell.total_attempt_seconds for cell in (cells or enumerate_primary_matrix()))


def validate_primary_matrix(cells: list[MatrixCell] | None = None) -> list[str]:
    protocol = load_protocol()
    reference = protocol_reference(protocol)
    topology = common_topology(protocol)
    limits = replica_limits(protocol)
    timing = protocol_timing(protocol)
    workload_hashes = rendered_workload_manifest_hashes(protocol)
    selected = cells or enumerate_primary_matrix()
    issues: list[str] = []
    keys = {(cell.controller, cell.workload, cell.seed) for cell in selected}
    expected = {
        (controller, workload, seed)
        for controller in primary_controllers(protocol)
        for workload in primary_workloads(protocol)
        for seed in evaluation_seeds(protocol)
    }
    if len(selected) != PRIMARY_MATRIX_CELL_COUNT or len(keys) != PRIMARY_MATRIX_CELL_COUNT:
        issues.append(f"primary matrix must contain exactly {PRIMARY_MATRIX_CELL_COUNT} unique cells")
    missing = sorted(expected - keys)
    extra = sorted(keys - expected)
    if missing:
        issues.append(f"missing registered cells: {missing}")
    if extra:
        issues.append(f"unexpected cells: {extra}")
    for cell in selected:
        manifest = _resolved_manifest(cell.run_config)
        run = manifest["spec"]["run"]
        if run.get("protocol") != reference:
            issues.append(f"{cell.run_config}: protocol reference mismatch")
        if manifest["spec"]["topology"]["namespace"] != topology["namespace"]:
            issues.append(f"{cell.run_config}: namespace mismatch")
        if list(manifest["spec"]["topology"]["active_clusters"]) != list(topology["active_clusters"]):
            issues.append(f"{cell.run_config}: active cluster mismatch")
        if workload_hashes["trainticket_path"] != topology["trainticket_path"]:
            issues.append(f"{cell.run_config}: TrainTicket path mismatch")
        if workload_hashes["resource_profile"] != topology["resource_profile"]:
            issues.append(f"{cell.run_config}: resource profile mismatch")
        if int(run["duration_seconds"]) != int(timing["measurement_seconds"][cell.workload]):
            issues.append(f"{cell.run_config}: measurement duration mismatch")
        if cell.workload == "diurnal":
            cycle = int(timing["diurnal_cycle_seconds"])
            measurement = int(run["duration_seconds"])
            if measurement % cycle != 0:
                issues.append(f"{cell.run_config}: diurnal measurement is not an integer multiple of cycle length")
            if measurement // cycle != int(timing["diurnal_cycle_count"]):
                issues.append(f"{cell.run_config}: diurnal measured cycle count mismatch")
        manifest_limits = run.get("protocol", {}).get("hash") or reference["hash"]
        if manifest_limits != reference["hash"]:
            issues.append(f"{cell.run_config}: protocol hash mismatch")
        if limits["aggregate_max_replicas_per_service"] != 14:
            issues.append("aggregate replica ceiling must be 14")
        controller = manifest["spec"]["controller"]
        if controller.get("controller") not in {"headlight", "lstm", "threshold"}:
            issues.append(f"{cell.run_config}: primary controller is not part of the shared-path set")
        if controller.get("actuation_path") != "actions-handler":
            issues.append(f"{cell.run_config}: primary controller does not use Actions Handler")
    return issues


def matrix_plan_payload() -> dict[str, Any]:
    cells = enumerate_primary_matrix()
    issues = validate_primary_matrix(cells)
    protocol = load_protocol()
    return {
        "schema_version": "headlight.research-v3.matrix-plan/v1",
        "protocol": protocol_reference(protocol),
        "order_rule": ORDER_RULE,
        "concurrency": "sequential-only",
        "registered_cell_count": PRIMARY_MATRIX_CELL_COUNT,
        "observed_cell_count": len(cells),
        "expected_runtime_seconds": expected_runtime_seconds(cells),
        "expected_runtime_hours": round(expected_runtime_seconds(cells) / 3600.0, 3),
        "capacity_contract_path": protocol["spec"]["capacity_normalization"]["contract_path"],
        "topology": common_topology(protocol),
        "replica_bounds": replica_limits(protocol),
        "rendered_workload_manifest_hashes": rendered_workload_manifest_hashes(protocol),
        "validation_issues": issues,
        "cells": [cell.to_dict() for cell in cells],
    }
