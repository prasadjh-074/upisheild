#!/usr/bin/env python3
"""Train-only walk-forward robustness study for causal transaction attributes.

No validation or test event-time rows are loaded. The feature configurations
are fixed from the prior internal development selection; each walk-forward
evaluation is diagnostic evidence, not a new model-selection loop.
"""

from __future__ import annotations

import gc
import hashlib
import json
from pathlib import Path

import lightgbm as lgb
import numpy as np
import polars as pl
from lightgbm import LGBMClassifier
from sklearn.metrics import average_precision_score, roc_auc_score

from run_causal_transaction_attribute_ablation import (
    FEATURES,
    ROOT,
    WORK,
    build_matrices,
    candidate_configurations,
    capacity_metrics,
    read_raw_attributes,
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def nearest_boundary(timestamps: np.ndarray, target: int) -> int:
    choices = np.flatnonzero(timestamps[1:] != timestamps[:-1]) + 1
    if not len(choices):
        raise ValueError("cannot split a single timestamp group")
    return int(choices[np.argmin(np.abs(choices - target))])


def load_train_only(manifest: dict[str, object]) -> dict[str, object]:
    train_end = int(manifest["split_ranges"]["train"]["event_time_position_end_exclusive"])
    feature_path = WORK / "ml_features.csv"
    mapping_path = WORK / "ordered_transactions.csv"
    feature = pl.read_csv(
        feature_path,
        columns=["Timestamp", "Is_Laundering", *FEATURES],
        n_rows=train_end,
        infer_schema_length=10_000,
        schema_overrides={"Timestamp": pl.Int64, "Is_Laundering": pl.Int8},
    )
    mapping = pl.read_csv(
        mapping_path,
        columns=["EventTimePosition", "SourceRowPosition", "Timestamp", "FromID", "ToID", "Amount", "Is_Laundering"],
        n_rows=train_end,
        infer_schema_length=10_000,
        schema_overrides={
            "EventTimePosition": pl.Int64, "SourceRowPosition": pl.Int64,
            "Timestamp": pl.Int64, "FromID": pl.UInt32, "ToID": pl.UInt32,
            "Amount": pl.Float64, "Is_Laundering": pl.Int8,
        },
    )
    if feature.height != train_end or mapping.height != train_end:
        raise ValueError("input ended before chronological training boundary")
    timestamps = feature["Timestamp"].to_numpy().astype(np.int64, copy=False)
    labels = feature["Is_Laundering"].to_numpy().astype(np.int8, copy=False)
    if not np.array_equal(timestamps, mapping["Timestamp"].to_numpy()):
        raise ValueError("feature and mapping timestamps differ")
    if not np.array_equal(labels, mapping["Is_Laundering"].to_numpy()):
        raise ValueError("feature and mapping labels differ")
    if not np.array_equal(mapping["EventTimePosition"].to_numpy(), np.arange(train_end, dtype=np.int64)):
        raise ValueError("event-time positions are not contiguous")
    if np.any(timestamps[1:] < timestamps[:-1]):
        raise ValueError("feature rows are not event-time ordered")
    return {
        "base": feature.select(FEATURES).to_numpy().astype(np.float32, copy=False),
        "labels": labels,
        "timestamps": timestamps,
        "source_positions": mapping["SourceRowPosition"].to_numpy().astype(np.int64, copy=False),
        "amounts": mapping["Amount"].to_numpy().astype(np.float64, copy=False),
        "from_ids": mapping["FromID"].to_numpy().astype(np.int64, copy=False),
        "to_ids": mapping["ToID"].to_numpy().astype(np.int64, copy=False),
        "train_end": train_end,
    }


def run() -> dict[str, object]:
    if lgb.__version__ != "4.7.0":
        raise RuntimeError(f"expected LightGBM 4.7.0, found {lgb.__version__}")
    out_path = WORK / "causal_transaction_attribute_ablation" / "walkforward_train_only.json"
    if out_path.exists():
        raise FileExistsError(f"refusing to overwrite {out_path}")
    manifest_path = WORK / "split_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    data = load_train_only(manifest)
    end = int(data["train_end"])
    timestamps = data["timestamps"]
    b50 = nearest_boundary(timestamps, int(end * 0.50))
    b65 = nearest_boundary(timestamps, int(end * 0.65))
    b80 = nearest_boundary(timestamps, int(end * 0.80))
    folds = [
        ("fold_1", 0, b50, b65),
        ("fold_2", 0, b65, b80),
        ("fold_3", 0, b80, end),
    ]
    raw = read_raw_attributes(ROOT / "HI-Small_Trans.csv", data["source_positions"], data["amounts"])
    configurations = candidate_configurations()
    fixed_models = {
        "graph_only": ("existing_shape", 175),
        "graph_plus_causal_numeric_transaction_attributes": ("existing_shape", 327),
        "graph_plus_causal_currency_and_payment_categories": ("regularized_attribute_shape", 547),
        "graph_plus_causal_transaction_categories": ("regularized_attribute_shape", 112),
    }
    fold_results = []
    for name, start, fit_end, evaluation_end in folds:
        matrices = build_matrices(data, raw, fit_end)
        evaluation = []
        for feature_set, (configuration, n_estimators) in fixed_models.items():
            matrix, categorical = matrices[feature_set]
            model = LGBMClassifier(**{**configurations[configuration], "n_estimators": n_estimators})
            model.fit(
                matrix[start:fit_end], data["labels"][start:fit_end],
                categorical_feature=categorical or "auto",
            )
            scores = model.predict_proba(matrix[fit_end:evaluation_end])[:, 1]
            labels = data["labels"][fit_end:evaluation_end]
            evaluation.append({
                "feature_set": feature_set,
                "fixed_configuration": configuration,
                "fixed_n_estimators": n_estimators,
                "auprc": float(average_precision_score(labels, scores)),
                "roc_auc": float(roc_auc_score(labels, scores)),
                "positive_count": int(labels.sum()),
                "positive_prevalence": float(labels.mean()),
                "review_capacity_metrics": capacity_metrics(scores, labels, timestamps[fit_end:evaluation_end]),
            })
        fold_results.append({
            "name": name,
            "fit_range": [start, fit_end],
            "evaluation_range": [fit_end, evaluation_end],
            "fit_timestamp_end": int(timestamps[fit_end - 1]),
            "evaluation_timestamp_start": int(timestamps[fit_end]),
            "models": evaluation,
        })
        del matrices
        gc.collect()
    report = {
        "study": "train-only walk-forward robustness check for transaction-attribute model candidate",
        "test_rows_loaded": False,
        "validation_rows_loaded": False,
        "test_labels_used": False,
        "validation_labels_used": False,
        "release_artifacts_modified": False,
        "feature_configurations_fixed_before_walk_forward": True,
        "fixed_model_definitions": fixed_models,
        "same_timestamp_policy": manifest["same_timestamp_policy"],
        "source_label_column_read": False,
        "input_hashes": {
            "features": sha256(WORK / "ml_features.csv"),
            "mapping": sha256(WORK / "ordered_transactions.csv"),
            "raw_transactions": sha256(ROOT / "HI-Small_Trans.csv"),
        },
        "folds": fold_results,
        "interpretation": "This checks temporal stability inside historical training data. It is not independent confirmation because feature/configuration exploration used this training history. A later labelled window or independent compatible dataset remains necessary before threshold selection or any release decision.",
    }
    out_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    outcome = run()
    print(json.dumps({
        "report": str(WORK / "causal_transaction_attribute_ablation/walkforward_train_only.json"),
        "fold_count": len(outcome["folds"]),
        "test_rows_loaded": outcome["test_rows_loaded"],
        "validation_rows_loaded": outcome["validation_rows_loaded"],
    }, indent=2))
