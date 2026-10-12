"""Validation and cell expansion for the provisional LSTM amendment."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from experiments.lib.matched_baselines import ROOT, read_json, sha256

SCHEMA = "headlight.lstm-selection-amendment-artifact/v1"
EXPECTED_CASES = ["gradual-ramp", "flash-crowd", "diurnal"]
EXPECTED_SEEDS = [101, 102, 103, 104, 105]
WAIVED_GATES = ["candidate_p95_normalized_mae", "boundary_p95_mae_ms"]
WAIVED_GATE_IDS = {"latency", "boundary"}
RETAINED_GATE_IDS = {
    "demand_q50_normalized_mae": "demand",
    "q90_coverage": "coverage",
    "sla_brier_score": "sla",
}


def validate_lstm_amendment(root: Path) -> dict[str, Any]:
    root = root.resolve()
    record = read_json(root / "lstm-amendment.json")
    if record.get("schema_version") != SCHEMA or record.get("status") != "provisionally-selected":
        raise ValueError("unsupported or non-provisional LSTM amendment artifact")
    if record.get("amendment_id") != "lstm-predictive-gates-waived-v1":
        raise ValueError("unexpected LSTM amendment identity")
    if record.get("evaluation_workloads") != EXPECTED_CASES or record.get("evaluation_seeds") != EXPECTED_SEEDS:
        raise ValueError("LSTM amendment evaluation scope mismatch")
    if record.get("waived_gates") != WAIVED_GATES:
        raise ValueError("LSTM amendment waiver scope mismatch")

    protocol = Path(record["amendment_config_path"]).resolve()
    parent = Path(record["parent_protocol_path"]).resolve()
    report = Path(record["source_holdout_report_path"]).resolve()
    if not protocol.is_file() or sha256(protocol) != record.get("amendment_config_sha256"):
        raise ValueError("LSTM amendment configuration identity mismatch")
    if not parent.is_file() or sha256(parent) != record.get("parent_protocol_sha256"):
        raise ValueError("parent protocol identity mismatch")
    if not report.is_file() or sha256(report) != record.get("source_holdout_report_sha256"):
        raise ValueError("original LSTM holdout report identity mismatch")
    config = read_json(protocol)
    if config.get("amendment_id") != record["amendment_id"] or (ROOT / config["parent_protocol"]).resolve() != parent:
        raise ValueError("LSTM amendment config parent/identity mismatch")
    if config.get("primary_workloads") != EXPECTED_CASES or config.get("evaluation_seeds") != EXPECTED_SEEDS:
        raise ValueError("LSTM amendment config scope mismatch")
    if config.get("retained_holdout_gates") != record.get("retained_holdout_gates"):
        raise ValueError("LSTM retained-gate record mismatch")

    holdout = read_json(report)
    if holdout.get("holdout_assessments") != 1 or holdout.get("qualified") is not False:
        raise ValueError("source holdout is not the preserved single failed assessment")
    if {name for name, passed in holdout.get("gates", {}).items() if not passed} != WAIVED_GATE_IDS:
        raise ValueError("source holdout failures differ from the amendment waiver")
    if any(not holdout["gates"].get(RETAINED_GATE_IDS.get(name, "")) for name in config["retained_holdout_gates"]):
        raise ValueError("a retained LSTM holdout gate failed")
    for name, disposition in config["original_holdout_disposition"].items():
        observed = float(holdout["metrics"][name])
        if observed != float(disposition["observed"]):
            raise ValueError(f"LSTM original holdout value mismatch: {name}")

    for name, digest in record.get("artifacts", {}).items():
        artifact = (root / name).resolve()
        if not artifact.is_relative_to(root) or not artifact.is_file() or sha256(artifact) != digest:
            raise ValueError(f"LSTM amendment artifact hash mismatch: {name}")

    selection = read_json(root / "lstm-selection.json")
    if selection.get("status") != "provisional" or selection.get("protocol_amendment_id") != record["amendment_id"]:
        raise ValueError("LSTM selection is not bound to the amendment")
    if selection.get("bundle_id") != record.get("bundle_id"):
        raise ValueError("LSTM selection/bundle binding mismatch")
    selected = selection.get("selected", {})
    if selected.get("candidate_id") not in selection.get("candidate_ids", []):
        raise ValueError("LSTM policy selection is incomplete")
    if (
        selection.get("development_cases") != EXPECTED_CASES
        or selection.get("development_seeds") != [711, 712, 713]
        or selection.get("episodes_per_candidate") != 9
        or selection.get("episode_count") != 72
        or len(selection.get("candidates", [])) != 8
        or any(row.get("episodes") != 9 for row in selection.get("candidates", []))
    ):
        raise ValueError("LSTM development policy selection is incomplete")

    from headlight.bundle_lstm_matched import MatchedLSTMBundle
    bundle = MatchedLSTMBundle.load(root / "lstm-bundle")
    if bundle.bundle_id != record.get("bundle_id"):
        raise ValueError("LSTM bundle identity mismatch")
    profile = Path(record["service_profile_path"]).resolve()
    policy = Path(record["live_policy_path"]).resolve()
    if not profile.is_file() or sha256(profile) != record.get("service_profile_sha256"):
        raise ValueError("LSTM service profile identity mismatch")
    if not policy.is_file() or sha256(policy) != record.get("live_policy_sha256"):
        raise ValueError("LSTM live policy identity mismatch")
    return record


def lstm_amendment_cells(root: Path) -> list[dict[str, Any]]:
    record = validate_lstm_amendment(root)
    return [
        {
            "controller": "lstm-matched",
            "workload": workload,
            "seed": seed,
            "artifact": str(root.resolve() / "lstm-bundle"),
            "amendment": str(root.resolve() / "lstm-amendment.json"),
        }
        for workload in record["evaluation_workloads"]
        for seed in record["evaluation_seeds"]
    ]
