#!/usr/bin/env python3
"""Generate paper-facing CSV artifacts from result bundles."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import sys
from itertools import combinations

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from experiments.validate_configs import REPO_ROOT
from experiments.lib.quality import validate_bundle
from experiments.validate_artifacts import (
    ArtifactValidationError,
    assert_artifacts_not_stale,
    _parse_list,
    _parse_seeds,
    validated_summary_rows,
    write_validation_manifest,
)
from experiments.lib.attempt_registry import read_registry
from experiments.lib.research_v3_matrix import enumerate_primary_matrix


ARTIFACTS = [
    "main_comparison.csv",
    "registered_cells.csv",
    "aggregate_summary.csv",
    "controller_contrasts.csv",
    "invalid_attempts.csv",
    "load_profiles.csv",
    "ablation.csv",
    "migration_offload.csv",
    "overhead.csv",
]


def measured_bundle(bundle_dir: Path) -> bool:
    environment_path = bundle_dir / "environment.json"
    if not environment_path.exists():
        return True
    try:
        environment = json.loads(environment_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return True
    return not environment.get("dry_run", False)


def validate_measured_seed(seed_dir: Path) -> dict:
    bundle_dir = seed_dir.parent
    manifest_path = bundle_dir / "manifest.yaml"
    if not manifest_path.exists():
        raise RuntimeError(f"{seed_dir}: bundle manifest is missing")
    manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    validate_bundle(seed_dir, manifest, dry_run=False)
    return manifest


def summary_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def collect_summaries(results_root: Path, validated_rows: list[dict[str, str]] | None = None) -> list[dict[str, str]]:
    if validated_rows is not None:
        return list(validated_rows)
    rows: list[dict[str, str]] = []
    for path in sorted(results_root.glob("**/seed-*/summaries/summary.csv")):
        if not measured_bundle(path.parents[2]):
            continue
        validate_measured_seed(path.parents[1])
        digest = summary_sha256(path)
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                row["bundle"] = str(path.parents[2].relative_to(results_root))
                row["source_summary_sha256"] = digest
                rows.append(row)
    return rows


PROVENANCE_FIELDS = [
    "source_run",
    "source_bundle",
    "seed",
    "controller",
    "workload",
    "configuration_sha256",
    "commit_hash",
    "validation_status",
    "attempt_id",
]


def provenance(row: dict[str, str]) -> dict[str, str]:
    return {field: row.get(field, "") for field in PROVENANCE_FIELDS}


def seed_dir_from_row(results_root: Path, row: dict[str, str]) -> Path:
    return results_root / row["source_bundle"] / f"seed-{row['seed']}"


def _read_profile_rows(path: Path, metadata: dict[str, str]) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        row.update(metadata)
    return rows


def _collect_validated_load_profiles(results_root: Path, validated_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for validated in validated_rows:
        path = seed_dir_from_row(results_root, validated) / "raw" / "load_profile.csv"
        rows.extend(_read_profile_rows(path, provenance(validated)))
    return rows


def _summary_metadata(path: Path) -> dict[str, str]:
    summary = path / "summaries" / "summary.csv"
    if not summary.exists():
        return {}
    with summary.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        return {}
    return {"controller": rows[0].get("controller", ""), "workload": rows[0].get("workload", "")}


def _collect_discovered_load_profiles(results_root: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for path in sorted(results_root.glob("**/seed-*/raw/load_profile.csv")):
        if not measured_bundle(path.parents[2]):
            continue
        validate_measured_seed(path.parents[1])
        bundle = str(path.parents[2].relative_to(results_root))
        seed = path.parents[1].name.removeprefix("seed-")
        metadata = {"bundle": bundle, "seed": seed, **_summary_metadata(path.parents[1])}
        rows.extend(_read_profile_rows(path, metadata))
    return rows


def collect_load_profiles(results_root: Path, validated_rows: list[dict[str, str]] | None = None) -> list[dict[str, str]]:
    return (
        _collect_validated_load_profiles(results_root, validated_rows)
        if validated_rows is not None
        else _collect_discovered_load_profiles(results_root)
    )


def collect_migration_offload(results_root: Path, validated_rows: list[dict[str, str]] | None = None) -> list[dict[str, str]]:
    if validated_rows is None:
        paths = sorted(results_root.glob("**/seed-*/raw/crp_transitions.json"))
        metadata_by_path = {path: {} for path in paths}
    else:
        paths = [seed_dir_from_row(results_root, row) / "raw" / "crp_transitions.json" for row in validated_rows]
        metadata_by_path = {path: provenance(row) for path, row in zip(paths, validated_rows)}
    return _collect_migration_paths(results_root, paths, metadata_by_path, validated_rows is not None)


def _collect_migration_paths(
    results_root: Path,
    paths: list[Path],
    metadata_by_path: dict[Path, dict[str, str]],
    validated: bool,
) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for path in paths:
        rows.extend(_migration_rows_for_path(results_root, path, metadata_by_path[path], validated))
    return rows


def _migration_rows_for_path(
    results_root: Path,
    path: Path,
    metadata: dict[str, str],
    validated: bool,
) -> list[dict[str, str]]:
    if not validated and not measured_bundle(path.parents[2]):
        return []
    if not validated:
        validate_measured_seed(path.parents[1])
    data = json.loads(path.read_text(encoding="utf-8") or "{}")
    items = data.get("items", []) if isinstance(data, dict) else []
    bundle = str(path.parents[2].relative_to(results_root))
    seed = path.parents[1].name.removeprefix("seed-")
    rows: list[dict[str, str]] = []
    for item in items:
        placements = item.get("spec", {}).get("placements", [])
        service = item.get("metadata", {}).get("name", "")
        rows.append({"bundle": bundle, "seed": seed, "service": service, "metric": "placement_count", "value": str(len(placements)), **metadata})
        rows.extend(
            {"bundle": bundle, "seed": seed, "service": service, "cluster": placement.get("clusterName", ""), "metric": "replicas", "value": str(placement.get("replicas", "")), **metadata}
            for placement in placements
        )
    return rows


def collect_overhead(results_root: Path, validated_rows: list[dict[str, str]] | None = None) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    if validated_rows is None:
        paths = sorted(results_root.glob("**/seed-*/raw/ai_inference_times.csv"))
        metadata_by_path = {path: {} for path in paths}
    else:
        paths = [seed_dir_from_row(results_root, row) / "raw" / "ai_inference_times.csv" for row in validated_rows]
        metadata_by_path = {
            seed_dir_from_row(results_root, row) / "raw" / "ai_inference_times.csv": provenance(row)
            for row in validated_rows
        }
    for path in paths:
        if validated_rows is None:
            if not measured_bundle(path.parents[2]):
                continue
            validate_measured_seed(path.parents[1])
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            values = [float(row["duration_ms"]) for row in reader if row.get("duration_ms")]
        if not values:
            continue
        rows.append(
            {
                "bundle": str(path.parents[2].relative_to(results_root)),
                "seed": path.parents[1].name.removeprefix("seed-"),
                "metric": "ai_inference_duration_ms_mean",
                "value": f"{sum(values) / len(values):.6f}",
                **metadata_by_path[path],
            }
        )
    return rows


def collect_ablation(results_root: Path, validated_rows: list[dict[str, str]] | None = None) -> list[dict[str, str]]:
    return [
        row
        for row in collect_summaries(results_root, validated_rows)
        if any(token in row.get("bundle", "") for token in ["no-attention", "no-graph", "static-adjacency"])
        or any(token in row.get("source_bundle", "") for token in ["no-attention", "no-graph", "static-adjacency"])
    ]


PAPER_METRICS = [
    "success_rate",
    "successful_throughput_rps",
    "offered_throughput_rps",
    "p50_latency_ms",
    "p95_latency_ms",
    "p99_latency_ms",
    "sla_violation_rate",
    "cpu_seconds",
    "pod_seconds",
    "action_churn",
]


def _float_or_none(value: object) -> float | None:
    try:
        parsed = float(str(value))
    except (TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) else None


def _median(values: list[float]) -> float:
    ordered = sorted(values)
    midpoint = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[midpoint]
    return (ordered[midpoint - 1] + ordered[midpoint]) / 2.0


def _t_critical_95(df: int) -> float:
    return {
        1: 12.706,
        2: 4.303,
        3: 3.182,
        4: 2.776,
        5: 2.571,
        6: 2.447,
        7: 2.365,
        8: 2.306,
        9: 2.262,
    }.get(df, 1.96)


def _mean_ci(values: list[float]) -> tuple[float, str, str]:
    average = sum(values) / len(values)
    if len(values) < 2:
        return average, "", ""
    variance = sum((value - average) ** 2 for value in values) / (len(values) - 1)
    margin = _t_critical_95(len(values) - 1) * math.sqrt(variance / len(values))
    return average, f"{average - margin:.8g}", f"{average + margin:.8g}"


def collect_aggregate_summary(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    grouped: dict[tuple[str, str, str], list[float]] = {}
    for row in rows:
        for metric in PAPER_METRICS:
            value = _float_or_none(row.get(metric))
            if value is not None:
                grouped.setdefault((row["controller"], row["workload"], metric), []).append(value)
    output: list[dict[str, str]] = []
    for (controller, workload, metric), values in sorted(grouped.items()):
        average, low, high = _mean_ci(values)
        output.append(
            {
                "controller": controller,
                "workload": workload,
                "metric": metric,
                "independent_unit": "seed_run",
                "n_seed_runs": str(len(values)),
                "mean": f"{average:.8g}",
                "median": f"{_median(values):.8g}",
                "ci95_low": low,
                "ci95_high": high,
                "claim": "descriptive-only; no strong significance claim from five runs",
            }
        )
    return output


def collect_controller_contrasts(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    by_key: dict[tuple[str, str, int], dict[str, str]] = {
        (row["controller"], row["workload"], int(row["seed"])): row for row in rows
    }
    controllers = sorted({row["controller"] for row in rows})
    workloads = sorted({row["workload"] for row in rows})
    seeds = sorted({int(row["seed"]) for row in rows})
    output: list[dict[str, str]] = []
    for workload in workloads:
        for left, right in combinations(controllers, 2):
            for metric in PAPER_METRICS:
                differences: list[float] = []
                paired_seeds: list[int] = []
                for seed in seeds:
                    left_value = _float_or_none(by_key.get((left, workload, seed), {}).get(metric))
                    right_value = _float_or_none(by_key.get((right, workload, seed), {}).get(metric))
                    if left_value is None or right_value is None:
                        continue
                    differences.append(right_value - left_value)
                    paired_seeds.append(seed)
                if not differences:
                    continue
                average, low, high = _mean_ci(differences)
                output.append(
                    {
                        "workload": workload,
                        "left_controller": left,
                        "right_controller": right,
                        "difference_direction": "right_minus_left",
                        "metric": metric,
                        "independent_unit": "paired_seed_run",
                        "paired_seed_count": str(len(differences)),
                        "paired_seeds": ",".join(str(seed) for seed in paired_seeds),
                        "mean_paired_difference": f"{average:.8g}",
                        "median_paired_difference": f"{_median(differences):.8g}",
                        "ci95_low": low,
                        "ci95_high": high,
                        "claim": "descriptive-only; no strong significance claim from five runs",
                    }
                )
    return output


def collect_registered_cells(results_root: Path, rows: list[dict[str, str]]) -> list[dict[str, str]]:
    observed = {
        (row["controller"], row["workload"], int(row["seed"])): row for row in rows
    }
    registry_path = results_root / "attempt-registry.jsonl"
    attempts_by_cell: dict[tuple[str, str, int], list[dict[str, object]]] = {}
    if registry_path.exists():
        for record in read_registry(registry_path):
            key = (str(record["controller"]), str(record["workload"]), int(record["seed"]))
            attempts_by_cell.setdefault(key, []).append(record)
    output: list[dict[str, str]] = []
    for cell in enumerate_primary_matrix():
        key = (cell.controller, cell.workload, cell.seed)
        row = observed.get(key)
        attempts = attempts_by_cell.get(key, [])
        invalid = [attempt for attempt in attempts if attempt.get("technical_status") != "valid"]
        output.append(
            {
                "ordinal": str(cell.ordinal),
                "controller": cell.controller,
                "workload": cell.workload,
                "seed": str(cell.seed),
                "run_config": cell.run_config,
                "protocol_hash": cell.protocol_hash,
                "capacity_contract_required": "true",
                "status": "validated" if row else "pending_measurements",
                "attempt_count": str(len(attempts)),
                "invalid_attempt_count": str(len(invalid)),
                "validated_attempt_id": row.get("attempt_id", "") if row else "",
                "source_summary_sha256": row.get("source_summary_sha256", "") if row else "",
            }
        )
    return output


def collect_invalid_attempts(results_root: Path) -> list[dict[str, str]]:
    registry_path = results_root / "attempt-registry.jsonl"
    if not registry_path.exists():
        return []
    rows: list[dict[str, str]] = []
    for record in read_registry(registry_path):
        if record.get("technical_status") == "valid":
            continue
        rows.append(
            {
                "attempt_id": str(record.get("attempt_id", "")),
                "controller": str(record.get("controller", "")),
                "workload": str(record.get("workload", "")),
                "seed": str(record.get("seed", "")),
                "started_at_unix": str(record.get("started_at_unix", "")),
                "finished_at_unix": str(record.get("finished_at_unix", "")),
                "commit": str(record.get("commit", "")),
                "protocol_hash": str(record.get("protocol_hash", "")),
                "capacity_contract_hash": str(record.get("capacity_contract_hash", "")),
                "model_hash": str(record.get("model_hash", "")),
                "policy_hash": str(record.get("policy_hash", "")),
                "technical_status": str(record.get("technical_status", "")),
                "performance_status": str(record.get("performance_status", "")),
                "failure_category": str(record.get("failure_category", "")),
                "evidence_paths": json.dumps(record.get("evidence_paths") or [], sort_keys=True),
                "retry_allowed": str(record.get("retry_allowed", "")),
                "retry_rule": str(record.get("retry_rule", "")),
                "retry_decision": str(record.get("retry_decision", "")),
                "superseding_attempt_id": str(record.get("superseding_attempt_id", "")),
            }
        )
    return rows


def _attempt_accounting(results_root: Path) -> dict[str, object]:
    registry_path = results_root / "attempt-registry.jsonl"
    accounting: dict[str, object] = {
        "registry_used": registry_path.exists(),
        "total_attempts": 0,
        "technically_valid_attempts": 0,
        "technically_invalid_attempts": 0,
        "invalid_attempts_by_category": {},
    }
    if not registry_path.exists():
        return accounting
    records = read_registry(registry_path)
    accounting["total_attempts"] = len(records)
    accounting["technically_valid_attempts"] = sum(1 for record in records if record.get("technical_status") == "valid")
    accounting["technically_invalid_attempts"] = sum(1 for record in records if record.get("technical_status") != "valid")
    invalid_by_category: dict[str, int] = {}
    for record in records:
        if record.get("technical_status") == "valid":
            continue
        category = str(record.get("failure_category") or "unknown")
        invalid_by_category[category] = invalid_by_category.get(category, 0) + 1
    accounting["invalid_attempts_by_category"] = invalid_by_category
    return accounting


def placeholder_validation(results_root: Path, issues: list[dict[str, str]]) -> dict[str, object]:
    return {
        "schema_version": "headlight.artifact-validation/v1",
        "validation_status": "pending_measurements",
        "results_root": str(results_root.relative_to(REPO_ROOT) if results_root.is_relative_to(REPO_ROOT) else results_root),
        "source_digest": "pending",
        "validated_rows": 0,
        "matrix": [],
        "attempt_accounting": _attempt_accounting(results_root),
        "placeholder_reason": "no technically valid measurements available yet",
        "validation_issues": issues,
    }


def write_csv(path: Path, rows: list[dict[str, str]], default_fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(default_fields + [field for row in rows for field in row.keys()]))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate paper CSV artifacts")
    parser.add_argument("--results-root", default="results/socc26")
    parser.add_argument("--output-dir", default="results/socc26/artifacts")
    parser.add_argument("--replace-stale-artifacts", action="store_true")
    parser.add_argument("--allow-incomplete-matrix", action="store_true")
    parser.add_argument("--controllers", help="Comma-separated controller filter")
    parser.add_argument("--workloads", help="Comma-separated workload filter")
    parser.add_argument("--seeds", help="Comma-separated seed filter")
    args = parser.parse_args()
    results_root = REPO_ROOT / args.results_root
    output_dir = REPO_ROOT / args.output_dir
    try:
        rows, validation = validated_summary_rows(
            results_root,
            controllers=_parse_list(args.controllers),
            workloads=_parse_list(args.workloads),
            seeds=_parse_seeds(args.seeds),
            require_complete_matrix=not args.allow_incomplete_matrix,
        )
        assert_artifacts_not_stale(
            output_dir,
            validation["source_digest"],
            replace_stale=args.replace_stale_artifacts,
        )
    except ArtifactValidationError as exc:
        issue_codes = {issue["code"] for issue in exc.issues}
        if args.allow_incomplete_matrix and issue_codes <= {"missing_runs", "incomplete_matrix"}:
            rows = []
            validation = placeholder_validation(results_root, exc.issues)
        else:
            for issue in exc.issues:
                location = f" ({issue['path']})" if "path" in issue else ""
                print(f"{issue['code']}: {issue['message']}{location}", file=sys.stderr)
            return 1
    if not rows and (output_dir / "artifact_validation_manifest.json").exists() and not args.replace_stale_artifacts:
        print(
            "stale_generated_artifacts: existing generated artifacts would be replaced by placeholder outputs; "
            "rerun with --replace-stale-artifacts after reviewing the changed inputs",
            file=sys.stderr,
        )
        return 1
    write_csv(
        output_dir / "main_comparison.csv",
        rows,
        [
            "source_run",
            "source_bundle",
            "seed",
            "controller",
            "workload",
            "configuration_sha256",
            "commit_hash",
            "validation_status",
            "attempt_id",
            "total_requests",
            "successful_requests",
            "failed_requests",
            "success_rate",
            "successful_throughput_rps",
            "offered_throughput_rps",
            "p50_latency_ms",
            "sla_violation_rate",
            "timeout_count",
            "exception_count",
            "http_status_distribution",
            "excess_response_time_seconds",
            "cpu_seconds",
            "mean_pod_count",
            "pod_seconds",
            "p95_latency_ms",
            "p99_latency_ms",
            "technical_validity",
            "performance_outcome",
            "invalidity_reason",
            "retry_allowed",
            "retry_rule",
        ],
    )
    write_csv(
        output_dir / "registered_cells.csv",
        collect_registered_cells(results_root, rows),
        [
            "ordinal",
            "controller",
            "workload",
            "seed",
            "run_config",
            "protocol_hash",
            "capacity_contract_required",
            "status",
            "attempt_count",
            "invalid_attempt_count",
            "validated_attempt_id",
            "source_summary_sha256",
        ],
    )
    write_csv(
        output_dir / "aggregate_summary.csv",
        collect_aggregate_summary(rows),
        [
            "controller",
            "workload",
            "metric",
            "independent_unit",
            "n_seed_runs",
            "mean",
            "median",
            "ci95_low",
            "ci95_high",
            "claim",
        ],
    )
    write_csv(
        output_dir / "controller_contrasts.csv",
        collect_controller_contrasts(rows),
        [
            "workload",
            "left_controller",
            "right_controller",
            "difference_direction",
            "metric",
            "independent_unit",
            "paired_seed_count",
            "paired_seeds",
            "mean_paired_difference",
            "median_paired_difference",
            "ci95_low",
            "ci95_high",
            "claim",
        ],
    )
    write_csv(
        output_dir / "invalid_attempts.csv",
        collect_invalid_attempts(results_root),
        [
            "attempt_id",
            "controller",
            "workload",
            "seed",
            "started_at_unix",
            "finished_at_unix",
            "commit",
            "protocol_hash",
            "capacity_contract_hash",
            "model_hash",
            "policy_hash",
            "technical_status",
            "performance_status",
            "failure_category",
            "evidence_paths",
            "retry_allowed",
            "retry_rule",
            "retry_decision",
            "superseding_attempt_id",
        ],
    )
    write_csv(output_dir / "load_profiles.csv", collect_load_profiles(results_root, rows), [*PROVENANCE_FIELDS, "elapsed_seconds", "users", "spawn_rate"])
    write_csv(output_dir / "ablation.csv", collect_ablation(results_root, rows), [*PROVENANCE_FIELDS, "metric", "value"])
    write_csv(output_dir / "migration_offload.csv", collect_migration_offload(results_root, rows), [*PROVENANCE_FIELDS, "service", "cluster", "metric", "value"])
    write_csv(output_dir / "overhead.csv", collect_overhead(results_root, rows), [*PROVENANCE_FIELDS, "metric", "value"])
    write_validation_manifest(output_dir, validation)
    display = output_dir.relative_to(REPO_ROOT) if output_dir.is_relative_to(REPO_ROOT) else output_dir
    print(f"wrote artifacts: {display}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
