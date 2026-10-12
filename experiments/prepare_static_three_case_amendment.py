#!/usr/bin/env python3
"""Derive a provisional static-14 selection from the amended three-case scope."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiments.lib.matched_baselines import ROOT, load_comparison_inputs, read_json
from experiments.lib.matched_static_amendment import write_static_amendment
from experiments.lib.matched_baselines import select_development_candidate


def build(source: Path, output: Path, amendment_path: Path) -> dict:
    amendment = read_json(amendment_path)
    parent_path = (ROOT / amendment["parent_protocol"]).resolve()
    original_comparison = load_comparison_inputs(parent_path)
    if amendment.get("primary_cases") != ["gradual-ramp", "flash-crowd", "diurnal"]:
        raise ValueError("unexpected amended primary case set")
    if amendment.get("evaluation_seeds") != [101, 102, 103, 104, 105]:
        raise ValueError("unexpected evaluation seed ownership")
    rows = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines() if line.strip()]
    candidates = original_comparison["static_totals"]
    expected_ids = {f"static-{n:02d}" for n in candidates}
    if len(rows) != 96 or {row.get("candidate_id") for row in rows} != expected_ids:
        raise ValueError("source development episodes are incomplete or have unexpected candidates")
    traces: dict[tuple[str, int], str] = {}
    for row in rows:
        key = (str(row["case"]), int(row["seed"]))
        if row.get("failed") or row.get("seed") not in original_comparison["development_seeds"]:
            raise ValueError("source contains a failed episode or unregistered development seed")
        if key in traces and traces[key] != row["exogenous_hash"]:
            raise ValueError("candidate traces differ for a development case/seed")
        traces[key] = row["exogenous_hash"]
    primary_cases = amendment["primary_cases"]
    summaries = []
    for candidate in sorted(expected_ids):
        selected_rows = [r for r in rows if r["candidate_id"] == candidate and r["case"] in primary_cases]
        if len(selected_rows) != len(primary_cases) * len(original_comparison["development_seeds"]):
            raise ValueError(f"incomplete three-case episodes for {candidate}")
        summaries.append({
            "candidate_id": candidate,
            "total_replicas": int(candidate.rsplit("-", 1)[1]),
            "episodes": len(selected_rows),
            **{key: sum(float(row[key]) for row in selected_rows) / len(selected_rows)
               for key in ("success_rate", "request_sla_violation_rate", "mean_pod_count", "migration_proxy")},
        })
    selection = select_development_candidate(summaries)
    if selection.get("candidate_id") != "static-14":
        raise ValueError(f"amended rule selected {selection.get('candidate_id')}, not the user-approved static-14")
    comparison = {
        **original_comparison,
        "cases": primary_cases,
        "protocol_amendment_id": amendment["amendment_id"],
    }
    return write_static_amendment(
        output_dir=output,
        amendment_config=amendment_path,
        parent_protocol=parent_path,
        source_episodes=source,
        service_profile=Path(comparison["service_profile"]),
        selection=selection,
        candidates=summaries,
        comparison=comparison,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-episodes", type=Path, default=ROOT / "experiments/assets/matched-baselines-v2/static-episodes.jsonl")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "results/matched-baselines-v2/static-14-three-case-amendment-001")
    parser.add_argument("--amendment", type=Path, default=ROOT / "experiments/configs/protocols/matched-baselines-v2-static-3case-amendment.json")
    args = parser.parse_args()
    record = build(args.source_episodes.resolve(), args.output_dir.resolve(), args.amendment.resolve())
    print(json.dumps({"status": record["status"], "selected_candidate_id": record["selected_candidate_id"], "output_dir": str(args.output_dir.resolve())}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
