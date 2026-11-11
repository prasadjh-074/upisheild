#!/usr/bin/env python3
"""Train and evaluate a separate LightGBM v4 model on event-time features."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import lightgbm as lgb
import numpy as np
import polars as pl
from lightgbm import LGBMClassifier
from sklearn.metrics import average_precision_score, precision_recall_curve, precision_score, recall_score

try:  # works both as `python ml/train_event_time_lgbm.py` and as a package
    from threshold_policy import (
        DEFAULT_MIN_VALIDATION_CANDIDATES,
        DEFAULT_MIN_WILSON_LOWER_BOUND,
        ThresholdPolicySettings,
        select_validation_threshold as select_policy_validation_threshold,
    )
except ModuleNotFoundError:  # pragma: no cover - import-mode compatibility
    from ml.threshold_policy import (
        DEFAULT_MIN_VALIDATION_CANDIDATES,
        DEFAULT_MIN_WILSON_LOWER_BOUND,
        ThresholdPolicySettings,
        select_validation_threshold as select_policy_validation_threshold,
    )


FEATURE_COLUMNS = [
    "TxAmount",
    "Sender_InAmt24h",
    "Sender_OutAmt24h",
    "Sender_InDeg",
    "Sender_OutDeg",
    "Sender_PassRatio",
    "Sender_HoldMins",
    "Receiver_InAmt24h",
    "Receiver_OutAmt24h",
    "Receiver_InDeg",
    "Receiver_OutDeg",
    "Rule_Hit",
]
EVENT_TIME_V3_FEATURE_COLUMNS = [
    "TxAmount",
    "Sender_InAmt24h",
    "Sender_OutAmt24h",
    "Sender_InPeerDegree24h",
    "Sender_OutPeerDegree24h",
    "Sender_PassRatio24h",
    "Sender_HoldMins24h",
    "Receiver_InAmt24h",
    "Receiver_OutAmt24h",
    "Receiver_InPeerDegree24h",
    "Receiver_OutPeerDegree24h",
    "Rule_Hit",
]
TIMESTAMP_COLUMN = "Timestamp"
LABEL_COLUMN = "Is_Laundering"
MAPPING_COLUMNS = [
    "EventTimePosition",
    "SourceRowPosition",
    "Timestamp",
    "FromID",
    "ToID",
    "Amount",
    "Is_Laundering",
]
TARGET_VALIDATION_PRECISION = 0.90


def args_parser() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features", type=Path, default=Path("event_time/ml_features.csv"))
    parser.add_argument("--mapping", type=Path, default=Path("event_time/ordered_transactions.csv"))
    parser.add_argument("--source-transactions", type=Path, default=Path("HI-Small_Clean.csv"))
    parser.add_argument("--baseline-manifest", type=Path, default=Path("ml_split_manifest.json"))
    parser.add_argument("--model-out", type=Path, default=Path("event_time/lgbm_model.txt"))
    parser.add_argument("--threshold-out", type=Path, default=Path("event_time/lgbm_threshold.txt"))
    parser.add_argument("--manifest-out", type=Path, default=Path("event_time/split_manifest.json"))
    parser.add_argument("--parity-out", type=Path, default=Path("event_time/prediction_parity.json"))
    parser.add_argument("--release-status-out", type=Path, default=Path("event_time/release_status.json"))
    parser.add_argument("--graph-window-seconds", type=int, default=7 * 24 * 60 * 60)
    parser.add_argument("--exploratory-only", action="store_true", help="force manual_review_only; do not interpret this run as a promotion evaluation")
    parser.add_argument("--target-precision", type=float, default=TARGET_VALIDATION_PRECISION)
    parser.add_argument(
        "--minimum-validation-candidates",
        type=int,
        default=DEFAULT_MIN_VALIDATION_CANDIDATES,
        help="minimum validation candidates required for a threshold",
    )
    parser.add_argument(
        "--minimum-wilson-lower-bound",
        type=float,
        default=DEFAULT_MIN_WILSON_LOWER_BOUND,
        help="minimum two-sided 95%% Wilson lower bound for validation precision",
    )
    return parser.parse_args()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def csv_data_row_count(path: Path) -> int:
    with path.open("r", encoding="utf-8", newline="") as source:
        rows = csv.reader(source)
        next(rows, None)
        return sum(1 for _ in rows)


def require_two_classes(name: str, labels: np.ndarray) -> None:
    classes = np.unique(labels)
    if not np.array_equal(classes, np.array([0, 1], dtype=classes.dtype)):
        raise ValueError(f"{name} split must include both label classes; found {classes.tolist()}")


def nearest_timestamp_boundary(timestamps: np.ndarray, target: int, lower: int, upper: int) -> int:
    candidates = np.flatnonzero(timestamps[1:] != timestamps[:-1]) + 1
    candidates = candidates[(candidates >= lower) & (candidates <= upper)]
    if not candidates.size:
        raise ValueError("cannot make timestamp-group-preserving chronological splits")
    return int(candidates[np.argmin(np.abs(candidates - target))])


def wilson_interval(successes: int, total: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if total == 0:
        return 0.0, 0.0
    proportion = successes / total
    denominator = 1.0 + z * z / total
    center = (proportion + z * z / (2.0 * total)) / denominator
    half_width = z * np.sqrt((proportion * (1.0 - proportion) / total) + z * z / (4.0 * total * total)) / denominator
    return float(center - half_width), float(center + half_width)


def metrics(labels: np.ndarray, scores: np.ndarray, threshold: float) -> dict[str, float | int | dict[str, float]]:
    predictions = scores >= threshold
    candidate_count = int(predictions.sum())
    true_positives = int(np.logical_and(predictions, labels == 1).sum())
    false_positives = candidate_count - true_positives
    lower, upper = wilson_interval(true_positives, candidate_count)
    return {
        "precision": float(precision_score(labels, predictions, zero_division=0)),
        "recall": float(recall_score(labels, predictions, zero_division=0)),
        "auprc": float(average_precision_score(labels, scores)),
        "alert_count": candidate_count,
        "true_positives": true_positives,
        "false_positives": false_positives,
        "false_negatives": int(np.logical_and(~predictions, labels == 1).sum()),
        "precision_95_ci_wilson": {"lower": lower, "upper": upper},
    }


def select_validation_threshold(
    labels: np.ndarray,
    scores: np.ndarray,
    target_precision: float,
    minimum_validation_candidates: int = DEFAULT_MIN_VALIDATION_CANDIDATES,
    minimum_wilson_lower_bound: float = DEFAULT_MIN_WILSON_LOWER_BOUND,
) -> tuple[float, bool]:
    policy = ThresholdPolicySettings(
        target_precision=target_precision,
        minimum_validation_candidates=minimum_validation_candidates,
        minimum_wilson_lower_bound=minimum_wilson_lower_bound,
    )
    selection = select_policy_validation_threshold(labels, scores, policy)
    return selection.selected_threshold, selection.selection_succeeded


def write_new_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as output:
        output.write(text)


def check_mapping(features: pl.DataFrame, mapping_path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    mapping = pl.read_csv(
        mapping_path,
        columns=MAPPING_COLUMNS,
        schema_overrides={
            "EventTimePosition": pl.Int64,
            "SourceRowPosition": pl.Int64,
            "Timestamp": pl.Int64,
            "FromID": pl.UInt32,
            "ToID": pl.UInt32,
            "Is_Laundering": pl.Int8,
        },
        infer_schema_length=10_000,
    )
    if mapping.height != features.height:
        raise ValueError(f"mapping has {mapping.height:,} rows but features have {features.height:,}")
    positions = mapping.get_column("EventTimePosition").to_numpy()
    expected_positions = np.arange(mapping.height, dtype=np.int64)
    if not np.array_equal(positions, expected_positions):
        raise ValueError("event-time mapping positions are not contiguous from zero")
    timestamps = mapping.get_column("Timestamp").to_numpy()
    feature_timestamps = features.get_column(TIMESTAMP_COLUMN).to_numpy()
    if not np.array_equal(timestamps, feature_timestamps):
        raise ValueError("mapping and feature timestamps differ")
    source_positions = mapping.get_column("SourceRowPosition").to_numpy()
    if np.any(source_positions < 0) or np.any(source_positions >= mapping.height):
        raise ValueError("mapping contains an out-of-range source-row position")
    seen = np.zeros(mapping.height, dtype=np.bool_)
    if np.unique(source_positions).size != mapping.height:
        raise ValueError("mapping source-row positions are not a permutation of the input rows")
    seen[source_positions] = True
    if not seen.all():
        raise ValueError("mapping is missing source-row positions")
    labels = mapping.get_column(LABEL_COLUMN).to_numpy()
    if not np.array_equal(labels, features.get_column(LABEL_COLUMN).to_numpy()):
        raise ValueError("mapping and feature labels differ")
    return timestamps, source_positions, labels


def main() -> None:
    args = args_parser()
    if lgb.__version__ != "4.7.0":
        raise RuntimeError(f"training requires LightGBM 4.7.0; found {lgb.__version__}")
    if not 0.0 < args.target_precision <= 1.0:
        raise ValueError("target precision must be in (0, 1]")
    outputs = [args.model_out, args.threshold_out, args.manifest_out, args.parity_out, args.release_status_out]
    existing = [str(path) for path in outputs if path.exists()]
    if existing:
        raise FileExistsError("refusing to overwrite event-time artifact(s): " + ", ".join(existing))

    frame = pl.read_csv(args.features, infer_schema_length=10_000, try_parse_dates=False)
    legacy_required = [TIMESTAMP_COLUMN, *FEATURE_COLUMNS, LABEL_COLUMN]
    v3_required = [TIMESTAMP_COLUMN, *EVENT_TIME_V3_FEATURE_COLUMNS, LABEL_COLUMN]
    if frame.columns == legacy_required:
        feature_columns = FEATURE_COLUMNS
        feature_schema = "legacy-v1"
    elif frame.columns == v3_required:
        feature_columns = EVENT_TIME_V3_FEATURE_COLUMNS
        feature_schema = "event-time-v3"
        if args.graph_window_seconds != 86400:
            raise ValueError("event-time-v3 features require --graph-window-seconds 86400")
    else:
        raise ValueError(f"feature columns differ from the supported legacy-v1 and event-time-v3 schemas: {frame.columns}")
    frame = frame.with_columns(
        pl.col(TIMESTAMP_COLUMN).cast(pl.Int64, strict=True),
        *[pl.col(name).cast(pl.Float32, strict=True) for name in feature_columns],
        pl.col(LABEL_COLUMN).cast(pl.Int8, strict=True),
    )
    if any(value != 0 for value in frame.null_count().row(0)):
        raise ValueError("event-time feature file has null values")
    row_count = frame.height
    if row_count < 5:
        raise ValueError(f"not enough feature rows for a 60/20/20 split: {row_count}")

    timestamps, source_positions, mapping_labels = check_mapping(frame, args.mapping)
    if np.any(timestamps[1:] < timestamps[:-1]):
        raise ValueError("event-time features are not timestamp ordered")
    same_timestamp = timestamps[1:] == timestamps[:-1]
    if np.any(source_positions[1:][same_timestamp] < source_positions[:-1][same_timestamp]):
        raise ValueError("equal-timestamp rows are not ordered by source-row position")

    x_all = frame.select(feature_columns).to_numpy()
    y_all = frame.get_column(LABEL_COLUMN).to_numpy()
    if not np.isfinite(x_all).all() or not np.isin(y_all, [0, 1]).all():
        raise ValueError("feature matrix or labels contain invalid values")
    if not np.array_equal(y_all, mapping_labels):
        raise ValueError("feature labels differ from transaction mapping")

    train_end = nearest_timestamp_boundary(timestamps, int(row_count * 0.60), 1, row_count - 2)
    validation_end = nearest_timestamp_boundary(timestamps, int(row_count * 0.80), train_end + 1, row_count - 1)
    bounds = {
        "train": (0, train_end),
        "validation": (train_end, validation_end),
        "test": (validation_end, row_count),
    }
    x_train, y_train = x_all[:train_end], y_all[:train_end]
    x_validation, y_validation = x_all[train_end:validation_end], y_all[train_end:validation_end]
    x_test, y_test = x_all[validation_end:], y_all[validation_end:]
    require_two_classes("train", y_train)
    require_two_classes("validation", y_validation)
    require_two_classes("test", y_test)
    print(
        f"Event-time rows: train={len(y_train):,} ({len(y_train)/row_count:.2%}), "
        f"validation={len(y_validation):,} ({len(y_validation)/row_count:.2%}), "
        f"test={len(y_test):,} ({len(y_test)/row_count:.2%})"
    )

    model = LGBMClassifier(
        objective="binary",
        n_estimators=1000,
        learning_rate=0.05,
        num_leaves=15,
        max_depth=4,
        min_child_samples=300,
        subsample=0.8,
        subsample_freq=1,
        colsample_bytree=0.9,
        reg_lambda=10.0,
        min_split_gain=0.01,
        random_state=42,
        n_jobs=-1,
        verbosity=-1,
    )
    model.fit(
        x_train,
        y_train,
        eval_set=[(x_validation, y_validation)],
        eval_names=["validation"],
        eval_metric="average_precision",
        callbacks=[lgb.early_stopping(stopping_rounds=50, first_metric_only=True), lgb.log_evaluation(period=100)],
    )
    best_iteration = model.best_iteration_ or model.n_estimators_
    validation_scores = model.predict_proba(x_validation, num_iteration=best_iteration)[:, 1]
    policy = ThresholdPolicySettings(
        target_precision=args.target_precision,
        minimum_validation_candidates=args.minimum_validation_candidates,
        minimum_wilson_lower_bound=args.minimum_wilson_lower_bound,
    )
    selection = select_policy_validation_threshold(y_validation, validation_scores, policy)
    selected_threshold, target_met = selection.selected_threshold, selection.selection_succeeded
    validation_metrics = metrics(y_validation, validation_scores, selected_threshold)
    test_scores = model.predict_proba(x_test, num_iteration=best_iteration)[:, 1]
    test_metrics = metrics(y_test, test_scores, selected_threshold)
    print(f"Best iteration: {best_iteration}")
    print(f"Validation-selected threshold: {selected_threshold:.17g}; target precision met={target_met}")
    print("Validation:", json.dumps(validation_metrics))
    print("Test:", json.dumps(test_metrics))

    args.model_out.parent.mkdir(parents=True, exist_ok=True)
    model.booster_.save_model(str(args.model_out), num_iteration=best_iteration)
    model_lines = args.model_out.read_text(encoding="utf-8").splitlines()
    model_format = next((line.split("=", 1)[1] for line in model_lines if line.startswith("version=")), None)
    if model_format != "v4":
        raise RuntimeError(f"LightGBM wrote model format {model_format!r}, expected v4")
    write_new_text(args.threshold_out, f"{selected_threshold:.17g}\n")
    model_hash = sha256_file(args.model_out)
    threshold_hash = sha256_file(args.threshold_out)
    feature_hash = sha256_file(args.features)
    mapping_hash = sha256_file(args.mapping)
    source_hash = sha256_file(args.source_transactions)
    source_rows = csv_data_row_count(args.source_transactions)
    if source_rows != row_count:
        raise ValueError(f"source rows {source_rows:,} differ from event-time features {row_count:,}")

    split_manifest: dict[str, dict[str, int | float | None]] = {}
    for name, (start, end) in bounds.items():
        source_slice = source_positions[start:end]
        split_manifest[name] = {
            "event_time_position_start_inclusive": start,
            "event_time_position_end_exclusive": end,
            "rows": end - start,
            "timestamp_start_inclusive": int(timestamps[start]),
            "timestamp_end_inclusive": int(timestamps[end - 1]),
            "source_row_position_min": int(source_slice.min()),
            "source_row_position_max": int(source_slice.max()),
            "positive_count": int(y_all[start:end].sum()),
            "positive_prevalence": float(y_all[start:end].mean()),
        }
    parity_indices = np.unique(
        np.concatenate(
            [
                np.linspace(0, row_count - 1, 100, dtype=np.int64),
                np.argsort(test_scores)[-100:] + validation_end,
            ]
        )
    )
    parity_features = x_all[parity_indices]
    parity_probabilities = model.predict_proba(parity_features, num_iteration=best_iteration)[:, 1]
    parity_samples = [
        {
            "event_time_position": int(position),
            "source_row_position": int(source_positions[position]),
            "features": [float(value) for value in x_all[position]],
            "python_probability": float(probability),
        }
        for position, probability in zip(parity_indices, parity_probabilities, strict=True)
    ]
    parity_document = {
        "lightgbm_version": lgb.__version__,
        "model_format": model_format,
        "model_sha256": model_hash,
        "feature_sha256": feature_hash,
        "absolute_tolerance": 1e-12,
        "samples": parity_samples,
    }
    write_new_text(args.parity_out, json.dumps(parity_document, indent=2) + "\n")
    parity_hash = sha256_file(args.parity_out)

    selection_end = train_end + (validation_end - train_end)
    promotion_gate = {
        "evaluation_window": "test",
        "threshold_selection_row_end_exclusive": selection_end,
        "evaluation_row_start_inclusive": validation_end,
        "chronology_valid": selection_end <= validation_end,
        "validation_target_met": target_met,
        "minimum_candidate_count": 25,
        "minimum_precision": 0.90,
        "minimum_wilson_95_lower_bound": 0.90,
        "passed": bool(
            selection_end <= validation_end
            and target_met
            and test_metrics["alert_count"] >= 25
            and test_metrics["precision"] >= 0.90
            and test_metrics["precision_95_ci_wilson"]["lower"] >= 0.90
        ),
    }
    release_status = "high_precision" if promotion_gate["passed"] else "manual_review_only"
    if args.exploratory_only:
        release_status = "manual_review_only"
        promotion_gate["passed"] = False
        promotion_gate["exploratory_only"] = True
    release_document = {
        "release_status": release_status,
        "model_path": str(args.model_out),
        "model_sha256": model_hash,
        "model_format": model_format,
        "lightgbm_version": lgb.__version__,
        "threshold_path": str(args.threshold_out),
        "threshold": selected_threshold,
        "threshold_file_sha256": threshold_hash,
        "automated_actions_allowed": False,
        "latest_evaluation": {
            "passed": promotion_gate["passed"],
            "evaluation_start": validation_end,
            "threshold_selection_end_exclusive": selection_end,
            "alert_count": test_metrics["alert_count"],
            "precision": test_metrics["precision"],
            "wilson_95_lower": test_metrics["precision_95_ci_wilson"]["lower"],
            "recall": test_metrics["recall"],
        },
        "promotion_gate": promotion_gate,
    }

    baseline = json.loads(args.baseline_manifest.read_text(encoding="utf-8")) if args.baseline_manifest.is_file() else None
    manifest = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "pipeline": "strict event-time; timestamp ascending with source-row position ascending as tie-breaker",
        "feature_schema": feature_schema,
        "same_timestamp_policy": "features read graph state before the timestamp group; apply group graph updates only after every group row is emitted",
        "source_order_position_policy": "retained in ordered mapping for traceability and explicitly excluded from model input",
        "dataset": {
            "source_transactions_path": str(args.source_transactions),
            "source_transactions_sha256": source_hash,
            "source_rows": source_rows,
            "ordered_mapping_path": str(args.mapping),
            "ordered_mapping_sha256": mapping_hash,
            "features_path": str(args.features),
            "features_sha256": feature_hash,
            "feature_bytes": args.features.stat().st_size,
            "rows": row_count,
            "row_position_base": 0,
        },
        "split_method": "contiguous chronological event-time positions with timestamp groups kept intact; boundary groups chosen nearest to 60% and 80% targets",
        "split_ranges": split_manifest,
        "model_features": feature_columns,
        "excluded_from_model_features": [TIMESTAMP_COLUMN, LABEL_COLUMN, "SourceRowPosition", "EventTimePosition", "split_metadata"],
        "configuration": {
            "graph_window_seconds": args.graph_window_seconds,
            "event_order": ["Timestamp ascending", "SourceRowPosition ascending"],
            "timestamp_group_isolation": True,
            "event_time_replay_mode": "global_batch_sort",
            "live_lateness_policy": {
                "allowed_lateness_seconds_default": 300,
                "maximum_buffered_events_default": 250000,
                "watermark": "max_seen_timestamp - allowed_lateness_seconds",
                "behind_watermark": "count and report; do not apply to graph state",
            },
            "temporal_search": {
                "window_seconds": 86400,
                "max_path_hops": 5,
                "branching_cap": 16,
                "work_budget_per_event": 4096,
                "flow_amount_tolerance_absolute": 0.01,
                "flow_amount_tolerance_relative": 0.02,
            },
        },
        "training": {
            "lightgbm_version": lgb.__version__,
            "model_format": model_format,
            "model_path": str(args.model_out),
            "model_sha256": model_hash,
            "best_iteration": best_iteration,
            "target_validation_precision": args.target_precision,
            "validation_target_met": target_met,
            "threshold_selection_succeeded": selection.selection_succeeded,
            "minimum_validation_candidates": policy.minimum_validation_candidates,
            "minimum_wilson_lower_bound": policy.minimum_wilson_lower_bound,
            "threshold": selected_threshold,
            "no_qualifying_validation_threshold_fallback": {
                "threshold": 1.0,
                "target_met": False,
                "release_status": "manual_review_only",
                "used": not target_met,
                "policy": "use the maximum supported probability threshold and keep the model manual-review-only",
            },
            "threshold_path": str(args.threshold_out),
            "threshold_sha256": threshold_hash,
            "validation_metrics": validation_metrics,
            "test_metrics": test_metrics,
            "no_qualifying_validation_threshold_fallback": {
                "threshold": 1.0,
                "target_met": False,
                "used": not selection.selection_succeeded,
                "release_status": "manual_review_only",
                "policy": "use the maximum supported probability threshold and keep the model manual-review-only",
            },
            "parameters": {
                "objective": "binary",
                "n_estimators": 1000,
                "learning_rate": 0.05,
                "num_leaves": 15,
                "max_depth": 4,
                "min_child_samples": 300,
                "subsample": 0.8,
                "subsample_freq": 1,
                "colsample_bytree": 0.9,
                "reg_lambda": 10.0,
                "min_split_gain": 0.01,
                "random_state": 42,
            },
        },
        "prediction_parity": {
            "fixture_path": str(args.parity_out),
            "fixture_sha256": parity_hash,
            "samples": len(parity_samples),
            "absolute_tolerance": 1e-12,
        },
        "release_status": release_document,
        "source_order_baseline": baseline.get("training") if baseline else None,
    }
    args.manifest_out.parent.mkdir(parents=True, exist_ok=True)
    write_new_text(args.manifest_out, json.dumps(manifest, indent=2) + "\n")
    write_new_text(args.release_status_out, json.dumps(release_document, indent=2) + "\n")
    print(f"Saved event-time model v4: {args.model_out} ({model_hash})")
    print(f"Saved event-time split manifest: {args.manifest_out}")
    print(f"Saved event-time release status: {release_status}")


if __name__ == "__main__":
    main()
