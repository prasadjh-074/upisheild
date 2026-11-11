#!/usr/bin/env python3
"""Development-only model comparison; reads train/validation rows, never test rows."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import polars as pl
from lightgbm import LGBMClassifier, Booster
from sklearn.metrics import average_precision_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml"))
from analyze_case_workload import build_cases, select_top_cases  # noqa: E402

FEATURE_COLUMNS = [
    "TxAmount", "Sender_InAmt24h", "Sender_OutAmt24h",
    "Sender_InPeerDegree24h", "Sender_OutPeerDegree24h",
    "Sender_PassRatio24h", "Sender_HoldMins24h",
    "Receiver_InAmt24h", "Receiver_OutAmt24h",
    "Receiver_InPeerDegree24h", "Receiver_OutPeerDegree24h", "Rule_Hit",
]
MAPPING_COLUMNS = [
    "EventTimePosition", "SourceRowPosition", "Timestamp", "FromID", "ToID", "Is_Laundering",
]
BUDGETS = (50, 100, 250, 500)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def nearest_timestamp_boundary(timestamps: np.ndarray, target: int, lower: int, upper: int) -> int:
    boundaries = np.flatnonzero(timestamps[1:] != timestamps[:-1]) + 1
    boundaries = boundaries[(boundaries >= lower) & (boundaries <= upper)]
    if not boundaries.size:
        raise ValueError("could not create an internal split without breaking an equal-timestamp group")
    return int(boundaries[np.argmin(np.abs(boundaries - target))])


def load_development_rows(feature_path: Path, mapping_path: Path, manifest_path: Path):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    split = manifest["split_ranges"]
    train_end = int(split["train"]["event_time_position_end_exclusive"])
    validation_end = int(split["validation"]["event_time_position_end_exclusive"])
    columns = ["Timestamp", "Is_Laundering", *FEATURE_COLUMNS]
    frame = pl.read_csv(
        feature_path,
        columns=columns,
        n_rows=validation_end,
        infer_schema_length=10_000,
        schema_overrides={"Timestamp": pl.Int64, "Is_Laundering": pl.Int8},
    )
    if frame.height != validation_end:
        raise ValueError("feature file ended before the validation boundary")
    x = frame.select(FEATURE_COLUMNS).to_numpy().astype(np.float32, copy=False)
    labels = frame["Is_Laundering"].to_numpy().astype(np.int8, copy=False)
    timestamps = frame["Timestamp"].to_numpy().astype(np.int64, copy=False)

    mapping = pl.read_csv(
        mapping_path,
        columns=MAPPING_COLUMNS,
        n_rows=validation_end,
        infer_schema_length=10_000,
        schema_overrides={
            "EventTimePosition": pl.Int64, "SourceRowPosition": pl.Int64,
            "Timestamp": pl.Int64, "FromID": pl.UInt32, "ToID": pl.UInt32,
            "Is_Laundering": pl.Int8,
        },
    )
    if mapping.height != validation_end:
        raise ValueError("mapping file ended before the validation boundary")
    positions = mapping["EventTimePosition"].to_numpy().astype(np.int64, copy=False)
    if not np.array_equal(positions, np.arange(validation_end, dtype=np.int64)):
        raise ValueError("event-time positions are not contiguous")
    if not np.array_equal(timestamps, mapping["Timestamp"].to_numpy()):
        raise ValueError("feature and mapping timestamps differ")
    if not np.array_equal(labels, mapping["Is_Laundering"].to_numpy()):
        raise ValueError("feature and mapping labels differ")
    if np.any(timestamps[1:] < timestamps[:-1]):
        raise ValueError("development features are not timestamp ordered")
    same_timestamp = timestamps[1:] == timestamps[:-1]
    source_positions = mapping["SourceRowPosition"].to_numpy().astype(np.int64, copy=False)
    if np.any(source_positions[1:][same_timestamp] < source_positions[:-1][same_timestamp]):
        raise ValueError("same-timestamp rows are not in source-row order")
    arrays = {
        "event": positions,
        "source": source_positions,
        "timestamp": timestamps,
        "from": mapping["FromID"].to_numpy().astype(np.int64, copy=False),
        "to": mapping["ToID"].to_numpy().astype(np.int64, copy=False),
        "label": labels,
        "day": timestamps // 86400,
    }
    return x, labels, timestamps, arrays, train_end, validation_end, manifest


def candidate_models() -> dict[str, dict[str, object]]:
    shared = {
        "objective": "binary", "n_estimators": 1000, "learning_rate": 0.05,
        "subsample": 0.8, "subsample_freq": 1, "colsample_bytree": 0.9,
        "min_split_gain": 0.01, "random_state": 42, "n_jobs": 6, "verbosity": -1,
    }
    return {
        "lgbm_current_shape": {**shared, "num_leaves": 15, "max_depth": 4, "min_child_samples": 300, "reg_lambda": 10.0},
        "lgbm_shallow_regularized": {**shared, "num_leaves": 7, "max_depth": 3, "min_child_samples": 500, "reg_lambda": 20.0},
        "lgbm_mild_positive_weight_2": {**shared, "num_leaves": 15, "max_depth": 4, "min_child_samples": 300, "reg_lambda": 10.0, "scale_pos_weight": 2.0},
    }


def case_budget_metrics(scores: np.ndarray, arrays: dict[str, np.ndarray], start: int, end: int) -> dict[str, object]:
    all_cases: list[tuple[int, list[object]]] = []
    for day in np.unique(arrays["day"][start:end]):
        positions = np.flatnonzero(arrays["day"][start:end] == day).astype(np.int64) + start
        cases = build_cases(
            positions, arrays["timestamp"], arrays["source"], arrays["from"], arrays["to"], scores,
        )
        all_cases.append((int(day), cases))
    result: dict[str, object] = {"days": len(all_cases), "budgets": {}}
    labels = arrays["label"]
    for budget in BUDGETS:
        selected = [case for _, cases in all_cases for case in select_top_cases(cases, budget)]
        sizes = [len(case.members) for case in selected]
        rows = [position for case in selected for position in case.members]
        positive = int(labels[np.asarray(rows, dtype=np.int64)].sum()) if rows else 0
        total = len(rows)
        result["budgets"][str(budget)] = {
            "daily_case_budget": budget,
            "selected_cases": len(selected),
            "selected_transactions": total,
            "mean_transactions_per_case": float(np.mean(sizes)) if sizes else 0.0,
            "p90_transactions_per_case": float(np.percentile(sizes, 90)) if sizes else 0.0,
            "max_transactions_per_case": max(sizes, default=0),
            "positive_transactions": positive,
            "transaction_precision": positive / total if total else 0.0,
            "transaction_recall": positive / int(labels[start:end].sum()),
        }
    return result


def evaluate_scores(name: str, scores: np.ndarray, labels: np.ndarray, arrays: dict[str, np.ndarray], start: int, end: int):
    validation_scores = scores[start:end]
    validation_labels = labels[start:end]
    return {
        "model": name,
        "validation_auprc": float(average_precision_score(validation_labels, validation_scores)),
        "validation_positive_prevalence": float(validation_labels.mean()),
        "validation_case_budgets": case_budget_metrics(scores, arrays, start, end),
    }


def run(args: argparse.Namespace) -> dict[str, object]:
    if lgb.__version__ != "4.7.0":
        raise RuntimeError(f"expected LightGBM 4.7.0, found {lgb.__version__}")
    output = args.out_dir
    output.mkdir(parents=True, exist_ok=True)
    report_path = output / "development_comparison.json"
    if report_path.exists():
        raise FileExistsError(f"refusing to overwrite {report_path}")

    x, y, timestamps, arrays, train_end, validation_end, manifest = load_development_rows(
        args.features, args.mapping, args.manifest,
    )
    internal_end = nearest_timestamp_boundary(
        timestamps[:train_end], int(train_end * 0.80), 1, train_end - 1,
    )
    if np.unique(y[:internal_end]).size != 2 or np.unique(y[internal_end:train_end]).size != 2:
        raise ValueError("both labels must occur in the internal chronological train/selection split")

    results: list[dict[str, object]] = []
    tuning_scores: dict[str, float] = {}
    tuning_best_iterations: dict[str, int] = {}
    winner_params: dict[str, object] | None = None
    winner_name = ""
    for name, params in candidate_models().items():
        model = LGBMClassifier(**params)
        model.fit(
            x[:internal_end], y[:internal_end],
            eval_set=[(x[internal_end:train_end], y[internal_end:train_end])],
            eval_metric="average_precision",
            callbacks=[lgb.early_stopping(40, first_metric_only=True, verbose=False)],
        )
        best_iteration = int(model.best_iteration_ or model.n_estimators_)
        internal_scores = model.predict_proba(x[internal_end:train_end], num_iteration=best_iteration)[:, 1]
        internal_ap = float(average_precision_score(y[internal_end:train_end], internal_scores))
        tuning_scores[name] = internal_ap
        tuning_best_iterations[name] = best_iteration
        results.append({
            "model": name,
            "internal_chronological_selection_auprc": internal_ap,
            "best_iteration": best_iteration,
            "parameters": params,
        })
        if winner_params is None or internal_ap > tuning_scores[winner_name]:
            winner_name = name
            winner_params = params

    if winner_params is None:
        raise RuntimeError("no candidate model was fitted")
    refit_params = {**winner_params, "n_estimators": tuning_best_iterations[winner_name]}
    selected = LGBMClassifier(**refit_params)
    selected.fit(x[:train_end], y[:train_end])
    selected_validation = selected.predict_proba(x[train_end:validation_end])[:, 1]
    selected_scores = np.zeros(validation_end, dtype=np.float64)
    selected_scores[train_end:validation_end] = selected_validation
    selected_result = evaluate_scores(winner_name, selected_scores, y, arrays, train_end, validation_end)

    baseline = Booster(model_file=str(args.baseline_model))
    baseline_scores_validation = baseline.predict(x[train_end:validation_end])
    baseline_scores = np.zeros(validation_end, dtype=np.float64)
    baseline_scores[train_end:validation_end] = baseline_scores_validation
    baseline_result = evaluate_scores("saved_event_time_v3_baseline", baseline_scores, y, arrays, train_end, validation_end)

    report = {
        "study": "development-only model comparison using existing event-time-v3 feature columns",
        "test_rows_loaded": False,
        "test_labels_used": False,
        "release_artifacts_modified": False,
        "feature_schema": "existing event-time-v3; no features added",
        "same_timestamp_policy": manifest["same_timestamp_policy"],
        "split_ranges": {
            "internal_fit": [0, internal_end],
            "internal_selection": [internal_end, train_end],
            "full_train_refit": [0, train_end],
            "validation_diagnostic": [train_end, validation_end],
            "test": "not read",
        },
        "row_counts": {
            "train": train_end,
            "internal_fit": internal_end,
            "internal_selection": train_end - internal_end,
            "validation": validation_end - train_end,
            "test_rows_loaded": 0,
        },
        "label_counts": {
            "train": int(y[:train_end].sum()),
            "internal_fit": int(y[:internal_end].sum()),
            "internal_selection": int(y[internal_end:train_end].sum()),
            "validation": int(y[train_end:validation_end].sum()),
        },
        "selection_rule": "highest internal chronological-selection AUPRC; exact timestamp groups kept intact",
        "candidate_models": results,
        "selected_candidate_by_internal_split": winner_name,
        "internal_selection_auprc": tuning_scores[winner_name],
        "validation_comparison": {
            "saved_baseline": baseline_result,
            "selected_development_candidate": selected_result,
        },
        "input_hashes": {
            "model": sha256(args.baseline_model),
            "feature_file_manifest_sha256": manifest["dataset"]["features_sha256"],
            "mapping_file_manifest_sha256": manifest["dataset"]["ordered_mapping_sha256"],
        },
        "interpretation": "Development evidence only. Validation has been examined in earlier work; this is not fresh confirmation and must not be used as a release result.",
    }
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (output / "README.md").write_text(write_markdown(report), encoding="utf-8")
    return report


def write_markdown(report: dict[str, object]) -> str:
    baseline = report["validation_comparison"]["saved_baseline"]
    candidate = report["validation_comparison"]["selected_development_candidate"]
    lines = [
        "# Development-only existing-feature model comparison", "",
        "No test rows or test labels were read. The existing v3 feature schema and pre-group timestamp behavior were retained; no release artifact was modified.", "",
        f"- Internal chronological winner: `{report['selected_candidate_by_internal_split']}`.",
        f"- Internal selection AUPRC: {report['internal_selection_auprc']:.5f}.",
        f"- Saved v3 baseline validation AUPRC: {baseline['validation_auprc']:.5f}.",
        f"- Selected candidate validation AUPRC: {candidate['validation_auprc']:.5f}.",
        "- Validation is previously examined development evidence, not confirmation.", "",
        "## Validation review-case metrics", "",
        "Case budgets are per UTC day. Transactions are counted across all selected cases; case sizes can therefore make the same case budget represent very different review effort.", "",
        "| Model | Cases/day | Cases selected | Transactions | Precision | Recall | Mean tx/case | P90 tx/case | Max tx/case |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for result in (baseline, candidate):
        for budget, metrics in result["validation_case_budgets"]["budgets"].items():
            lines.append(
                f"| {result['model']} | {budget} | {metrics['selected_cases']:,} | {metrics['selected_transactions']:,} | {metrics['transaction_precision']:.3%} | {metrics['transaction_recall']:.2%} | {metrics['mean_transactions_per_case']:.1f} | {metrics['p90_transactions_per_case']:.0f} | {metrics['max_transactions_per_case']:,} |"
            )
    lines += [
        "", "## Model-selection details", "",
        "| Candidate | Internal chronological AUPRC | Best iteration |", "|---|---:|---:|",
    ]
    for model in report["candidate_models"]:
        lines.append(f"| {model['model']} | {model['internal_chronological_selection_auprc']:.5f} | {model['best_iteration']} |")
    lines += [
        "", "## Limits", "",
        "This is a small development comparison on the existing, highly imbalanced synthetic dataset. The validation period has already been used in previous experiments. Do not treat a validation gain as independent confirmation, and do not change the saved model or threshold from this report. Fresh later labels or an independent compatible dataset are still required.", "",
        "The evaluation reports ranking and case-capacity metrics only. It does not select a production threshold or authorize automated actions.", "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features", type=Path, default=ROOT / "event_time_v3/ml_features.csv")
    parser.add_argument("--mapping", type=Path, default=ROOT / "event_time_v3/ordered_transactions.csv")
    parser.add_argument("--manifest", type=Path, default=ROOT / "event_time_v3/split_manifest.json")
    parser.add_argument("--baseline-model", type=Path, default=ROOT / "event_time_v3/lgbm_model.txt")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "event_time_v3/dev_model_comparison")
    args = parser.parse_args()
    report = run(args)
    print(f"development comparison saved; winner={report['selected_candidate_by_internal_split']}; validation AUPRC={report['validation_comparison']['selected_development_candidate']['validation_auprc']:.5f}")


if __name__ == "__main__":
    main()
