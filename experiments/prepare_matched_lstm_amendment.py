#!/usr/bin/env python3
"""Prepare a provisional LSTM release using development seeds only."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiments.lib.matched_baselines import ROOT, load_comparison_inputs, read_json, sha256
from experiments.lib.matched_lstm_amendment import EXPECTED_CASES, EXPECTED_SEEDS, RETAINED_GATE_IDS, WAIVED_GATES


def tree_hashes(root: Path) -> dict[str, str]:
    return {str(path.relative_to(root)): sha256(path) for path in sorted(root.rglob("*")) if path.is_file()}


def prepare(source: Path, output: Path, amendment_config: Path, parent_protocol: Path) -> dict:
    source, output = source.resolve(), output.resolve()
    report_path = source / "holdout-report.json"
    report = read_json(report_path)
    if report.get("holdout_assessments") != 1 or report.get("qualified") is not False:
        raise ValueError("expected one preserved, failed LSTM holdout assessment")
    failed = [name for name, passed in report.get("gates", {}).items() if not passed]
    if set(failed) != {"latency", "boundary"}:
        raise ValueError(f"unexpected failed holdout gates: {failed}")
    config = read_json(amendment_config)
    if config.get("amendment_id") != "lstm-predictive-gates-waived-v1" or config.get("primary_workloads") != EXPECTED_CASES:
        raise ValueError("unexpected LSTM amendment protocol")
    if config.get("evaluation_seeds") != EXPECTED_SEEDS:
        raise ValueError("unexpected LSTM evaluation seed ownership")
    if not all(report["gates"].get(RETAINED_GATE_IDS[name]) for name in config["retained_holdout_gates"]):
        raise ValueError("a retained LSTM holdout gate failed")

    from headlight.bundle_lstm_matched import MatchedLSTMBundle

    source_bundle = MatchedLSTMBundle.load(source / "lstm-bundle")
    source_policy = Path(load_comparison_inputs(parent_protocol)["live_policy"])
    source_profile = Path(load_comparison_inputs(parent_protocol)["service_profile"])
    output.mkdir(parents=True, exist_ok=True)
    if (output / "lstm-amendment.json").exists():
        from experiments.lib.matched_lstm_amendment import validate_lstm_amendment
        return validate_lstm_amendment(output)
    if not (output / "lstm-bundle").exists():
        shutil.copytree(source / "lstm-bundle", output / "lstm-bundle")
    elif tree_hashes(source / "lstm-bundle") != tree_hashes(output / "lstm-bundle"):
        raise ValueError("existing amendment output has a different LSTM bundle")
    if not (output / "holdout-report.json").exists():
        shutil.copy2(report_path, output / "holdout-report.json")
    elif sha256(output / "holdout-report.json") != sha256(report_path):
        raise ValueError("existing amendment output has a changed holdout report")

    comparison = load_comparison_inputs(parent_protocol)
    comparison.update(cases=EXPECTED_CASES, device="cpu", workers=1, lstm_bundle=str(output / "lstm-bundle"))
    from experiments.lib import matched_preparation
    selected = matched_preparation.search(comparison, output, "lstm", allow_provisional_lstm=True)
    selection_path = output / "lstm-selection.json"
    selection = read_json(selection_path)
    selection.update(
        status="provisional",
        protocol_amendment_id=config["amendment_id"],
        candidate_ids=[row["candidate_id"] for row in selection["candidates"]],
        development_cases=EXPECTED_CASES,
        development_seeds=[711, 712, 713],
        episodes_per_candidate=9,
    )
    selection_path.write_text(json.dumps(selection, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if selected.get("bundle_id") != source_bundle.bundle_id:
        raise ValueError("selected policy is not bound to the preserved source bundle")

    record = {
        "schema_version": "headlight.lstm-selection-amendment-artifact/v1",
        "status": "provisionally-selected",
        "amendment_id": config["amendment_id"],
        "amendment_status": config["amendment_status"],
        "amendment_config_path": str(amendment_config.resolve()),
        "amendment_config_sha256": sha256(amendment_config),
        "parent_protocol_path": str(parent_protocol.resolve()),
        "parent_protocol_sha256": sha256(parent_protocol),
        "source_holdout_report_path": str(report_path),
        "source_holdout_report_sha256": sha256(report_path),
        "original_holdout_gates": report["gates"],
        "original_holdout_metrics": report["metrics"],
        "waived_gates": WAIVED_GATES,
        "retained_holdout_gates": config["retained_holdout_gates"],
        "bundle_id": source_bundle.bundle_id,
        "service_profile_path": str(source_profile.resolve()),
        "service_profile_sha256": sha256(source_profile),
        "live_policy_path": str(source_policy.resolve()),
        "live_policy_sha256": sha256(source_policy),
        "development_cases": EXPECTED_CASES,
        "development_seeds": [711, 712, 713],
        "evaluation_workloads": EXPECTED_CASES,
        "evaluation_seeds": EXPECTED_SEEDS,
        "claim_scope": config["evaluation_decision_rules"]["claim_scope"],
        "artifacts": {
            "holdout-report.json": sha256(output / "holdout-report.json"),
            "lstm-selection.json": sha256(selection_path),
            "lstm-episodes.jsonl": sha256(output / "lstm-episodes.jsonl"),
        },
    }
    amendment_path = output / "lstm-amendment.json"
    with amendment_path.open("x", encoding="utf-8") as stream:
        json.dump(record, stream, indent=2, sort_keys=True)
        stream.write("\n")
    from experiments.lib.matched_lstm_amendment import validate_lstm_amendment
    return validate_lstm_amendment(output)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-preparation", type=Path, default=ROOT / "experiments/assets/matched-baselines-v2")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "results/matched-baselines-v2/lstm-provisional-three-case-001")
    parser.add_argument("--parent-protocol", type=Path, default=ROOT / "experiments/configs/protocols/matched-baselines-v2.json")
    parser.add_argument("--amendment", type=Path, default=ROOT / "experiments/configs/protocols/matched-baselines-v2-lstm-amendment.json")
    parser.add_argument("--dry-run", action="store_true", help="validate prerequisites and describe work without policy search")
    args = parser.parse_args()
    if args.dry_run:
        source = args.source_preparation.resolve()
        report = read_json(source / "holdout-report.json")
        if report.get("holdout_assessments") != 1 or report.get("qualified") is not False:
            raise ValueError("expected one preserved, failed LSTM holdout assessment")
        if {name for name, passed in report.get("gates", {}).items() if not passed} != {"latency", "boundary"}:
            raise ValueError("unexpected LSTM holdout gate failures")
        bundle = __import__("headlight.bundle_lstm_matched", fromlist=["MatchedLSTMBundle"]).MatchedLSTMBundle.load(source / "lstm-bundle")
        print(json.dumps({"execution": False, "policy_candidates": 8, "development_cases": EXPECTED_CASES,
                          "development_seeds": [711, 712, 713], "evaluation_seeds": EXPECTED_SEEDS,
                          "source_bundle_id": bundle.bundle_id, "output_dir": str(args.output_dir.resolve())}, indent=2))
        return 0
    record = prepare(args.source_preparation, args.output_dir, args.amendment, args.parent_protocol)
    print(json.dumps({"status": record["status"], "bundle_id": record["bundle_id"],
                      "output_dir": str(args.output_dir.resolve())}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
