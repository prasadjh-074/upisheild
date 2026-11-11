#!/usr/bin/env python3
"""Run the preregistered independent confirmation experiment in one directory.

The Go event-time replay is run separately before this script. This script
converts the IBM transaction CSV to the repository's five-column event-time
input, fits only on the chronological training partition, selects thresholds
from validation, and scores the confirmation partition once.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import lightgbm as lgb
import numpy as np
import polars as pl
from lightgbm import LGBMClassifier
from sklearn.metrics import average_precision_score, precision_score, recall_score

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ml.threshold_policy import (  # noqa: E402
    DEFAULT_MIN_VALIDATION_CANDIDATES,
    DEFAULT_MIN_WILSON_LOWER_BOUND,
    DEFAULT_TARGET_PRECISION,
    WILSON_Z_95,
)

BASE_FEATURES = [
    "TxAmount", "Sender_InAmt24h", "Sender_OutAmt24h",
    "Sender_InPeerDegree24h", "Sender_OutPeerDegree24h",
    "Sender_PassRatio24h", "Sender_HoldMins24h", "Receiver_InAmt24h",
    "Receiver_OutAmt24h", "Receiver_InPeerDegree24h",
    "Receiver_OutPeerDegree24h", "Rule_Hit",
]
RAW_REQUIRED = [
    "Timestamp", "From Bank", "Account", "To Bank", "Account",
    "Amount Received", "Receiving Currency", "Amount Paid",
    "Payment Currency", "Payment Format", "Is Laundering",
]
RAW_CATEGORY_FIELDS = ("Receiving Currency", "Payment Currency", "Payment Format")
REVIEW_CAPACITIES = (50, 250, 1000, 5000)
MODEL_CONFIGS = {
    "numeric_transaction_context": {
        "shape": "existing_shape",
        "boosting_rounds": 327,
        "objective": "binary",
        "learning_rate": 0.05,
        "num_leaves": 15,
        "max_depth": 4,
        "min_child_samples": 300,
        "subsample": 0.8,
        "subsample_freq": 1,
        "colsample_bytree": 0.9,
        "reg_lambda": 10.0,
        "min_split_gain": 0.01,
    },
    "currency_payment_benchmark": {
        "shape": "regularized_attribute_shape",
        "boosting_rounds": 547,
        "objective": "binary",
        "learning_rate": 0.04,
        "num_leaves": 31,
        "max_depth": 5,
        "min_child_samples": 600,
        "subsample": 0.8,
        "subsample_freq": 1,
        "colsample_bytree": 0.85,
        "reg_lambda": 25.0,
        "min_split_gain": 0.02,
    },
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def json_dump(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def parse_timestamp(value: str, cache: dict[str, int]) -> int:
    cached = cache.get(value)
    if cached is not None:
        return cached
    parsed = datetime.strptime(value, "%Y/%m/%d %H:%M").replace(tzinfo=timezone.utc)
    result = int(parsed.timestamp())
    cache[value] = result
    return result


def prepare_clean_input(raw_path: Path, clean_path: Path) -> dict[str, object]:
    """Convert the labelled IBM CSV without changing the downloaded source."""
    raw_hash = sha256(raw_path)
    account_ids: dict[tuple[str, str], int] = {}
    timestamp_cache: dict[str, int] = {}
    label_counts = {"0": 0, "1": 0}
    min_ts: int | None = None
    max_ts: int | None = None
    adjacent_out_of_order = 0
    previous_ts: str | None = None
    rows = 0
    clean_path.parent.mkdir(parents=True, exist_ok=True)
    with raw_path.open("r", newline="", encoding="utf-8-sig") as source, clean_path.open("x", newline="", encoding="utf-8") as target:
        reader = csv.reader(source)
        writer = csv.writer(target, lineterminator="\n")
        header = next(reader)
        if header != RAW_REQUIRED:
            raise ValueError(f"unexpected LI transaction header: {header!r}")
        writer.writerow(["timestamp", "from_id", "to_id", "amount", "is_laundering"])

        def account_id(bank: str, account: str) -> int:
            key = (bank, account)
            value = account_ids.get(key)
            if value is None:
                value = len(account_ids)
                account_ids[key] = value
            return value

        for row in reader:
            if len(row) != len(RAW_REQUIRED):
                raise ValueError(f"row {rows} has {len(row)} fields, expected {len(RAW_REQUIRED)}")
            timestamp_text = row[0]
            timestamp = parse_timestamp(timestamp_text, timestamp_cache)
            label = row[10]
            if label not in label_counts:
                raise ValueError(f"row {rows} has invalid label {label!r}")
            label_counts[label] += 1
            if previous_ts is not None and timestamp_text < previous_ts:
                adjacent_out_of_order += 1
            previous_ts = timestamp_text
            min_ts = timestamp if min_ts is None else min(min_ts, timestamp)
            max_ts = timestamp if max_ts is None else max(max_ts, timestamp)
            from_id = account_id(row[1], row[2])
            to_id = account_id(row[3], row[4])
            writer.writerow([timestamp, from_id, to_id, row[7], label])
            rows += 1
    result = {
        "raw_path": str(raw_path),
        "raw_sha256": raw_hash,
        "raw_rows": rows,
        "raw_header": RAW_REQUIRED,
        "clean_path": str(clean_path),
        "clean_sha256": sha256(clean_path),
        "clean_rows": rows,
        "unique_account_ids": len(account_ids),
        "label_counts": label_counts,
        "min_timestamp": min_ts,
        "max_timestamp": max_ts,
        "timestamp_cache_entries": len(timestamp_cache),
        "source_adjacent_out_of_order_rows": adjacent_out_of_order,
        "source_order_is_not_event_order": adjacent_out_of_order > 0,
    }
    return result


def nearest_boundary(timestamps: np.ndarray, target: int, lower: int, upper: int) -> int:
    boundaries = np.flatnonzero(timestamps[1:] != timestamps[:-1]) + 1
    boundaries = boundaries[(boundaries >= lower) & (boundaries <= upper)]
    if boundaries.size == 0:
        raise ValueError("cannot form timestamp-group-preserving chronological splits")
    return int(boundaries[np.argmin(np.abs(boundaries - target))])


def wilson(successes: int, total: int) -> tuple[float, float]:
    if total <= 0:
        return 0.0, 0.0
    p = successes / total
    z2 = WILSON_Z_95 * WILSON_Z_95
    denominator = 1.0 + z2 / total
    center = (p + z2 / (2.0 * total)) / denominator
    half = WILSON_Z_95 * np.sqrt(p * (1.0 - p) / total + z2 / (4.0 * total * total)) / denominator
    return float(center - half), float(center + half)


def binary_metrics(labels: np.ndarray, scores: np.ndarray, threshold: float) -> dict[str, object]:
    predictions = scores >= threshold
    count = int(predictions.sum())
    tp = int(np.logical_and(predictions, labels == 1).sum())
    lower, upper = wilson(tp, count)
    return {
        "auprc": float(average_precision_score(labels, scores)),
        "precision": float(precision_score(labels, predictions, zero_division=0)),
        "recall": float(recall_score(labels, predictions, zero_division=0)),
        "alert_count": count,
        "true_positives": tp,
        "false_positives": count - tp,
        "false_negatives": int(np.logical_and(~predictions, labels == 1).sum()),
        "wilson_95": {"lower": lower, "upper": upper},
        "threshold": float(threshold),
    }


def select_threshold(labels: np.ndarray, scores: np.ndarray) -> dict[str, object]:
    """Select the shared policy threshold without retaining millions of rows."""
    order = np.argsort(-scores, kind="mergesort")
    sorted_scores = scores[order]
    sorted_labels = labels[order]
    starts = np.r_[0, np.flatnonzero(sorted_scores[1:] != sorted_scores[:-1]) + 1]
    ends = np.r_[starts[1:], len(sorted_scores)]
    cumulative = np.cumsum(sorted_labels, dtype=np.int64)
    positives = int(labels.sum())
    best: tuple[float, float, int, int] | None = None
    eligible_count = 0
    for start, end in zip(starts, ends, strict=True):
        candidate_count = int(end)
        tp = int(cumulative[end - 1])
        precision = tp / candidate_count
        lower, upper = wilson(tp, candidate_count)
        if candidate_count < DEFAULT_MIN_VALIDATION_CANDIDATES or precision < DEFAULT_TARGET_PRECISION or lower < DEFAULT_MIN_WILSON_LOWER_BOUND:
            continue
        eligible_count += 1
        recall = tp / positives if positives else 0.0
        key = (-recall, float(sorted_scores[start]), -candidate_count, candidate_count - tp)
        if best is None or key < best:
            best = key
    if best is None:
        return {
            "threshold": 1.0,
            "selection_succeeded": False,
            "eligible_threshold_count": eligible_count,
            "policy": {
                "minimum_validation_candidates": DEFAULT_MIN_VALIDATION_CANDIDATES,
                "target_precision": DEFAULT_TARGET_PRECISION,
                "minimum_wilson_lower_bound": DEFAULT_MIN_WILSON_LOWER_BOUND,
                "fallback": 1.0,
            },
        }
    return {
        "threshold": best[1],
        "selection_succeeded": True,
        "eligible_threshold_count": eligible_count,
        "policy": {
            "minimum_validation_candidates": DEFAULT_MIN_VALIDATION_CANDIDATES,
            "target_precision": DEFAULT_TARGET_PRECISION,
            "minimum_wilson_lower_bound": DEFAULT_MIN_WILSON_LOWER_BOUND,
            "fallback": 1.0,
        },
    }


def capacity_metrics(scores: np.ndarray, labels: np.ndarray, timestamps: np.ndarray) -> dict[str, object]:
    days = np.unique(timestamps // 86_400)
    positives = int(labels.sum())
    output: dict[str, object] = {"utc_days": int(len(days)), "reviews_per_day": {}}
    for capacity in REVIEW_CAPACITIES:
        selected: list[np.ndarray] = []
        for day in days:
            rows = np.flatnonzero((timestamps // 86_400) == day)
            ranked = rows[np.argsort(-scores[rows], kind="stable")]
            selected.append(ranked[:capacity])
        chosen = np.concatenate(selected) if selected else np.empty(0, dtype=np.int64)
        tp = int(labels[chosen].sum())
        lower, upper = wilson(tp, len(chosen))
        output["reviews_per_day"][str(capacity)] = {
            "capacity": capacity,
            "selected_transactions": int(len(chosen)),
            "true_positives": tp,
            "false_positives": int(len(chosen) - tp),
            "precision": tp / len(chosen) if len(chosen) else 0.0,
            "recall": tp / positives if positives else 0.0,
            "wilson_95": {"lower": lower, "upper": upper},
        }
    return output


def load_event_time(graph_dir: Path) -> tuple[np.ndarray, ...]:
    feature_path = graph_dir / "ml_features.csv"
    mapping_path = graph_dir / "ordered_transactions.csv"
    feature_frame = pl.read_csv(
        feature_path,
        columns=["Timestamp", *BASE_FEATURES, "Is_Laundering"],
        schema_overrides={"Timestamp": pl.Int64, "Is_Laundering": pl.Int8},
        infer_schema_length=10_000,
    )
    mapping = pl.read_csv(
        mapping_path,
        columns=["EventTimePosition", "SourceRowPosition", "Timestamp", "FromID", "ToID", "Amount", "Is_Laundering"],
        schema_overrides={
            "EventTimePosition": pl.Int64, "SourceRowPosition": pl.Int64,
            "Timestamp": pl.Int64, "FromID": pl.UInt32, "ToID": pl.UInt32,
            "Amount": pl.Float64, "Is_Laundering": pl.Int8,
        },
        infer_schema_length=10_000,
    )
    if feature_frame.height != mapping.height:
        raise ValueError("feature and mapping row counts differ")
    n = mapping.height
    event_positions = mapping["EventTimePosition"].to_numpy()
    if not np.array_equal(event_positions, np.arange(n, dtype=np.int64)):
        raise ValueError("event-time positions are not contiguous")
    timestamps = mapping["Timestamp"].to_numpy().astype(np.int64, copy=False)
    source_positions = mapping["SourceRowPosition"].to_numpy().astype(np.int64, copy=False)
    labels = mapping["Is_Laundering"].to_numpy().astype(np.int8, copy=False)
    if not np.array_equal(timestamps, feature_frame["Timestamp"].to_numpy()):
        raise ValueError("feature and mapping timestamps differ")
    if not np.array_equal(labels, feature_frame["Is_Laundering"].to_numpy()):
        raise ValueError("feature and mapping labels differ")
    if np.any(timestamps[1:] < timestamps[:-1]):
        raise ValueError("event-time mapping is not timestamp ordered")
    same = timestamps[1:] == timestamps[:-1]
    if np.any(source_positions[1:][same] < source_positions[:-1][same]):
        raise ValueError("equal-timestamp source order is not stable")
    if np.unique(source_positions).size != n or source_positions.min() != 0 or source_positions.max() != n - 1:
        raise ValueError("source-row positions are not a permutation")
    base = feature_frame.select(BASE_FEATURES).to_numpy().astype(np.float32, copy=False)
    from_ids = mapping["FromID"].to_numpy().astype(np.int64, copy=False)
    to_ids = mapping["ToID"].to_numpy().astype(np.int64, copy=False)
    amounts = mapping["Amount"].to_numpy().astype(np.float64, copy=False)
    return base, timestamps, source_positions, from_ids, to_ids, amounts, labels


def read_raw_attributes(raw_path: Path, source_positions: np.ndarray, amounts: np.ndarray) -> tuple[np.ndarray, ...]:
    n = len(source_positions)
    event_for_source = np.empty(n, dtype=np.int64)
    event_for_source[source_positions] = np.arange(n, dtype=np.int64)
    received_log = np.empty(n, dtype=np.float32)
    paid_log = np.empty(n, dtype=np.float32)
    categories = np.empty((n, len(RAW_CATEGORY_FIELDS)), dtype=np.int32)
    category_maps: list[dict[str, int]] = [dict() for _ in RAW_CATEGORY_FIELDS]
    amount_mismatches = 0
    found = 0
    with raw_path.open("r", newline="", encoding="utf-8-sig") as source:
        reader = csv.reader(source)
        header = next(reader)
        if header != RAW_REQUIRED:
            raise ValueError("raw header changed between preflight and feature derivation")
        for source_position, row in enumerate(reader):
            event_position = int(event_for_source[source_position])
            received = float(row[5])
            paid = float(row[7])
            if not np.isclose(paid, amounts[event_position], rtol=0, atol=1e-6):
                amount_mismatches += 1
            received_log[event_position] = np.log1p(received)
            paid_log[event_position] = np.log1p(paid)
            for column, field in enumerate(RAW_CATEGORY_FIELDS):
                index = {"Receiving Currency": 6, "Payment Currency": 8, "Payment Format": 9}[field]
                value = row[index]
                mapping = category_maps[column]
                categories[event_position, column] = mapping.setdefault(value, len(mapping))
            found += 1
    if found != n:
        raise ValueError(f"raw rows {found} differ from event-time rows {n}")
    if amount_mismatches:
        raise ValueError(f"{amount_mismatches} raw paid amounts differ from event-time mapping")
    return received_log, paid_log, categories, category_maps


def fit_transformations(received_log: np.ndarray, paid_log: np.ndarray, categories: np.ndarray, train_end: int) -> tuple[np.ndarray, np.ndarray, dict[str, object]]:
    remapped = np.full(categories.shape, -1, dtype=np.int32)
    vocab: dict[str, object] = {}
    medians: dict[str, object] = {}
    names = list(RAW_CATEGORY_FIELDS)
    for column, name in enumerate(names):
        train_codes = np.unique(categories[:train_end, column])
        lookup = np.full(int(categories[:, column].max()) + 1, -1, dtype=np.int32)
        lookup[train_codes] = np.arange(len(train_codes), dtype=np.int32)
        remapped[:, column] = lookup[categories[:, column]]
        vocab[name] = {
            "fit_category_count": int(len(train_codes)),
            "all_category_count": int(len(np.unique(categories[:, column]))),
            "unknown_validation_count": int((remapped[train_end:, column] < 0).sum()),
            "unknown_confirmation_count": None,
        }
        medians[name] = {}
    for column, name in ((0, "Receiving Currency"), (1, "Payment Currency")):
        global_median = float(np.median((received_log if column == 0 else paid_log)[:train_end]))
        values = received_log if column == 0 else paid_log
        for code in np.unique(categories[:, column]):
            fit_values = values[:train_end][categories[:train_end, column] == code]
            medians[name][str(int(code))] = float(np.median(fit_values)) if len(fit_values) else global_median
        medians[name]["__global_training_median__"] = global_median
    medians["Payment Format"] = {"not_applicable": True}
    return remapped, np.array([float(np.median(received_log[:train_end])), float(np.median(paid_log[:train_end]))], dtype=np.float32), {"category_vocabularies": vocab, "currency_medians_by_global_code": medians}


def build_memmap_features(base: np.ndarray, timestamps: np.ndarray, from_ids: np.ndarray, to_ids: np.ndarray, received_log: np.ndarray, paid_log: np.ndarray, remapped: np.ndarray, same_currency: np.ndarray, receive_medians: np.ndarray, payment_medians: np.ndarray, out_path: Path, benchmark: bool) -> np.memmap:
    width = len(BASE_FEATURES) + 11 + (3 if benchmark else 0)
    matrix = np.memmap(out_path, dtype=np.float32, mode="w+", shape=(len(timestamps), width))
    chunk = 250_000
    for start in range(0, len(timestamps), chunk):
        end = min(start + chunk, len(timestamps))
        ts = timestamps[start:end]
        hour = (ts % 86_400) / 86_400.0
        weekday = ((ts // 86_400) + 4) % 7
        receive_codes = remapped[start:end, 0]
        payment_codes = remapped[start:end, 1]
        # Unknown currencies use the overall training median, giving a finite
        # numeric feature while the categorical benchmark receives missing -1.
        numeric = np.column_stack((
            received_log[start:end], paid_log[start:end],
            received_log[start:end] - receive_medians[start:end],
            paid_log[start:end] - payment_medians[start:end],
            paid_log[start:end] - received_log[start:end],
            same_currency[start:end],
            (from_ids[start:end] == to_ids[start:end]).astype(np.float32),
            np.sin(2.0 * np.pi * hour), np.cos(2.0 * np.pi * hour),
            np.sin(2.0 * np.pi * weekday / 7.0), np.cos(2.0 * np.pi * weekday / 7.0),
        )).astype(np.float32, copy=False)
        matrix[start:end, :len(BASE_FEATURES)] = base[start:end]
        matrix[start:end, len(BASE_FEATURES):len(BASE_FEATURES) + 11] = numeric
        if benchmark:
            matrix[start:end, len(BASE_FEATURES) + 11:] = remapped[start:end].astype(np.float32)
    matrix.flush()
    return matrix


def model_for(config: dict[str, object]) -> LGBMClassifier:
    return LGBMClassifier(
        objective=config["objective"], n_estimators=config["boosting_rounds"],
        learning_rate=config["learning_rate"], num_leaves=config["num_leaves"],
        max_depth=config["max_depth"], min_child_samples=config["min_child_samples"],
        subsample=config["subsample"], subsample_freq=config["subsample_freq"],
        colsample_bytree=config["colsample_bytree"], reg_lambda=config["reg_lambda"],
        min_split_gain=config["min_split_gain"], random_state=42, n_jobs=6, verbosity=-1,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--graph-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--prepare-only", action="store_true", help="convert and validate the raw source, then stop before graph/model work")
    args = parser.parse_args()
    out = args.out_dir
    out.mkdir(parents=True, exist_ok=True)
    clean_path = args.graph_dir / "LI-Small_Clean.csv"
    started = time.time()
    input_manifest_path = out / "input_manifest.json"
    if clean_path.exists():
        if not input_manifest_path.is_file():
            raise FileExistsError(f"derived input exists without its manifest: {clean_path}")
        input_info = json.loads(input_manifest_path.read_text(encoding="utf-8"))
        if input_info["raw_sha256"] != sha256(args.raw) or input_info["clean_sha256"] != sha256(clean_path):
            raise ValueError("raw or derived input changed since conversion")
    else:
        input_info = prepare_clean_input(args.raw, clean_path)
        json_dump(input_manifest_path, input_info)
    if args.prepare_only:
        print(json.dumps(input_info, indent=2, sort_keys=True))
        return
    base, timestamps, source_positions, from_ids, to_ids, amounts, labels = load_event_time(args.graph_dir)
    n = len(labels)
    if n != input_info["raw_rows"]:
        raise ValueError("event-time output row count differs from raw input")
    train_end = nearest_boundary(timestamps, int(n * 0.60), 1, n - 2)
    validation_end = nearest_boundary(timestamps, int(n * 0.80), train_end + 1, n - 1)
    labels_train = labels[:train_end]
    labels_validation = labels[train_end:validation_end]
    labels_confirmation = labels[validation_end:]
    for name, values in (("train", labels_train), ("validation", labels_validation), ("confirmation", labels_confirmation)):
        if not np.array_equal(np.unique(values), np.array([0, 1], dtype=values.dtype)):
            raise ValueError(f"{name} partition does not contain both classes")
    received_log, paid_log, categories, category_maps = read_raw_attributes(args.raw, source_positions, amounts)
    remapped, global_medians, preprocessing = fit_transformations(received_log, paid_log, categories, train_end)
    receive_medians = np.full(len(received_log), float(global_medians[0]), dtype=np.float32)
    payment_medians = np.full(len(paid_log), float(global_medians[1]), dtype=np.float32)
    for code in np.unique(categories[:train_end, 0]):
        rows = categories[:train_end, 0] == code
        receive_medians[categories[:, 0] == code] = np.float32(np.median(received_log[:train_end][rows]))
    for code in np.unique(categories[:train_end, 1]):
        rows = categories[:train_end, 1] == code
        payment_medians[categories[:, 1] == code] = np.float32(np.median(paid_log[:train_end][rows]))
    preprocessing["raw_category_names"] = list(RAW_CATEGORY_FIELDS)
    preprocessing["fit_partition"] = [0, train_end]
    preprocessing["validation_partition"] = [train_end, validation_end]
    preprocessing["confirmation_partition"] = [validation_end, n]
    preprocessing["category_mapping_policy"] = "fit on train only; unseen validation/confirmation categories are -1"
    preprocessing["currency_normalization_policy"] = "currency medians fit on train only; unseen currency uses overall train median fallback"
    preprocessing["global_training_medians"] = {"received_log": float(global_medians[0]), "paid_log": float(global_medians[1])}
    preprocessing["category_maps"] = {name: mapping for name, mapping in zip(RAW_CATEGORY_FIELDS, category_maps, strict=True)}
    preprocessing["category_vocabularies"]["Receiving Currency"]["unknown_confirmation_count"] = int((remapped[validation_end:, 0] < 0).sum())
    preprocessing["category_vocabularies"]["Payment Currency"]["unknown_confirmation_count"] = int((remapped[validation_end:, 1] < 0).sum())
    preprocessing["category_vocabularies"]["Payment Format"]["unknown_confirmation_count"] = int((remapped[validation_end:, 2] < 0).sum())
    json_dump(out / "preprocessing.json", preprocessing)

    # The labels are not used for any decision after this point until the
    # single confirmation scoring block below.
    numeric_path = out / "numeric_features.f32"
    benchmark_path = out / "currency_payment_features.f32"
    same_currency = (categories[:, 0] == categories[:, 1]).astype(np.float32)
    numeric_matrix = build_memmap_features(base, timestamps, from_ids, to_ids, received_log, paid_log, remapped, same_currency, receive_medians, payment_medians, numeric_path, benchmark=False)
    del base, received_log, paid_log, categories

    split_manifest = {
        "train": [0, train_end],
        "validation": [train_end, validation_end],
        "confirmation": [validation_end, n],
        "boundary_policy": "60/20/20 chronological event-time positions; timestamp groups kept intact",
        "confirmation_outcome_maturity_cutoff": int(timestamps[-1]),
    }
    json_dump(out / "split_manifest.json", split_manifest)

    results: dict[str, object] = {}
    for candidate_id, config in MODEL_CONFIGS.items():
        is_benchmark = candidate_id == "currency_payment_benchmark"
        if is_benchmark:
            benchmark_matrix = np.memmap(benchmark_path, dtype=np.float32, mode="w+", shape=(n, len(BASE_FEATURES) + 14))
            for start in range(0, n, 250_000):
                end = min(start + 250_000, n)
                benchmark_matrix[start:end, :-3] = numeric_matrix[start:end]
                benchmark_matrix[start:end, -3:] = remapped[start:end].astype(np.float32)
            benchmark_matrix.flush()
            matrix = benchmark_matrix
            categorical_columns = list(range(len(BASE_FEATURES) + 11, len(BASE_FEATURES) + 14))
        else:
            matrix = numeric_matrix
            categorical_columns = []
        model = model_for(config)
        model.fit(matrix[:train_end], labels_train, categorical_feature=categorical_columns or "auto")
        validation_scores = model.predict_proba(matrix[train_end:validation_end])[:, 1]
        threshold = select_threshold(labels_validation, validation_scores)
        selected_threshold = float(threshold["threshold"])
        model_path = out / f"{candidate_id}.model.txt"
        model.booster_.save_model(str(model_path), num_iteration=config["boosting_rounds"])
        threshold_path = out / f"{candidate_id}.threshold.txt"
        threshold_path.write_text(f"{selected_threshold:.17g}\n", encoding="utf-8")

        # This is the sole confirmation scoring and label-metric block.
        confirmation_scores = model.predict_proba(matrix[validation_end:])[:, 1]
        confirmation_metrics = binary_metrics(labels_confirmation, confirmation_scores, selected_threshold)
        confirmation_metrics["review_capacity_metrics"] = capacity_metrics(confirmation_scores, labels_confirmation, timestamps[validation_end:])
        gate = {
            "minimum_alerts": 25,
            "minimum_precision": 0.90,
            "minimum_wilson_lower_bound": 0.90,
            "passed": bool(
                confirmation_metrics["alert_count"] >= 25
                and confirmation_metrics["precision"] >= 0.90
                and confirmation_metrics["wilson_95"]["lower"] >= 0.90
            ),
        }
        results[candidate_id] = {
            "model_config": config,
            "threshold_selection": threshold,
            "validation_metrics": binary_metrics(labels_validation, validation_scores, selected_threshold),
            "confirmation_metrics": confirmation_metrics,
            "promotion_gate": gate,
            "release_status": "manual_review_only",
            "automated_actions_allowed": False,
            "model_sha256": sha256(model_path),
            "threshold_sha256": sha256(threshold_path),
            "model_path": str(model_path),
            "threshold_path": str(threshold_path),
            "confirmation_score_passes": 1,
        }
        model.booster_.free_dataset()
        del model, validation_scores, confirmation_scores, matrix
        if is_benchmark:
            del benchmark_matrix

    development_path = ROOT / "event_time_v3/causal_transaction_attribute_ablation/comparison_signal_ablation.json"
    development = json.loads(development_path.read_text(encoding="utf-8"))
    development_by_name = {item["model"]: item for item in development["validation_feature_ablation"]}
    drift: dict[str, object] = {}
    name_map = {
        "numeric_transaction_context": "graph_plus_causal_numeric_transaction_attributes",
        "currency_payment_benchmark": "graph_plus_causal_currency_and_payment_categories",
    }
    for candidate_id, development_name in name_map.items():
        dev = development_by_name[development_name]
        conf = results[candidate_id]["confirmation_metrics"]
        cap_drift = {}
        for cap in REVIEW_CAPACITIES:
            dev_cap = dev["review_capacity_metrics"]["daily_transaction_capacities"][str(cap)]
            conf_cap = conf["review_capacity_metrics"]["reviews_per_day"][str(cap)]
            cap_drift[str(cap)] = {
                "auprc_not_applicable": False,
                "development_validation_precision": dev_cap["precision"],
                "confirmation_precision": conf_cap["precision"],
                "precision_delta_confirmation_minus_development": conf_cap["precision"] - dev_cap["precision"],
                "development_validation_recall": dev_cap["recall"],
                "confirmation_recall": conf_cap["recall"],
                "recall_delta_confirmation_minus_development": conf_cap["recall"] - dev_cap["recall"],
            }
        drift[candidate_id] = {
            "development_source": str(development_path),
            "development_validation_auprc": dev["validation_auprc"],
            "confirmation_auprc": results[candidate_id]["confirmation_metrics"]["auprc"],
            "auprc_delta_confirmation_minus_development": results[candidate_id]["confirmation_metrics"]["auprc"] - dev["validation_auprc"],
            "development_validation_prevalence": dev["validation_prevalence"],
            "confirmation_prevalence": float(labels_confirmation.mean()),
            "prevalence_delta_confirmation_minus_development": float(labels_confirmation.mean()) - dev["validation_prevalence"],
            "review_capacity_drift": cap_drift,
        }

    report = {
        "status": "complete",
        "study": "independent LI-Small confirmation of frozen causal transaction-attribute candidates",
        "release_status": "manual_review_only",
        "automated_actions_allowed": False,
        "frozen_spec_path": "event_time_v3/causal_transaction_attribute_ablation/confirmation_candidate_spec.json",
        "frozen_spec_sha256": sha256(ROOT / "event_time_v3/causal_transaction_attribute_ablation/confirmation_candidate_spec.json"),
        "source": input_info,
        "event_time_graph": {
            "graph_dir": str(args.graph_dir),
            "summary_path": str(args.graph_dir / "run_summary.json"),
            "summary_sha256": sha256(args.graph_dir / "run_summary.json"),
            "same_timestamp_policy": "every equal-timestamp row derives features from graph state before the group; group applied after emission",
            "graph_window_seconds": 86400,
            "event_order": "Timestamp ascending, SourceRowPosition ascending",
            "equal_timestamp_isolation": True,
        },
        "split": {
            "train": {"start": 0, "end": train_end, "rows": train_end, "positive_count": int(labels_train.sum()), "timestamp_start": int(timestamps[0]), "timestamp_end": int(timestamps[train_end - 1])},
            "validation": {"start": train_end, "end": validation_end, "rows": validation_end - train_end, "positive_count": int(labels_validation.sum()), "timestamp_start": int(timestamps[train_end]), "timestamp_end": int(timestamps[validation_end - 1])},
            "confirmation": {"start": validation_end, "end": n, "rows": n - validation_end, "positive_count": int(labels_confirmation.sum()), "timestamp_start": int(timestamps[validation_end]), "timestamp_end": int(timestamps[-1]), "outcome_maturity_cutoff": int(timestamps[-1])},
            "labels_used_for_selection": "train and validation only",
            "confirmation_evaluated_once": True,
        },
        "feature_candidates": {
            "numeric_transaction_context": [*BASE_FEATURES, "log_amount_received", "log_amount_paid", "received_currency_log_amount_minus_train_median", "payment_currency_log_amount_minus_train_median", "log_paid_minus_log_received", "same_currency", "self_transfer", "hour_sin", "hour_cos", "weekday_sin", "weekday_cos"],
            "currency_payment_benchmark": ["numeric_transaction_context", "Receiving Currency", "Payment Currency", "Payment Format"],
            "account_identifiers_in_model": False,
            "bank_identifiers_in_model": False,
            "labels_in_model": False,
            "auprc_applicability": "applicable to these probabilistic LightGBM candidates; deterministic binary rule AUPRC would be inapplicable",
        },
        "preprocessing_path": str(out / "preprocessing.json"),
        "candidates": results,
        "drift_against_hi_small_development": drift,
        "development_comparison_path": str(development_path),
        "limitations": [
            "LI-Small is independent compatible confirmation data but shares the synthetic IBM AML family; results may encode generator behaviour.",
            "The frozen candidates remain research-only and do not replace the saved event-time-v3 model or threshold.",
            "A passing confirmation gate would not enable automated actions; release status remains manual_review_only by frozen specification.",
        ],
        "runtime": {
            "python": platform.python_version(),
            "lightgbm": lgb.__version__,
            "numpy": np.__version__,
            "polars": pl.__version__,
            "platform": platform.platform(),
            "elapsed_seconds": time.time() - started,
        },
    }
    json_dump(out / "confirmation_report.json", report)
    report_lines = [
        "# Independent LI-Small confirmation experiment",
        "",
        "Status: **complete; research-only; manual review only**.",
        "",
        f"Input SHA-256: `{input_info['raw_sha256']}`. The confirmation partition was scored exactly once after train-only preprocessing and validation-only threshold selection.",
        "",
        "## Final candidate results",
        "",
        "| Candidate | Confirmation AUPRC | Precision | Recall | Alerts | Wilson 95% lower | Gate |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for candidate_id in MODEL_CONFIGS:
        metrics = results[candidate_id]["confirmation_metrics"]
        gate = results[candidate_id]["promotion_gate"]["passed"]
        report_lines.append(f"| `{candidate_id}` | {metrics['auprc']:.6f} | {metrics['precision']:.4%} | {metrics['recall']:.4%} | {metrics['alert_count']:,} | {metrics['wilson_95']['lower']:.4%} | {'passed' if gate else 'not passed'} |")
    report_lines.extend([
        "",
        "All releases remain `manual_review_only`; no automated action is enabled.",
        "",
        "## Reproduction",
        "",
        "See `reproducible_command.txt` for the exact conversion, 24-hour graph replay, and confirmation command.",
        "",
        "## Evidence",
        "",
        f"- Rows: {input_info['raw_rows']:,}; unique mapped accounts: {input_info['unique_account_ids']:,}.",
        f"- Chronological split: train {train_end:,}, validation {validation_end - train_end:,}, confirmation {n - validation_end:,}; timestamp groups were kept intact.",
        "- Category vocabularies and currency medians were fitted on train rows only; unknown later categories map to -1.",
        "- AUPRC is reported for probabilistic LightGBM candidates. It would be inapplicable to deterministic binary rules.",
        "- Existing HI-Small development results are used only for post hoc drift comparison, not candidate selection.",
    ])
    (out / "confirmation_report.md").write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    command = f"""# Run from the repository root; output is isolated and must be new.
venv/bin/python {Path(__file__).relative_to(ROOT)} --prepare-only --raw /Users/prasadhemadri99/Downloads/LI-Small_Trans.csv --graph-dir event_time_v3/causal_transaction_attribute_ablation/confirmation_20261105/graph --out-dir event_time_v3/causal_transaction_attribute_ablation/confirmation_20261105
go run ./cmd/eventtime -mode batch -input event_time_v3/causal_transaction_attribute_ablation/confirmation_20261105/graph/LI-Small_Clean.csv -out-dir event_time_v3/causal_transaction_attribute_ablation/confirmation_20261105/graph -graph-window-seconds 86400 -feature-schema event-time-v3
venv/bin/python {Path(__file__).relative_to(ROOT)} --raw /Users/prasadhemadri99/Downloads/LI-Small_Trans.csv --graph-dir event_time_v3/causal_transaction_attribute_ablation/confirmation_20261105/graph --out-dir event_time_v3/causal_transaction_attribute_ablation/confirmation_20261105
"""
    (out / "reproducible_command.txt").write_text(command, encoding="utf-8")

    protected = [
        "event_time/lgbm_model.txt", "event_time/lgbm_threshold.txt", "event_time/ml_features.csv", "event_time/ml_alerts.csv", "event_time/ordered_transactions.csv", "event_time/release_status.json",
        "event_time_v2/release_status.json", "event_time_v3/lgbm_model.txt", "event_time_v3/lgbm_threshold.txt", "event_time_v3/ml_features.csv", "event_time_v3/ordered_transactions.csv", "event_time_v3/ml_alerts.csv", "event_time_v3/release_status.json", "ml/release_status.json",
        "outputs/manual_review_queue_annotated_20261102/ml_manual_review_queue_annotated.xlsx", "outputs/manual_review_queue_20261102/ml_manual_review_queue.xlsx", "outputs/high_priority_review_pack_20261102/ml_high_priority_review_pack.xlsx",
    ]
    ledger = {
        "status": "complete",
        "input_sha256": input_info["raw_sha256"],
        "frozen_spec_sha256": report["frozen_spec_sha256"],
        "protected_artifact_sha256": {path: sha256(ROOT / path) for path in protected if (ROOT / path).is_file()},
        "protected_artifacts_modified": False,
        "note": "Only files under this isolated confirmation directory were written by the experiment; existing model, threshold, feature, alert, release, transaction, and review artifacts were not modified.",
    }
    json_dump(out / "hash_ledger.json", ledger)
    print(json.dumps({"report": str(out / "confirmation_report.json"), "candidates": results, "rows": n}, indent=2, default=str))


def read_raw_categories_only(raw_path: Path, source_positions: np.ndarray) -> tuple[None, None, np.ndarray, list[dict[str, int]]]:
    n = len(source_positions)
    event_for_source = np.empty(n, dtype=np.int64)
    event_for_source[source_positions] = np.arange(n, dtype=np.int64)
    categories = np.empty((n, 3), dtype=np.int32)
    maps = [dict() for _ in range(3)]
    with raw_path.open("r", newline="", encoding="utf-8-sig") as source:
        reader = csv.reader(source); header = next(reader)
        if header != RAW_REQUIRED: raise ValueError("raw header changed")
        for source_position, row in enumerate(reader):
            event_position = int(event_for_source[source_position])
            for column, index in enumerate((6, 8, 9)):
                mapping = maps[column]
                categories[event_position, column] = mapping.setdefault(row[index], len(mapping))
    return None, None, categories, maps


def remap_categories_for_train(categories: np.ndarray, train_end: int) -> np.ndarray:
    out = np.full(categories.shape, -1, dtype=np.int32)
    for column in range(categories.shape[1]):
        fit_codes = np.unique(categories[:train_end, column])
        lookup = np.full(int(categories[:, column].max()) + 1, -1, dtype=np.int32)
        lookup[fit_codes] = np.arange(len(fit_codes), dtype=np.int32)
        out[:, column] = lookup[categories[:, column]]
    return out


if __name__ == "__main__":
    main()
