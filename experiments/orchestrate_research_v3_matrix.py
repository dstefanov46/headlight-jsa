#!/usr/bin/env python3
"""Dry-run or execute the registered research-v3 primary live matrix."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from experiments.lib.attempt_registry import (
    append_record,
    build_record,
    latest_valid_record,
    read_registry,
    registry_path_from_env,
    retry_decision,
)
from experiments.lib.capacity_contract import contract_path_from_env, validate_capacity_contract
from experiments.lib.config import REPO_ROOT, resolve_run
from experiments.lib.freeze import validate_freeze_manifest
from experiments.lib.protocol import protocol_reference
from experiments.lib.quality import BundleQualityError, performance_outcome, validate_bundle
from experiments.lib.research_v3_matrix import (
    ORDER_RULE,
    enumerate_primary_matrix,
    expected_runtime_seconds,
    matrix_plan_payload,
    validate_primary_matrix,
)


def _run(args: list[str], *, check: bool = False, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    completed = subprocess.run(
        args,
        cwd=REPO_ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
        env=merged_env,
    )
    if check and completed.returncode != 0:
        raise RuntimeError(completed.stdout.strip() or f"command failed: {' '.join(args)}")
    return completed


def git_commit() -> str:
    return _run(["git", "rev-parse", "HEAD"], check=True).stdout.strip()


def git_status_porcelain() -> str:
    return _run(["git", "status", "--porcelain", "--", ".", ":!results"]).stdout


def image_digest(image: str) -> str:
    if not image:
        return ""
    try:
        inspected = _run(["docker", "image", "inspect", image, "--format", "{{index .RepoDigests 0}}"])
    except FileNotFoundError:
        return "docker-unavailable"
    return inspected.stdout.strip() if inspected.returncode == 0 else ""


def environment_snapshot(*, dirty_override: str = "", registry_path: Path | None = None) -> dict[str, Any]:
    images = {
        "ai_module": os.environ.get("HEADLIGHT_AI_IMAGE", "local/headlight-ai-module:dev"),
        "lstm": os.environ.get("HEADLIGHT_LSTM_IMAGE", "local/headlight-lstm:dev"),
        "actions_handler": os.environ.get(
            "HEADLIGHT_ACTIONS_IMAGE",
            "ghcr.io/vidbregar/actions-handler:0.2.0",
        ),
        "locust": os.environ.get("HEADLIGHT_LOCUST_IMAGE", "dstefanov46/locust-test:0.66.0"),
    }
    status = git_status_porcelain()
    return {
        "schema_version": "headlight.research-v3.matrix-environment/v1",
        "captured_at_unix": int(time.time()),
        "commit": git_commit(),
        "protocol": protocol_reference(),
        "dirty_worktree": bool(status.strip()),
        "dirty_status": status.splitlines(),
        "diff_status": status.splitlines(),
        "dirty_override": dirty_override,
        "image_tags": images,
        "image_digests": {name: image_digest(image) for name, image in images.items()},
        "capacity_contract": str(contract_path_from_env()),
        "attempt_registry": str(registry_path or registry_path_from_env()),
    }


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def select_cells(
    cells: list[Any],
    *,
    controllers: str = "",
    workloads: str = "",
    seeds: str = "",
) -> list[Any]:
    controller_filter = {value.strip() for value in controllers.split(",") if value.strip()}
    workload_filter = {value.strip() for value in workloads.split(",") if value.strip()}
    try:
        seed_filter = {int(value.strip()) for value in seeds.split(",") if value.strip()}
    except ValueError as exc:
        raise ValueError(f"invalid --seeds filter: {seeds}") from exc
    known_controllers = {cell.controller for cell in cells}
    known_workloads = {cell.workload for cell in cells}
    known_seeds = {cell.seed for cell in cells}
    unknown_controllers = controller_filter - known_controllers
    unknown_workloads = workload_filter - known_workloads
    unknown_seeds = seed_filter - known_seeds
    if unknown_controllers:
        raise ValueError(f"unknown controller filter: {', '.join(sorted(unknown_controllers))}")
    if unknown_workloads:
        raise ValueError(f"unknown workload filter: {', '.join(sorted(unknown_workloads))}")
    if unknown_seeds:
        raise ValueError(f"unknown seed filter: {', '.join(str(seed) for seed in sorted(unknown_seeds))}")
    selected = [
        cell for cell in cells
        if (not controller_filter or cell.controller in controller_filter)
        and (not workload_filter or cell.workload in workload_filter)
        and (not seed_filter or cell.seed in seed_filter)
    ]
    if not selected:
        raise ValueError("matrix filters selected no cells")
    return selected


def write_plan(
    output_dir: Path,
    *,
    registry: Path,
    dirty_override: str = "",
    selected_cells: list[Any] | None = None,
) -> dict[str, Any]:
    payload = matrix_plan_payload()
    payload["environment"] = environment_snapshot(dirty_override=dirty_override, registry_path=registry)
    if selected_cells is not None:
        payload["selected_cell_count"] = len(selected_cells)
        payload["selected_expected_runtime_seconds"] = sum(cell.total_attempt_seconds for cell in selected_cells)
        payload["selected_cells"] = [cell.to_dict() for cell in selected_cells]
    _write_json(output_dir / "matrix-plan.json", payload)
    return payload


def print_plan(payload: dict[str, Any]) -> None:
    print(f"registered cells: {payload['observed_cell_count']}")
    print(f"expected sequential runtime: {payload['expected_runtime_seconds']}s ({payload['expected_runtime_hours']}h)")
    print(f"order rule: {ORDER_RULE}")
    print("ordinal\tseed\tcontroller\tworkload\trun_config")
    for cell in payload["cells"]:
        print(f"{cell['ordinal']}\t{cell['seed']}\t{cell['controller']}\t{cell['workload']}\t{cell['run_config']}")


def _summary(seed_dir: Path) -> dict[str, Any]:
    import csv

    path = seed_dir / "summaries" / "summary.csv"
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return dict(rows[0]) if rows else {}


def _ceiling(seed_dir: Path) -> dict[str, Any]:
    path = seed_dir / "raw" / "ceiling_binding.json"
    if not path.exists():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def _already_valid(registry: Path, cell: Any) -> bool:
    records = read_registry(registry)
    record = latest_valid_record(records, cell.controller, cell.workload, cell.seed)
    if record is None:
        return False
    evidence = record.get("evidence_paths") or []
    if not evidence:
        return False
    seed_dir = Path(str(evidence[0]))
    try:
        validate_bundle(seed_dir, resolve_run(Path(cell.run_config)), dry_run=False)
    except Exception:
        return False
    return True


def execute_matrix(output_dir: Path, *, registry: Path, dirty_override: str, cells: list[Any]) -> int:
    issues = validate_primary_matrix()
    if issues:
        raise RuntimeError("; ".join(issues))
    status = git_status_porcelain()
    if status.strip() and not dirty_override:
        raise RuntimeError("refusing live matrix execution from a dirty worktree; pass --allow-dirty-with-reason")
    validate_capacity_contract(contract_path_from_env())
    validate_freeze_manifest()
    env_snapshot = environment_snapshot(dirty_override=dirty_override, registry_path=registry)
    _write_json(output_dir / "matrix-execution-environment.json", env_snapshot)
    for cell in cells:
        if _already_valid(registry, cell):
            print(f"skip valid registered cell {cell.controller}/{cell.workload}/seed-{cell.seed}")
            continue
        while True:
            attempt_id = f"{cell.controller}-{cell.workload}-seed-{cell.seed}-{int(time.time())}"
            attempt_output = output_dir / "attempts" / attempt_id
            seed_dir = attempt_output / f"seed-{cell.seed}"
            started = int(time.time())
            print(f"execute {cell.ordinal}/45 {cell.controller}/{cell.workload}/seed-{cell.seed} attempt={attempt_id}")
            completed = _run(
                [
                    sys.executable,
                    str(REPO_ROOT / "experiments" / "run_experiment.py"),
                    "--run",
                    cell.run_config,
                    "--seeds",
                    str(cell.seed),
                ],
                env={"HEADLIGHT_EXPERIMENT_OUTPUT_DIR": str(attempt_output)},
            )
            (attempt_output / "runner-subprocess.log").parent.mkdir(parents=True, exist_ok=True)
            (attempt_output / "runner-subprocess.log").write_text(completed.stdout, encoding="utf-8")
            technical_status = "valid"
            failure_category = ""
            if completed.returncode != 0:
                technical_status = "invalid"
                failure_category = "experiment_runner_failure"
            else:
                try:
                    validate_bundle(seed_dir, resolve_run(Path(cell.run_config)), dry_run=False)
                except BundleQualityError as exc:
                    technical_status = "invalid"
                    failure_category = exc.issues[0].code if exc.issues else "bundle_quality"
                except Exception:
                    technical_status = "invalid"
                    failure_category = "bundle_quality"
            manifest = resolve_run(Path(cell.run_config))
            perf = "not_measured"
            if technical_status == "valid":
                perf = performance_outcome(_summary(seed_dir), manifest["spec"]["run"], _ceiling(seed_dir))
            prior = read_registry(registry)
            decision = retry_decision(
                records=prior,
                controller=cell.controller,
                workload=cell.workload,
                seed=cell.seed,
                technical_status=technical_status,
                performance_status=perf,
                failure_category=failure_category,
            )
            record = build_record(
                attempt_id=attempt_id,
                controller=cell.controller,
                workload=cell.workload,
                seed=cell.seed,
                started_at_unix=started,
                finished_at_unix=int(time.time()),
                technical_status=technical_status,
                performance_status=perf,
                failure_category=failure_category,
                evidence_paths=[str(seed_dir.resolve())],
                capacity_contract_path=contract_path_from_env(),
                retry_allowed=bool(decision["retry_allowed"]),
                retry_rule=str(decision["retry_rule"]),
                retry_decision_value=str(decision["retry_decision"]),
            )
            append_record(registry, record)
            if technical_status == "valid" or decision["retry_decision"] != "retry_same_cell":
                break
            time.sleep(60)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT / "results" / "socc26")
    parser.add_argument("--registry", type=Path, default=None, help="append-only attempt registry path; defaults to attempt-registry.jsonl under --output-dir")
    parser.add_argument("--execute", action="store_true", help="run the live sequential matrix")
    parser.add_argument("--allow-dirty-with-reason", default="", help="required to execute from a dirty worktree")
    parser.add_argument("--controllers", default="", help="comma-separated controller subset")
    parser.add_argument("--workloads", default="", help="comma-separated workload subset")
    parser.add_argument("--seeds", default="", help="comma-separated evaluation seed subset")
    parser.add_argument("--json", action="store_true", help="print dry-run plan JSON")
    args = parser.parse_args()
    output_dir = args.output_dir if args.output_dir.is_absolute() else REPO_ROOT / args.output_dir
    registry = args.registry or registry_path_from_env(output_dir)
    registry = registry if registry.is_absolute() else REPO_ROOT / registry
    cells = enumerate_primary_matrix()
    try:
        selected_cells = select_cells(
            cells,
            controllers=args.controllers,
            workloads=args.workloads,
            seeds=args.seeds,
        )
    except ValueError as exc:
        parser.error(str(exc))
    payload = write_plan(
        output_dir,
        registry=registry,
        dirty_override=args.allow_dirty_with_reason,
        selected_cells=selected_cells,
    )
    if payload["validation_issues"]:
        for issue in payload["validation_issues"]:
            print(f"matrix validation: {issue}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print_plan(payload)
    if not args.execute:
        print("dry run only; pass --execute to run live cells sequentially", file=sys.stderr if args.json else sys.stdout)
        return 0
    return execute_matrix(
        output_dir,
        registry=registry,
        dirty_override=args.allow_dirty_with_reason,
        cells=selected_cells,
    )


if __name__ == "__main__":
    raise SystemExit(main())
