#!/usr/bin/env python3
"""Train on the immutable source-row sequence and select a high-precision cutoff."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import lightgbm as lgb
import numpy as np
import polars as pl
from lightgbm import LGBMClassifier
from sklearn.metrics import precision_score, recall_score

try:  # works both as `python ml/train_lgbm.py` and as `ml.train_lgbm`
    from threshold_policy import (
        DEFAULT_MIN_VALIDATION_CANDIDATES,
        DEFAULT_MIN_WILSON_LOWER_BOUND,
        ThresholdPolicySettings,
        select_validation_threshold,
    )
except ModuleNotFoundError:  # pragma: no cover - import-mode compatibility
    from ml.threshold_policy import (
        DEFAULT_MIN_VALIDATION_CANDIDATES,
        DEFAULT_MIN_WILSON_LOWER_BOUND,
        ThresholdPolicySettings,
        select_validation_threshold,
    )


TIMESTAMP_COLUMN = "Timestamp"
LABEL_COLUMN = "Is_Laundering"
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


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("ml_features.csv"))
    parser.add_argument("--model-out", type=Path, default=Path("lgbm_model.txt"))
    parser.add_argument("--threshold-out", type=Path, default=Path("lgbm_threshold.txt"))
    parser.add_argument("--manifest-out", type=Path, default=Path("ml_split_manifest.json"))
    parser.add_argument("--source-transactions", type=Path, default=Path("HI-Small_Clean.csv"))
    parser.add_argument("--target-precision", type=float, default=0.90)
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


def require_two_classes(name: str, labels: np.ndarray) -> None:
    classes = np.unique(labels)
    if not np.array_equal(classes, np.array([0, 1], dtype=classes.dtype)):
        raise ValueError(f"{name} split must contain both label classes 0 and 1; found {classes.tolist()}")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def csv_data_row_count(path: Path) -> int:
    with path.open("r", encoding="utf-8", newline="") as source:
        rows = csv.reader(source)
        next(rows, None)  # header
        return sum(1 for _ in rows)


def main() -> None:
    args = parse_args()
    if lgb.__version__ != "4.7.0":
        raise RuntimeError(
            f"LightGBM {lgb.__version__} is installed; this pipeline is pinned to "
            "LightGBM 4.7.0 for v4 model output"
        )
    if not 0.0 < args.target_precision <= 1.0:
        raise ValueError("--target-precision must be in (0, 1]")
    if not args.input.is_file():
        raise FileNotFoundError(f"Feature CSV not found: {args.input}")

    required = [TIMESTAMP_COLUMN, *FEATURE_COLUMNS, LABEL_COLUMN]
    frame = pl.read_csv(args.input, infer_schema_length=10_000, try_parse_dates=False)
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise ValueError(f"CSV is missing required columns: {missing}")

    # Keep this file's ingestion sequence intact. Timestamp, label, and row position
    # are metadata only; only FEATURE_COLUMNS enter the model.
    frame = frame.select(required).with_columns(
        pl.col(TIMESTAMP_COLUMN).cast(pl.Int64, strict=True),
        *[pl.col(column).cast(pl.Float32, strict=True) for column in FEATURE_COLUMNS],
        pl.col(LABEL_COLUMN).cast(pl.Int8, strict=True),
    )
    if any(value != 0 for value in frame.null_count().row(0)):
        raise ValueError("CSV contains nulls in required columns; fix the export instead of silently dropping rows")

    row_count = frame.height
    if row_count < 5:
        raise ValueError(f"Need at least 5 rows to create sequential splits; found {row_count}")
    source_row_count = None
    if args.source_transactions.is_file():
        source_row_count = csv_data_row_count(args.source_transactions)
        if source_row_count != row_count:
            raise ValueError(
                f"source transaction rows ({source_row_count:,}) do not match feature rows ({row_count:,}); "
                "cannot map source-row split ranges exactly"
            )

    x_all = frame.select(FEATURE_COLUMNS).to_numpy()
    if not np.isfinite(x_all).all():
        raise ValueError("Feature columns contain NaN or infinite values")
    y_all = frame.get_column(LABEL_COLUMN).to_numpy()
    if not np.isin(y_all, [0, 1]).all():
        raise ValueError("Is_Laundering must contain only 0 and 1")

    train_end = int(row_count * 0.60)
    validation_end = int(row_count * 0.80)
    if train_end == 0 or validation_end <= train_end or validation_end >= row_count:
        raise ValueError("Dataset is too small for a 60/20/20 sequential split")

    x_train, y_train = x_all[:train_end], y_all[:train_end]
    x_validation, y_validation = x_all[train_end:validation_end], y_all[train_end:validation_end]
    x_test, y_test = x_all[validation_end:], y_all[validation_end:]
    require_two_classes("train", y_train)
    require_two_classes("validation", y_validation)
    require_two_classes("test", y_test)

    print(
        f"Rows: train={len(y_train):,} ({len(y_train) / row_count:.1%}), "
        f"validation={len(y_validation):,} ({len(y_validation) / row_count:.1%}), "
        f"test={len(y_test):,} ({len(y_test) / row_count:.1%})"
    )
    split_bounds = {
        "train": (0, train_end),
        "validation": (train_end, validation_end),
        "test": (validation_end, row_count),
    }
    print("Source row ranges (0-based, end-exclusive; CSV line numbers include the header):")
    for name, (start, stop) in split_bounds.items():
        print(
            f"  {name}: rows [{start:,}, {stop:,}), "
            f"CSV lines [{start + 2:,}, {stop + 1:,}] inclusive"
        )

    model = LGBMClassifier(
        objective="binary",
        # The positive class is below 0.1% in training. Full inverse-frequency
        # weighting saturated scores and stopped at iteration 1 on the temporal
        # validation split. A shallower, unweighted model generalized much better.
        n_estimators=1_000,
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
        callbacks=[
            lgb.early_stopping(stopping_rounds=50, first_metric_only=True),
            lgb.log_evaluation(period=100),
        ],
    )
    best_iteration = model.best_iteration_ or model.n_estimators_

    validation_scores = model.predict_proba(x_validation, num_iteration=best_iteration)[:, 1]
    print(f"Best iteration: {best_iteration}")
    policy = ThresholdPolicySettings(
        target_precision=args.target_precision,
        minimum_validation_candidates=args.minimum_validation_candidates,
        minimum_wilson_lower_bound=args.minimum_wilson_lower_bound,
    )
    selection = select_validation_threshold(y_validation, validation_scores, policy)
    selected_threshold = selection.selected_threshold
    validation_predictions = validation_scores >= selected_threshold
    test_scores = model.predict_proba(x_test, num_iteration=best_iteration)[:, 1]
    test_predictions = test_scores >= selected_threshold
    validation_metrics = {
        "precision": float(precision_score(y_validation, validation_predictions, zero_division=0)),
        "recall": float(recall_score(y_validation, validation_predictions, zero_division=0)),
        "alerts": int(validation_predictions.sum()),
        "selection_succeeded": selection.selection_succeeded,
    }
    test_metrics = {
        "precision": float(precision_score(y_test, test_predictions, zero_division=0)),
        "recall": float(recall_score(y_test, test_predictions, zero_division=0)),
        "alerts": int(test_predictions.sum()),
    }
    args.threshold_out.parent.mkdir(parents=True, exist_ok=True)
    args.threshold_out.write_text(f"{selected_threshold:.17g}\n", encoding="utf-8")
    if selection.selection_succeeded:
        print(f"Selected eligible validation threshold: {selected_threshold:.17g}")
    else:
        print("Threshold selection failed; using explicit safe fallback 1.0 and manual_review_only release status")
    print(
        f"Validation at selected threshold: precision={validation_metrics['precision']:.6f}, "
        f"recall={validation_metrics['recall']:.6f}, alerts={validation_metrics['alerts']:,}"
    )
    print(
        f"Test at selected threshold (diagnostic only): precision={test_metrics['precision']:.6f}, "
        f"recall={test_metrics['recall']:.6f}, alerts={test_metrics['alerts']:,}"
    )
    print(f"Saved threshold to: {args.threshold_out}")

    args.model_out.parent.mkdir(parents=True, exist_ok=True)
    model.booster_.save_model(str(args.model_out), num_iteration=best_iteration)
    print(f"Saved LightGBM text model to: {args.model_out}")

    source_ranges = {}
    for name, (start, stop) in split_bounds.items():
        source_ranges[name] = {
            "row_position_start_inclusive": start,
            "row_position_end_exclusive": stop,
            "csv_line_start_inclusive": start + 2,
            "csv_line_end_inclusive": stop + 1,
            "rows": stop - start,
        }
    model_lines = args.model_out.read_text(encoding="utf-8").splitlines()
    model_format = next(
        (line.split("=", 1)[1] for line in model_lines if line.startswith("version=")),
        None,
    )
    manifest = {
        "split_method": "contiguous source-row order; no sort or shuffle",
        "dataset": {
            "path": str(args.input),
            "sha256": sha256_file(args.input),
            "bytes": args.input.stat().st_size,
            "rows": row_count,
            "row_position_base": 0,
            "row_ranges": source_ranges,
        },
        "source_transactions": {
            "path": str(args.source_transactions),
            "sha256": sha256_file(args.source_transactions) if args.source_transactions.is_file() else None,
            "rows": source_row_count,
            "row_ranges": source_ranges if source_row_count is not None else None,
        },
        "model_features": FEATURE_COLUMNS,
        "excluded_from_model_features": [TIMESTAMP_COLUMN, LABEL_COLUMN, "source_row_index", "split_metadata"],
        "training": {
            "lightgbm_version": lgb.__version__,
            "model_format": model_format,
            "best_iteration": best_iteration,
            "target_validation_precision": args.target_precision,
            "threshold": selected_threshold,
            "threshold_selection_succeeded": selection.selection_succeeded,
            "minimum_validation_candidates": policy.minimum_validation_candidates,
            "minimum_wilson_lower_bound": policy.minimum_wilson_lower_bound,
            "no_qualifying_validation_threshold_fallback": {
                "threshold": 1.0,
                "target_met": False,
                "used": not selection.selection_succeeded,
                "release_status": "manual_review_only",
                "policy": "use the maximum supported probability threshold and keep the model manual-review-only",
            },
            "validation_metrics": validation_metrics,
            "test_metrics": test_metrics,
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
    }
    args.manifest_out.parent.mkdir(parents=True, exist_ok=True)
    args.manifest_out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Saved row-order split and dataset hashes to: {args.manifest_out}")


if __name__ == "__main__":
    main()
