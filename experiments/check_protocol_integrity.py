#!/usr/bin/env python3
"""Validate research-v3 protocol, matrix, and offline campaign invariants."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from experiments.lib.protocol import evaluation_seeds, load_protocol, protocol_reference, protocol_timing
from experiments.lib.research_v3_matrix import (
    PRIMARY_MATRIX_CELL_COUNT,
    enumerate_primary_matrix,
    validate_primary_matrix,
)
from experiments.run_offline_ablations import DEFAULT_ABLATION_SEEDS, parse_seeds, plan_payload


def _offline_plan() -> dict[str, object]:
    args = argparse.Namespace(
        dataset=Path("results/calibration/train-ticket-calibration.csv"),
        service_profile=Path("ai-module/configs/service_profiles/advanced-ticket.json"),
        adjacency=Path("results/calibration/static-adjacency.json"),
        epochs=100,
        batch_size=32,
        lookback=24,
        horizon=12,
        learning_rate=0.0003,
        hidden_width=32,
        graph_blocks=2,
        residual_bound=0.3,
        expected_seconds_per_training=900,
    )
    return plan_payload(args, DEFAULT_ABLATION_SEEDS)


def check() -> tuple[dict[str, object], list[str]]:
    protocol = load_protocol()
    issues = validate_primary_matrix()
    cells = enumerate_primary_matrix()
    timing = protocol_timing(protocol)
    if len(cells) != PRIMARY_MATRIX_CELL_COUNT:
        issues.append(f"expected {PRIMARY_MATRIX_CELL_COUNT} cells, found {len(cells)}")
    if len({(cell.controller, cell.workload, cell.seed) for cell in cells}) != PRIMARY_MATRIX_CELL_COUNT:
        issues.append("primary matrix contains duplicate cells")
    diurnal_measurement = int(timing["measurement_seconds"]["diurnal"])
    diurnal_cycle = int(timing["diurnal_cycle_seconds"])
    if diurnal_measurement % diurnal_cycle != 0:
        issues.append("diurnal measurement duration is not an integer multiple of cycle length")
    if diurnal_measurement // diurnal_cycle != int(timing["diurnal_cycle_count"]):
        issues.append("diurnal measurement duration does not contain the registered cycle count")
    offline_seeds = parse_seeds(",".join(str(seed) for seed in DEFAULT_ABLATION_SEEDS))
    if set(offline_seeds) & set(evaluation_seeds(protocol)):
        issues.append("offline ablation seeds overlap evaluation seeds")
    offline = _offline_plan()
    if offline["cell_count"] != len(offline_seeds) * 4:
        issues.append("offline ablation plan has an unexpected cell count")
    return (
        {
            "protocol": protocol_reference(protocol),
            "primary_matrix_cells": len(cells),
            "diurnal_cycle_seconds": diurnal_cycle,
            "diurnal_measurement_seconds": diurnal_measurement,
            "offline_ablation_cells": offline["cell_count"],
            "offline_ablation_seeds": list(offline_seeds),
            "validation_issues": issues,
        },
        issues,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    payload, issues = check()
    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print(f"protocol: {payload['protocol']['version']} {payload['protocol']['hash']}")
        print(f"primary matrix cells: {payload['primary_matrix_cells']}")
        print(f"offline ablation cells: {payload['offline_ablation_cells']}")
        print(f"diurnal: {payload['diurnal_measurement_seconds']}s / {payload['diurnal_cycle_seconds']}s")
    if issues:
        for issue in issues:
            print(f"protocol integrity: {issue}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
