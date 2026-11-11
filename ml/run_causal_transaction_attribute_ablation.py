#!/usr/bin/env python3
"""Evaluate causal transaction attributes with event-time-v3 graph features.

This is a development-only experiment. It only loads event-time rows through
the existing validation boundary, selects a feature/configuration combination
on an internal chronological training split, and never changes release files.
"""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import lightgbm as lgb
import numpy as np
import polars as pl
from lightgbm import Booster, LGBMClassifier
from sklearn.metrics import average_precision_score, roc_auc_score


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "event_time_v3"
FEATURES = [
    "TxAmount", "Sender_InAmt24h", "Sender_OutAmt24h",
    "Sender_InPeerDegree24h", "Sender_OutPeerDegree24h",
    "Sender_PassRatio24h", "Sender_HoldMins24h",
    "Receiver_InAmt24h", "Receiver_OutAmt24h",
    "Receiver_InPeerDegree24h", "Receiver_OutPeerDegree24h", "Rule_Hit",
]
RAW_CATEGORY_NAMES = [
    "From Bank", "To Bank", "Receiving Currency", "Payment Currency", "Payment Format",
]
REVIEW_CAPACITIES = (50, 250, 1000, 5000)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def nearest_timestamp_boundary(timestamps: np.ndarray, target: int) -> int:
    boundaries = np.flatnonzero(timestamps[1:] != timestamps[:-1]) + 1
    if not len(boundaries):
        raise ValueError("timestamp groups cannot be split")
    return int(boundaries[np.argmin(np.abs(boundaries - target))])


def header_indices(header: list[str]) -> dict[str, int]:
    required = [*RAW_CATEGORY_NAMES, "Amount Received", "Amount Paid"]
    missing = [name for name in required if name not in header]
    if missing:
        raise ValueError(f"source transaction CSV is missing columns: {missing}")
    return {name: header.index(name) for name in required}


def load_development_rows(manifest: dict[str, object]):
    split = manifest["split_ranges"]
    train_end = int(split["train"]["event_time_position_end_exclusive"])
    validation_end = int(split["validation"]["event_time_position_end_exclusive"])
    feature_path = WORK / "ml_features.csv"
    mapping_path = WORK / "ordered_transactions.csv"
    feature_frame = pl.read_csv(
        feature_path,
        columns=["Timestamp", "Is_Laundering", *FEATURES],
        n_rows=validation_end,
        infer_schema_length=10_000,
        schema_overrides={"Timestamp": pl.Int64, "Is_Laundering": pl.Int8},
    )
    mapping = pl.read_csv(
        mapping_path,
        columns=["EventTimePosition", "SourceRowPosition", "Timestamp", "FromID", "ToID", "Amount", "Is_Laundering"],
        n_rows=validation_end,
        infer_schema_length=10_000,
        schema_overrides={
            "EventTimePosition": pl.Int64, "SourceRowPosition": pl.Int64,
            "Timestamp": pl.Int64, "FromID": pl.UInt32, "ToID": pl.UInt32,
            "Amount": pl.Float64, "Is_Laundering": pl.Int8,
        },
    )
    if feature_frame.height != validation_end or mapping.height != validation_end:
        raise ValueError("feature or mapping input ended before validation boundary")
    event_positions = mapping["EventTimePosition"].to_numpy()
    if not np.array_equal(event_positions, np.arange(validation_end, dtype=np.int64)):
        raise ValueError("event-time mapping is not contiguous")
    timestamps = feature_frame["Timestamp"].to_numpy().astype(np.int64, copy=False)
    labels = feature_frame["Is_Laundering"].to_numpy().astype(np.int8, copy=False)
    if not np.array_equal(timestamps, mapping["Timestamp"].to_numpy()):
        raise ValueError("mapping and feature timestamps do not align")
    if not np.array_equal(labels, mapping["Is_Laundering"].to_numpy()):
        raise ValueError("mapping and feature labels do not align")
    if np.any(timestamps[1:] < timestamps[:-1]):
        raise ValueError("feature rows are not timestamp ordered")
    source_positions = mapping["SourceRowPosition"].to_numpy().astype(np.int64, copy=False)
    same = timestamps[1:] == timestamps[:-1]
    if np.any(source_positions[1:][same] < source_positions[:-1][same]):
        raise ValueError("equal timestamp source-row order is not stable")
    return {
        "base": feature_frame.select(FEATURES).to_numpy().astype(np.float32, copy=False),
        "labels": labels,
        "timestamps": timestamps,
        "source_positions": source_positions,
        "amounts": mapping["Amount"].to_numpy().astype(np.float64, copy=False),
        "from_ids": mapping["FromID"].to_numpy().astype(np.int64, copy=False),
        "to_ids": mapping["ToID"].to_numpy().astype(np.int64, copy=False),
        "train_end": train_end,
        "validation_end": validation_end,
    }


def read_raw_attributes(source_path: Path, source_positions: np.ndarray, expected_amounts: np.ndarray):
    """Map raw non-label transaction fields into event-time order.

    The source CSV is streamed only to locate mapped source rows. `Is Laundering`
    is never read from a row or retained. The experiment has no mapping entries
    for the test interval, so no test attributes are retained.
    """
    max_source = int(source_positions.max())
    source_to_event = np.full(max_source + 1, -1, dtype=np.int32)
    source_to_event[source_positions] = np.arange(len(source_positions), dtype=np.int32)
    received_log = np.empty(len(source_positions), dtype=np.float32)
    paid_log = np.empty(len(source_positions), dtype=np.float32)
    currency_match = np.empty(len(source_positions), dtype=np.float32)
    categories = np.empty((len(source_positions), len(RAW_CATEGORY_NAMES)), dtype=np.int16)
    category_maps: list[dict[str, int]] = [dict() for _ in RAW_CATEGORY_NAMES]
    found = 0
    amount_mismatches = 0
    with source_path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        index = header_indices(header)
        for source_position, row in enumerate(reader):
            if source_position > max_source:
                break
            event_position = int(source_to_event[source_position])
            if event_position < 0:
                continue
            received = float(row[index["Amount Received"]])
            paid = float(row[index["Amount Paid"]])
            if not np.isclose(paid, expected_amounts[event_position], rtol=0, atol=1e-6):
                amount_mismatches += 1
            received_log[event_position] = np.log1p(received)
            paid_log[event_position] = np.log1p(paid)
            receiving_currency = row[index["Receiving Currency"]]
            payment_currency = row[index["Payment Currency"]]
            currency_match[event_position] = float(receiving_currency == payment_currency)
            for column, name in enumerate(RAW_CATEGORY_NAMES):
                value = row[index[name]]
                codes = category_maps[column]
                code = codes.setdefault(value, len(codes))
                if code > np.iinfo(np.int16).max:
                    raise ValueError(f"too many categories in {name}")
                categories[event_position, column] = code
            found += 1
    if found != len(source_positions):
        raise ValueError(f"found {found:,} raw rows for {len(source_positions):,} event-time rows")
    if amount_mismatches:
        raise ValueError(f"{amount_mismatches:,} raw Amount Paid values did not match mapped transaction amounts")
    return received_log, paid_log, currency_match, categories, category_maps


def remap_categories(categories: np.ndarray, fit_end: int) -> np.ndarray:
    remapped = np.full(categories.shape, -1, dtype=np.int32)
    for column in range(categories.shape[1]):
        seen = np.unique(categories[:fit_end, column])
        lookup = np.full(int(categories[:, column].max()) + 1, -1, dtype=np.int32)
        lookup[seen] = np.arange(len(seen), dtype=np.int32)
        remapped[:, column] = lookup[categories[:, column]]
    return remapped


def median_by_category(values: np.ndarray, codes: np.ndarray, fit_end: int) -> np.ndarray:
    max_code = int(codes.max())
    medians = np.full(max_code + 1, np.median(values[:fit_end]), dtype=np.float32)
    for code in np.unique(codes[:fit_end]):
        medians[int(code)] = np.median(values[:fit_end][codes[:fit_end] == code])
    return medians


def build_matrices(data: dict[str, object], raw: tuple[np.ndarray, ...], fit_end: int):
    base = data["base"]
    timestamps = data["timestamps"]
    from_ids = data["from_ids"]
    to_ids = data["to_ids"]
    received_log, paid_log, currency_match, raw_categories, _ = raw
    remapped_categories = remap_categories(raw_categories, fit_end)
    receive_median = median_by_category(received_log, raw_categories[:, 2], fit_end)
    paid_median = median_by_category(paid_log, raw_categories[:, 3], fit_end)
    hour = (timestamps % 86_400) / 86_400.0
    weekday = ((timestamps // 86_400) + 4) % 7  # 1970-01-01 was Thursday.
    numeric = np.column_stack((
        received_log,
        paid_log,
        received_log - receive_median[raw_categories[:, 2]],
        paid_log - paid_median[raw_categories[:, 3]],
        paid_log - received_log,
        currency_match,
        (from_ids == to_ids).astype(np.float32),
        np.sin(2.0 * np.pi * hour),
        np.cos(2.0 * np.pi * hour),
        np.sin(2.0 * np.pi * weekday / 7.0),
        np.cos(2.0 * np.pi * weekday / 7.0),
    )).astype(np.float32, copy=False)
    matrix_numeric = np.concatenate((base, numeric), axis=1)
    matrix_bank_categories = np.concatenate((matrix_numeric, remapped_categories[:, :2].astype(np.float32)), axis=1)
    matrix_payment_categories = np.concatenate((matrix_numeric, remapped_categories[:, 2:].astype(np.float32)), axis=1)
    matrix_categorical = np.concatenate((matrix_numeric, remapped_categories.astype(np.float32)), axis=1)
    return {
        "graph_only": (base, []),
        "graph_plus_causal_numeric_transaction_attributes": (matrix_numeric, []),
        "graph_plus_causal_bank_categories": (
            matrix_bank_categories,
            list(range(matrix_numeric.shape[1], matrix_bank_categories.shape[1])),
        ),
        "graph_plus_causal_currency_and_payment_categories": (
            matrix_payment_categories,
            list(range(matrix_numeric.shape[1], matrix_payment_categories.shape[1])),
        ),
        "graph_plus_causal_transaction_categories": (
            matrix_categorical,
            list(range(matrix_numeric.shape[1], matrix_categorical.shape[1])),
        ),
    }


def candidate_configurations() -> dict[str, dict[str, object]]:
    return {
        "existing_shape": {
            "objective": "binary", "n_estimators": 900, "learning_rate": 0.05,
            "num_leaves": 15, "max_depth": 4, "min_child_samples": 300,
            "subsample": 0.8, "subsample_freq": 1, "colsample_bytree": 0.9,
            "reg_lambda": 10.0, "min_split_gain": 0.01,
            "random_state": 42, "n_jobs": 6, "verbosity": -1,
        },
        "regularized_attribute_shape": {
            "objective": "binary", "n_estimators": 900, "learning_rate": 0.04,
            "num_leaves": 31, "max_depth": 5, "min_child_samples": 600,
            "subsample": 0.8, "subsample_freq": 1, "colsample_bytree": 0.85,
            "reg_lambda": 25.0, "min_split_gain": 0.02,
            "random_state": 42, "n_jobs": 6, "verbosity": -1,
        },
    }


def capacity_metrics(scores: np.ndarray, labels: np.ndarray, timestamps: np.ndarray) -> dict[str, object]:
    day = timestamps // 86_400
    days = np.unique(day)
    output: dict[str, object] = {"utc_days": len(days), "daily_transaction_capacities": {}}
    positives = int(labels.sum())
    for capacity in REVIEW_CAPACITIES:
        chosen = []
        for one_day in days:
            rows = np.flatnonzero(day == one_day)
            ranked = rows[np.argsort(-scores[rows], kind="stable")]
            chosen.append(ranked[:capacity])
        selected = np.concatenate(chosen)
        tp = int(labels[selected].sum())
        output["daily_transaction_capacities"][str(capacity)] = {
            "transaction_budget_per_day": capacity,
            "selected_transactions": int(len(selected)),
            "true_positives": tp,
            "false_positives": int(len(selected) - tp),
            "precision": tp / len(selected) if len(selected) else 0.0,
            "recall": tp / positives if positives else 0.0,
        }
    return output


def run() -> dict[str, object]:
    if lgb.__version__ != "4.7.0":
        raise RuntimeError(f"expected LightGBM 4.7.0, found {lgb.__version__}")
    manifest_path = WORK / "split_manifest.json"
    output_dir = WORK / "causal_transaction_attribute_ablation"
    report_path = output_dir / "comparison_signal_ablation.json"
    if report_path.exists():
        raise FileExistsError(f"refusing to overwrite {report_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    data = load_development_rows(manifest)
    train_end = data["train_end"]
    validation_end = data["validation_end"]
    internal_end = nearest_timestamp_boundary(data["timestamps"][:train_end], int(train_end * 0.8))
    if len(np.unique(data["labels"][:internal_end])) != 2 or len(np.unique(data["labels"][internal_end:train_end])) != 2:
        raise ValueError("internal chronological split does not contain both classes")
    raw = read_raw_attributes(ROOT / "HI-Small_Trans.csv", data["source_positions"], data["amounts"])
    initial_matrices = build_matrices(data, raw, internal_end)
    configs = candidate_configurations()
    candidates = []
    best_by_feature_set: dict[str, tuple[str, int, float]] = {}
    winner: tuple[str, str, int] | None = None
    winner_ap = -1.0
    for feature_set, (matrix, categorical_columns) in initial_matrices.items():
        for config_name, config in configs.items():
            model = LGBMClassifier(**config)
            model.fit(
                matrix[:internal_end], data["labels"][:internal_end],
                categorical_feature=categorical_columns or "auto",
                eval_set=[(matrix[internal_end:train_end], data["labels"][internal_end:train_end])],
                eval_metric="average_precision",
                callbacks=[lgb.early_stopping(40, first_metric_only=True, verbose=False)],
            )
            best_iteration = int(model.best_iteration_ or model.n_estimators_)
            scores = model.predict_proba(matrix[internal_end:train_end], num_iteration=best_iteration)[:, 1]
            ap = float(average_precision_score(data["labels"][internal_end:train_end], scores))
            candidates.append({
                "feature_set": feature_set,
                "configuration": config_name,
                "internal_chronological_selection_auprc": ap,
                "best_iteration": best_iteration,
                "feature_count": int(matrix.shape[1]),
                "categorical_feature_count": len(categorical_columns),
            })
            existing_for_set = best_by_feature_set.get(feature_set)
            if existing_for_set is None or ap > existing_for_set[2]:
                best_by_feature_set[feature_set] = (config_name, best_iteration, ap)
            if ap > winner_ap:
                winner = (feature_set, config_name, best_iteration)
                winner_ap = ap
    if winner is None:
        raise RuntimeError("no candidate fit completed")
    final_matrices = build_matrices(data, raw, train_end)
    selected_features, selected_config, best_iteration = winner
    validation_labels = data["labels"][train_end:validation_end]
    validation_timestamps = data["timestamps"][train_end:validation_end]
    baseline = Booster(model_file=str(WORK / "lgbm_model.txt"))
    baseline_scores = baseline.predict(data["base"][train_end:validation_end])

    def metrics(name: str, scores: np.ndarray) -> dict[str, object]:
        return {
            "model": name,
            "validation_auprc": float(average_precision_score(validation_labels, scores)),
            "validation_roc_auc": float(roc_auc_score(validation_labels, scores)),
            "validation_prevalence": float(validation_labels.mean()),
            "review_capacity_metrics": capacity_metrics(scores, validation_labels, validation_timestamps),
        }

    validation_ablation = []
    for feature_set, (feature_config, feature_iteration, feature_ap) in best_by_feature_set.items():
        matrix, categorical = final_matrices[feature_set]
        model = LGBMClassifier(**{**configs[feature_config], "n_estimators": feature_iteration})
        model.fit(
            matrix[:train_end], data["labels"][:train_end],
            categorical_feature=categorical or "auto",
        )
        scores = model.predict_proba(matrix[train_end:validation_end])[:, 1]
        validation_ablation.append({
            **metrics(feature_set, scores),
            "selected_configuration_by_internal_train_split": feature_config,
            "selected_best_iteration_by_internal_train_split": feature_iteration,
            "internal_selection_auprc": feature_ap,
        })
    category_counts = {name: len(codes) for name, codes in zip(RAW_CATEGORY_NAMES, raw[4])}
    report = {
        "study": "causal transaction-attribute ablation on event-time-v3 graph features",
        "development_only": True,
        "test_rows_loaded": False,
        "test_labels_used": False,
        "release_artifacts_modified": False,
        "model_threshold_alert_release_files_modified": False,
        "source_label_column_read": False,
        "same_timestamp_policy": manifest["same_timestamp_policy"],
        "input_paths": {
            "event_time_features": "event_time_v3/ml_features.csv",
            "event_time_mapping": "event_time_v3/ordered_transactions.csv",
            "transaction_attributes": "HI-Small_Trans.csv",
        },
        "input_hashes": {
            "features": sha256(WORK / "ml_features.csv"),
            "mapping": sha256(WORK / "ordered_transactions.csv"),
            "raw_transactions": sha256(ROOT / "HI-Small_Trans.csv"),
            "saved_baseline_model": sha256(WORK / "lgbm_model.txt"),
        },
        "feature_sets": {
            "graph_only": FEATURES,
            "graph_plus_causal_numeric_transaction_attributes": [
                *FEATURES, "log_amount_received", "log_amount_paid",
                "received_currency_log_amount_minus_train_median",
                "payment_currency_log_amount_minus_train_median",
                "log_paid_minus_log_received", "same_currency", "self_transfer",
                "hour_sin", "hour_cos", "weekday_sin", "weekday_cos",
            ],
            "graph_plus_causal_bank_categories": ["all numeric attributes", "From Bank", "To Bank"],
            "graph_plus_causal_currency_and_payment_categories": [
                "all numeric attributes", "Receiving Currency", "Payment Currency", "Payment Format",
            ],
            "graph_plus_causal_transaction_categories": [
                "all numeric attributes", *RAW_CATEGORY_NAMES,
            ],
        },
        "preprocessing": {
            "static_amount_statistics": "Per-currency median log amounts fit on the fit partition only; later rows use frozen fit medians.",
            "categorical_vocabulary": "Per-column category codes are fit on the fit partition only; unseen later categories use missing code -1.",
            "excluded_fields": ["Account", "To Account", "Is Laundering"],
            "reason": "Account identifiers risk memorizing entities; labels must never be model inputs.",
            "category_counts_observed_in_development_data": category_counts,
        },
        "split_ranges": {
            "internal_fit": [0, internal_end],
            "internal_chronological_selection": [internal_end, train_end],
            "full_train_refit": [0, train_end],
            "validation_diagnostic": [train_end, validation_end],
            "test": "not loaded",
        },
        "candidate_results": candidates,
        "selection": {
            "rule": "highest internal chronological-selection AUPRC",
            "selected_feature_set": selected_features,
            "selected_configuration": selected_config,
            "selected_best_iteration": best_iteration,
            "internal_selection_auprc": winner_ap,
            "validation_is_previously_examined_development_evidence": True,
        },
        "validation_comparison": [
            metrics("saved_event_time_v3_baseline", baseline_scores),
            next(metric for metric in validation_ablation if metric["model"] == selected_features),
        ],
        "validation_feature_ablation": validation_ablation,
        "interpretation": "The payment format and currency fields may encode synthetic-data generator behavior. This study measures benchmark ranking on the existing historical data only; it does not establish real-world AML performance or authorize a release.",
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    result = run()
    print(json.dumps({
        "report": str(WORK / "causal_transaction_attribute_ablation/comparison_signal_ablation.json"),
        "selected": result["selection"],
        "validation": result["validation_comparison"],
        "test_rows_loaded": result["test_rows_loaded"],
    }, indent=2))
