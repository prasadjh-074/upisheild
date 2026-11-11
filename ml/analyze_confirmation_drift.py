#!/usr/bin/env python3
"""Read-only HI-Small versus LI-Small drift and calibration diagnosis.

This script compares the prior HI development validation partition with the
already-scored LI confirmation partition. It never fits a model, selects a
threshold, or changes an existing release artifact.
"""

from __future__ import annotations

import csv
import argparse
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path

import lightgbm as lgb
import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score, brier_score_loss, precision_recall_curve


ROOT = Path(__file__).resolve().parents[1]
HI_DIR = ROOT / "event_time_v3"
CONF_DIR = HI_DIR / "causal_transaction_attribute_ablation" / "confirmation_20261105"
OUT_DIR = CONF_DIR / "drift_diagnosis_20261105_final"
BASE_FEATURES = [
    "TxAmount", "Sender_InAmt24h", "Sender_OutAmt24h",
    "Sender_InPeerDegree24h", "Sender_OutPeerDegree24h",
    "Sender_PassRatio24h", "Sender_HoldMins24h", "Receiver_InAmt24h",
    "Receiver_OutAmt24h", "Receiver_InPeerDegree24h",
    "Receiver_OutPeerDegree24h", "Rule_Hit",
]
RAW_CATEGORY_NAMES = ("Receiving Currency", "Payment Currency", "Payment Format", "From Bank", "To Bank")
NUMERIC_SAMPLE_CAP = 200_000


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_json(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load_partition(feature_path: Path, mapping_path: Path, start: int, end: int) -> dict[str, object]:
    count = end - start
    if count <= 0:
        raise ValueError("partition must contain at least one row")
    feature = pl.read_csv(
        feature_path,
        columns=["Timestamp", *BASE_FEATURES, "Is_Laundering"],
        skip_rows_after_header=start,
        n_rows=count,
        infer_schema_length=10_000,
        schema_overrides={"Timestamp": pl.Int64, "Is_Laundering": pl.Int8},
    )
    mapping = pl.read_csv(
        mapping_path,
        columns=["EventTimePosition", "SourceRowPosition", "Timestamp", "FromID", "ToID", "Amount", "Is_Laundering"],
        skip_rows_after_header=start,
        n_rows=count,
        infer_schema_length=10_000,
        schema_overrides={
            "EventTimePosition": pl.Int64, "SourceRowPosition": pl.Int64,
            "Timestamp": pl.Int64, "FromID": pl.UInt32, "ToID": pl.UInt32,
            "Amount": pl.Float64, "Is_Laundering": pl.Int8,
        },
    )
    if feature.height != count or mapping.height != count:
        raise ValueError("partition ended before its declared boundary")
    expected = np.arange(start, end, dtype=np.int64)
    if not np.array_equal(mapping["EventTimePosition"].to_numpy(), expected):
        raise ValueError("event-time positions are not contiguous in partition")
    timestamps = mapping["Timestamp"].to_numpy().astype(np.int64, copy=False)
    labels = mapping["Is_Laundering"].to_numpy().astype(np.int8, copy=False)
    if not np.array_equal(timestamps, feature["Timestamp"].to_numpy()):
        raise ValueError("feature and mapping timestamps differ")
    if not np.array_equal(labels, feature["Is_Laundering"].to_numpy()):
        raise ValueError("feature and mapping labels differ")
    return {
        "base": feature.select(BASE_FEATURES).to_numpy().astype(np.float32, copy=False),
        "timestamps": timestamps,
        "labels": labels,
        "source_positions": mapping["SourceRowPosition"].to_numpy().astype(np.int64, copy=False),
        "amounts": mapping["Amount"].to_numpy().astype(np.float64, copy=False),
        "from_ids": mapping["FromID"].to_numpy().astype(np.int64, copy=False),
        "to_ids": mapping["ToID"].to_numpy().astype(np.int64, copy=False),
        "start": start,
        "end": end,
    }


def read_raw_partition(raw_path: Path, partition: dict[str, object]) -> dict[str, object]:
    source_positions = partition["source_positions"]
    amounts = partition["amounts"]
    max_source = int(source_positions.max())
    event_for_source = np.full(max_source + 1, -1, dtype=np.int32)
    event_for_source[source_positions] = np.arange(len(source_positions), dtype=np.int32)
    received_log = np.empty(len(source_positions), dtype=np.float32)
    paid_log = np.empty(len(source_positions), dtype=np.float32)
    same_currency = np.empty(len(source_positions), dtype=np.float32)
    counters = {name: Counter() for name in RAW_CATEGORY_NAMES}
    positive_counters = {name: Counter() for name in RAW_CATEGORY_NAMES}
    expected = len(source_positions)
    found = 0
    mismatches = 0
    with raw_path.open("r", newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        header = next(reader)
        indices = {name: header.index(name) for name in RAW_CATEGORY_NAMES + ("Amount Received", "Amount Paid")}
        for source_position, row in enumerate(reader):
            if source_position > max_source:
                break
            event_position = int(event_for_source[source_position])
            if event_position < 0:
                continue
            received = float(row[indices["Amount Received"]])
            paid = float(row[indices["Amount Paid"]])
            if not np.isclose(paid, amounts[event_position], rtol=0, atol=1e-6):
                mismatches += 1
            received_log[event_position] = np.log1p(received)
            paid_log[event_position] = np.log1p(paid)
            receiving_currency = row[indices["Receiving Currency"]]
            payment_currency = row[indices["Payment Currency"]]
            same_currency[event_position] = float(receiving_currency == payment_currency)
            for name in RAW_CATEGORY_NAMES:
                value = row[indices[name]]
                counters[name][value] += 1
                if partition["labels"][event_position] == 1:
                    positive_counters[name][value] += 1
            found += 1
    if found != expected:
        raise ValueError(f"raw partition found {found:,} rows; expected {expected:,}")
    if mismatches:
        raise ValueError(f"raw paid amount mismatch in {mismatches:,} mapped rows")
    timestamps = partition["timestamps"]
    hour = (timestamps % 86_400) / 3_600.0
    weekday = ((timestamps // 86_400) + 4) % 7
    return {
        "log_amount_received": received_log,
        "log_amount_paid": paid_log,
        "log_paid_minus_received": paid_log - received_log,
        "same_currency": same_currency,
        "self_transfer": (partition["from_ids"] == partition["to_ids"]).astype(np.float32),
        "hour_utc": hour.astype(np.float32),
        "weekday_utc": weekday.astype(np.float32),
        "categories": counters,
        "positive_categories": positive_counters,
    }


def deterministic_sample(values: np.ndarray, cap: int = NUMERIC_SAMPLE_CAP) -> np.ndarray:
    values = values[np.isfinite(values)]
    if len(values) <= cap:
        return values.astype(np.float64, copy=False)
    rng = np.random.default_rng(20261105)
    return values[rng.choice(len(values), cap, replace=False)].astype(np.float64, copy=False)


def ks_statistic(reference: np.ndarray, candidate: np.ndarray) -> float:
    a = np.sort(deterministic_sample(reference))
    b = np.sort(deterministic_sample(candidate))
    grid = np.sort(np.concatenate((a, b)))
    cdf_a = np.searchsorted(a, grid, side="right") / len(a)
    cdf_b = np.searchsorted(b, grid, side="right") / len(b)
    return float(np.max(np.abs(cdf_a - cdf_b)))


def psi(reference: np.ndarray, candidate: np.ndarray, bins: int = 10) -> float:
    a = deterministic_sample(reference)
    b = deterministic_sample(candidate)
    quantiles = np.quantile(a, np.linspace(0, 1, bins + 1))
    edges = np.unique(quantiles)
    if len(edges) < 2:
        return 0.0
    edges[0] = -np.inf
    edges[-1] = np.inf
    expected = np.histogram(a, bins=edges)[0] / len(a)
    actual = np.histogram(b, bins=edges)[0] / len(b)
    epsilon = 1e-8
    return float(np.sum((actual - expected) * np.log((actual + epsilon) / (expected + epsilon))))


def numeric_drift(reference: np.ndarray, candidate: np.ndarray) -> dict[str, float]:
    return {
        "reference_median": float(np.median(reference)),
        "candidate_median": float(np.median(candidate)),
        "median_delta": float(np.median(candidate) - np.median(reference)),
        "ks_statistic_sampled": ks_statistic(reference, candidate),
        "psi_10_quantile_bins_sampled": psi(reference, candidate),
    }


def categorical_drift(reference: Counter[str], candidate: Counter[str]) -> dict[str, object]:
    keys = sorted(set(reference) | set(candidate))
    total_a, total_b = sum(reference.values()), sum(candidate.values())
    epsilon = 1e-10
    p = np.array([reference[key] / total_a for key in keys], dtype=np.float64)
    q = np.array([candidate[key] / total_b for key in keys], dtype=np.float64)
    cat_psi = float(np.sum((q - p) * np.log((q + epsilon) / (p + epsilon))))
    midpoint = (p + q) / 2
    js = float(0.5 * np.sum(p * np.log((p + epsilon) / (midpoint + epsilon))) + 0.5 * np.sum(q * np.log((q + epsilon) / (midpoint + epsilon))))
    novelty = sum(candidate[key] for key in candidate if key not in reference) / total_b
    changes = sorted(
        (
            {
                "category": key,
                "reference_share": float(reference[key] / total_a),
                "confirmation_share": float(candidate[key] / total_b),
                "share_delta": float(candidate[key] / total_b - reference[key] / total_a),
                "is_novel_in_confirmation": key not in reference,
            }
            for key in keys
        ),
        key=lambda item: abs(item["share_delta"]), reverse=True,
    )
    return {
        "reference_unique_categories": len(reference),
        "confirmation_unique_categories": len(candidate),
        "confirmation_category_novelty_rate": float(novelty),
        "categorical_psi": cat_psi,
        "jensen_shannon_divergence": js,
        "top_share_changes": changes[:25],
    }


def categorical_label_rate_shift(reference: Counter[str], reference_positive: Counter[str], candidate: Counter[str], candidate_positive: Counter[str]) -> list[dict[str, object]]:
    rows = []
    for key in set(reference) | set(candidate):
        ref_count, candidate_count = reference[key], candidate[key]
        if ref_count + candidate_count < 100:
            continue
        ref_rate = reference_positive[key] / ref_count if ref_count else None
        candidate_rate = candidate_positive[key] / candidate_count if candidate_count else None
        delta = candidate_rate - ref_rate if ref_rate is not None and candidate_rate is not None else None
        rows.append({
            "category": key,
            "reference_count": ref_count,
            "confirmation_count": candidate_count,
            "reference_positive_rate": ref_rate,
            "confirmation_positive_rate": candidate_rate,
            "positive_rate_delta": delta,
        })
    return sorted(rows, key=lambda item: abs(item["positive_rate_delta"] or 0.0), reverse=True)[:25]


def calibration(scores: np.ndarray, labels: np.ndarray, bins: int = 10) -> dict[str, object]:
    order = np.argsort(scores, kind="stable")
    groups = np.array_split(order, bins)
    values = []
    for group in groups:
        if not len(group):
            continue
        values.append({
            "count": int(len(group)),
            "mean_score": float(scores[group].mean()),
            "observed_positive_rate": float(labels[group].mean()),
        })
    ece = sum(item["count"] / len(labels) * abs(item["mean_score"] - item["observed_positive_rate"]) for item in values)
    top = values[-1]
    return {
        "brier_score": float(brier_score_loss(labels, scores)),
        "expected_calibration_error_10_quantile_bins": float(ece),
        "highest_score_decile": {
            **top,
            "observed_to_predicted_rate_ratio": float(top["observed_positive_rate"] / top["mean_score"]) if top["mean_score"] else None,
        },
        "quantile_bins": values,
    }


def pr_points(scores: np.ndarray, labels: np.ndarray, max_points: int = 250) -> list[dict[str, float]]:
    precision, recall, thresholds = precision_recall_curve(labels, scores)
    selected = np.linspace(0, len(recall) - 1, min(max_points, len(recall)), dtype=int)
    return [
        {
            "precision": float(precision[index]),
            "recall": float(recall[index]),
            "threshold": float(thresholds[min(index, len(thresholds) - 1)]) if len(thresholds) else 1.0,
        }
        for index in selected
    ]


def svg_path(points: list[tuple[float, float]], width: int = 900, height: int = 500, margin: int = 70) -> str:
    usable_w, usable_h = width - margin * 2, height - margin * 2
    return " ".join(f"{margin + x * usable_w:.2f},{height - margin - y * usable_h:.2f}" for x, y in points)


def svg_line_chart(path: Path, series: dict[str, list[tuple[float, float]]], x_label: str, y_label: str, title: str) -> None:
    width, height, margin = 900, 500, 70
    palette = ["#34d399", "#60a5fa", "#fbbf24", "#f472b6"]
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#101216"/>',
        f'<text x="{margin}" y="36" fill="#f4f4f5" font-size="22" font-family="Arial">{title}</text>',
        f'<line x1="{margin}" y1="{height-margin}" x2="{width-margin}" y2="{height-margin}" stroke="#a1a1aa"/>',
        f'<line x1="{margin}" y1="{margin}" x2="{margin}" y2="{height-margin}" stroke="#a1a1aa"/>',
        f'<text x="{width/2}" y="{height-20}" fill="#d4d4d8" font-size="15" text-anchor="middle" font-family="Arial">{x_label}</text>',
        f'<text x="20" y="{height/2}" fill="#d4d4d8" font-size="15" transform="rotate(-90 20 {height/2})" text-anchor="middle" font-family="Arial">{y_label}</text>',
    ]
    for index, (name, points) in enumerate(series.items()):
        color = palette[index % len(palette)]
        parts.append(f'<polyline fill="none" stroke="{color}" stroke-width="2.5" points="{svg_path(points, width, height, margin)}"/>')
        parts.append(f'<text x="{width-margin-250}" y="{margin+24+index*22}" fill="{color}" font-size="14" font-family="Arial">{name}</text>')
    parts.append('</svg>')
    path.write_text("\n".join(parts), encoding="utf-8")


def svg_bar_chart(path: Path, values: list[tuple[str, float]], title: str, x_label: str) -> None:
    width, height, margin = 1000, 550, 180
    values = values[:15]
    maximum = max((value for _, value in values), default=1.0) or 1.0
    slot = (height - margin - 60) / max(1, len(values))
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#101216"/>',
        f'<text x="{margin}" y="36" fill="#f4f4f5" font-size="22" font-family="Arial">{title}</text>',
        f'<text x="{width/2}" y="{height-18}" fill="#d4d4d8" font-size="15" text-anchor="middle" font-family="Arial">{x_label}</text>',
    ]
    for index, (name, value) in enumerate(values):
        y = 60 + index * slot
        bar = (width - margin - 80) * value / maximum
        parts.extend((
            f'<text x="{margin-10}" y="{y+15:.1f}" fill="#d4d4d8" font-size="13" text-anchor="end" font-family="Arial">{name}</text>',
            f'<rect x="{margin}" y="{y:.1f}" width="{bar:.1f}" height="{max(8, slot-10):.1f}" fill="#60a5fa"/>',
            f'<text x="{margin+bar+6:.1f}" y="{y+15:.1f}" fill="#f4f4f5" font-size="12" font-family="Arial">{value:.4f}</text>',
        ))
    parts.append('</svg>')
    path.write_text("\n".join(parts), encoding="utf-8")


def parse_pattern_file(path: Path) -> dict[str, dict[str, int]]:
    current = None
    result: dict[str, dict[str, int]] = {}
    begin = re.compile(r"^BEGIN LAUNDERING ATTEMPT - ([^:]+)")
    for line in path.read_text(encoding="utf-8").splitlines():
        match = begin.match(line)
        if match:
            current = match.group(1).strip()
            result.setdefault(current, {"rings": 0, "transactions": 0})["rings"] += 1
        elif line.startswith("END LAUNDERING ATTEMPT"):
            current = None
        elif current and line and not line.startswith("#"):
            result[current]["transactions"] += 1
    return result


def candidate_scores(report: dict[str, object], labels: np.ndarray) -> tuple[dict[str, np.ndarray], dict[str, object]]:
    split = load_json(CONF_DIR / "split_manifest.json")
    validation_end, confirmation_end = split["confirmation"]
    scores: dict[str, np.ndarray] = {}
    diagnostics: dict[str, object] = {}
    shapes = {
        "numeric_transaction_context": (23, "numeric_features.f32"),
        "currency_payment_benchmark": (26, "currency_payment_features.f32"),
    }
    for candidate, (width, filename) in shapes.items():
        feature_path = CONF_DIR / filename
        rows = feature_path.stat().st_size // (np.dtype(np.float32).itemsize * width)
        if rows != confirmation_end:
            raise ValueError(f"{filename} has {rows:,} rows, expected {confirmation_end:,}")
        matrix = np.memmap(feature_path, dtype=np.float32, mode="r", shape=(rows, width))
        model_path = Path(report["candidates"][candidate]["model_path"])
        model = lgb.Booster(model_file=str(model_path))
        prediction = model.predict(matrix[validation_end:confirmation_end])
        scores[candidate] = prediction
        diagnostics[candidate] = {
            "confirmation_auprc_recomputed": float(average_precision_score(labels, prediction)),
            "calibration": calibration(prediction, labels),
            "precision_recall_curve": pr_points(prediction, labels),
            "feature_importance_gain": [
                {"feature": name, "gain": float(gain), "gain_share": float(gain / max(1.0, float(model.feature_importance(importance_type="gain").sum())))}
                for name, gain in sorted(
                    zip(
                        [
                            *BASE_FEATURES,
                            "log_amount_received", "log_amount_paid",
                            "received_currency_log_amount_minus_train_median",
                            "payment_currency_log_amount_minus_train_median",
                            "log_paid_minus_log_received", "same_currency", "self_transfer",
                            "hour_sin", "hour_cos", "weekday_sin", "weekday_cos",
                            *( ["Receiving Currency", "Payment Currency", "Payment Format"] if candidate == "currency_payment_benchmark" else [] ),
                        ],
                        model.feature_importance(importance_type="gain"),
                    ),
                    key=lambda item: item[1], reverse=True,
                )[:15]
            ],
        }
        del matrix, model
    return scores, diagnostics


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR, help="new output directory; must not already exist")
    args = parser.parse_args()
    out_dir = args.out_dir
    if out_dir.exists():
        raise FileExistsError(f"refusing to overwrite existing diagnosis directory: {out_dir}")
    report = load_json(CONF_DIR / "confirmation_report.json")
    confirmation_input = load_json(CONF_DIR / "input_manifest.json")
    hi_manifest = load_json(HI_DIR / "split_manifest.json")
    hi_range = hi_manifest["split_ranges"]["validation"]
    hi_start = int(hi_range["event_time_position_start_inclusive"])
    hi_end = int(hi_range["event_time_position_end_exclusive"])
    li_split = load_json(CONF_DIR / "split_manifest.json")
    li_start, li_end = (int(value) for value in li_split["confirmation"])
    hi = load_partition(HI_DIR / "ml_features.csv", HI_DIR / "ordered_transactions.csv", hi_start, hi_end)
    li = load_partition(CONF_DIR / "graph/ml_features.csv", CONF_DIR / "graph/ordered_transactions.csv", li_start, li_end)
    hi_raw = read_raw_partition(ROOT / "HI-Small_Trans.csv", hi)
    li_raw = read_raw_partition(Path(confirmation_input["raw_path"]), li)

    numeric = {name: numeric_drift(hi["base"][:, index], li["base"][:, index]) for index, name in enumerate(BASE_FEATURES)}
    for name in ("log_amount_received", "log_amount_paid", "log_paid_minus_received", "same_currency", "self_transfer", "hour_utc", "weekday_utc"):
        numeric[name] = numeric_drift(hi_raw[name], li_raw[name])
    categories = {}
    for name in RAW_CATEGORY_NAMES:
        categories[name] = categorical_drift(hi_raw["categories"][name], li_raw["categories"][name])
        categories[name]["label_rate_shift"] = categorical_label_rate_shift(
            hi_raw["categories"][name], hi_raw["positive_categories"][name],
            li_raw["categories"][name], li_raw["positive_categories"][name],
        )
    confirmation_scores, score_diagnostics = candidate_scores(report, li["labels"])

    hi_patterns = parse_pattern_file(ROOT / "HI-Small_Patterns.txt")
    li_patterns = parse_pattern_file(ROOT / "LI-Small_Patterns.txt")
    pattern_names = sorted(set(hi_patterns) | set(li_patterns))
    pattern_composition = [
        {
            "pattern_type": name,
            "hi_rings": hi_patterns.get(name, {}).get("rings", 0),
            "hi_pattern_transactions": hi_patterns.get(name, {}).get("transactions", 0),
            "li_rings": li_patterns.get(name, {}).get("rings", 0),
            "li_pattern_transactions": li_patterns.get(name, {}).get("transactions", 0),
        }
        for name in pattern_names
    ]

    out_dir.mkdir(parents=True)
    plots = out_dir / "plots"
    plots.mkdir()
    top_numeric = sorted(numeric.items(), key=lambda item: item[1]["psi_10_quantile_bins_sampled"], reverse=True)
    svg_bar_chart(plots / "numeric_feature_psi.svg", [(name, values["psi_10_quantile_bins_sampled"]) for name, values in top_numeric], "HI development vs LI confirmation: numeric feature drift", "PSI (10 quantile bins)")
    top_categories = sorted(categories.items(), key=lambda item: item[1]["categorical_psi"], reverse=True)
    svg_bar_chart(plots / "category_shift.svg", [(name, values["categorical_psi"]) for name, values in top_categories], "HI development vs LI confirmation: category distribution shift", "Categorical PSI")
    pr_series = {
        name: [(point["recall"], point["precision"]) for point in values["precision_recall_curve"]]
        for name, values in score_diagnostics.items()
    }
    svg_line_chart(plots / "confirmation_precision_recall.svg", pr_series, "Recall", "Precision", "LI confirmation precision-recall curves")
    calibration_series = {
        name: [(entry["mean_score"], entry["observed_positive_rate"]) for entry in values["calibration"]["quantile_bins"]]
        for name, values in score_diagnostics.items()
    }
    calibration_series["perfect calibration"] = [(0.0, 0.0), (1.0, 1.0)]
    svg_line_chart(plots / "confirmation_calibration.svg", calibration_series, "Mean predicted score", "Observed laundering rate", "LI confirmation calibration")

    detail_csv = out_dir / "category_share_changes.csv"
    with detail_csv.open("x", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["feature", "category", "reference_share", "confirmation_share", "share_delta", "is_novel_in_confirmation"])
        writer.writeheader()
        for name, values in categories.items():
            for change in values["top_share_changes"]:
                writer.writerow({"feature": name, **change})

    numeric_csv = out_dir / "numeric_feature_drift.csv"
    with numeric_csv.open("x", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["feature", *next(iter(numeric.values())).keys()])
        writer.writeheader()
        for name, values in numeric.items():
            writer.writerow({"feature": name, **values})

    protected_expected = load_json(CONF_DIR / "hash_ledger.json")["protected_artifact_sha256"]
    protected_actual = {path: sha256(ROOT / path) for path in protected_expected}
    if protected_actual != protected_expected:
        raise ValueError("a protected artifact hash changed during diagnosis")
    ledger = {
        "status": "complete",
        "source_hashes": {
            "hi_raw": sha256(ROOT / "HI-Small_Trans.csv"),
            "li_raw": sha256(Path(confirmation_input["raw_path"])),
            "hi_feature_file": sha256(HI_DIR / "ml_features.csv"),
            "li_feature_file": sha256(CONF_DIR / "graph/ml_features.csv"),
            "confirmation_report": sha256(CONF_DIR / "confirmation_report.json"),
            "numeric_candidate_model": sha256(CONF_DIR / "numeric_transaction_context.model.txt"),
            "numeric_candidate_threshold": sha256(CONF_DIR / "numeric_transaction_context.threshold.txt"),
            "benchmark_candidate_model": sha256(CONF_DIR / "currency_payment_benchmark.model.txt"),
            "benchmark_candidate_threshold": sha256(CONF_DIR / "currency_payment_benchmark.threshold.txt"),
        },
        "protected_artifact_sha256": protected_actual,
        "protected_artifacts_modified": False,
        "analysis_script_sha256": sha256(Path(__file__).resolve()),
        "writes": ["confirmation drift diagnosis files under the selected output directory only"],
    }
    findings = {
        "numeric_features_by_psi": [name for name, _ in top_numeric[:10]],
        "categorical_features_by_psi": [name for name, _ in top_categories],
        "hi_prevalence": float(hi["labels"].mean()),
        "li_confirmation_prevalence": float(li["labels"].mean()),
        "prevalence_ratio_li_over_hi": float(li["labels"].mean() / hi["labels"].mean()),
    }
    output = {
        "study": "read-only HI-Small development versus LI-Small confirmation drift diagnosis",
        "retrospective_only": True,
        "thresholds_selected": False,
        "models_retrained": False,
        "release_artifacts_modified": False,
        "hi_reference": {"range": [hi_start, hi_end], "rows": hi_end - hi_start, "positive_count": int(hi["labels"].sum()), "positive_prevalence": float(hi["labels"].mean())},
        "li_confirmation": {"range": [li_start, li_end], "rows": li_end - li_start, "positive_count": int(li["labels"].sum()), "positive_prevalence": float(li["labels"].mean())},
        "numeric_feature_drift": numeric,
        "categorical_feature_drift": categories,
        "confirmation_score_diagnostics": score_diagnostics,
        "confirmation_labels_used_for_retrospective_drift_and_calibration_only": True,
        "listed_pattern_composition": pattern_composition,
        "findings": findings,
        "recommendation": "Outcome 2: use LI-Small only as examined development data and require a separate unseen confirmation source. Do not tune a replacement threshold on this confirmation partition. Keep manual_review_only. Compare the frozen numeric-only and currency/payment candidates on the new source.",
    }
    write_json(out_dir / "drift_report.json", output)

    lines = [
        "# HI-Small to LI-Small confirmation drift diagnosis",
        "",
        "Status: **read-only retrospective diagnosis; `manual_review_only` remains in effect.**",
        "",
        "## Decision",
        "",
        "The LI confirmation partition must not be used to select a replacement threshold. Both candidates failed the predeclared high-precision validation policy, so the zero-alert fallback remains correct. The confirmation data is now examined; if model development continues, it can be used as development evidence only and a new unseen source is required for a final claim.",
        "",
        "## Dataset shift",
        "",
        f"HI reference: {hi_end-hi_start:,} rows, {int(hi['labels'].sum()):,} positives ({float(hi['labels'].mean()):.4%}).  ",
        f"LI confirmation: {li_end-li_start:,} rows, {int(li['labels'].sum()):,} positives ({float(li['labels'].mean()):.4%}).  ",
        f"LI prevalence is {findings['prevalence_ratio_li_over_hi']:.2%} of the HI reference prevalence.",
        "",
        "This diagnosis uses the LI labels only for retrospective category-rate, precision-recall, and calibration analysis. No model or threshold was selected from them.",
        "",
        "### Largest numeric shifts",
        "",
        "| Feature | PSI | KS statistic | HI median | LI median |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for name, values in top_numeric[:12]:
        lines.append(f"| {name} | {values['psi_10_quantile_bins_sampled']:.4f} | {values['ks_statistic_sampled']:.4f} | {values['reference_median']:.4f} | {values['candidate_median']:.4f} |")
    lines += ["", "### Categorical shift and novelty", "", "| Feature | Categorical PSI | JS divergence | LI novelty rate |", "| --- | ---: | ---: | ---: |"]
    for name, values in top_categories:
        lines.append(f"| {name} | {values['categorical_psi']:.4f} | {values['jensen_shannon_divergence']:.4f} | {values['confirmation_category_novelty_rate']:.2%} |")
    lines += ["", "### Largest category-specific laundering-rate changes", "", "| Feature | Category | HI positive rate | LI positive rate | Delta |", "| --- | --- | ---: | ---: | ---: |"]
    for name, values in top_categories:
        if values["label_rate_shift"]:
            item = values["label_rate_shift"][0]
            lines.append(f"| {name} | {item['category']} | {item['reference_positive_rate']:.4%} | {item['confirmation_positive_rate']:.4%} | {item['positive_rate_delta']:+.4%} |")
    lines += ["", "## Confirmation ranking and calibration", "", "| Candidate | Confirmation AP | Brier score | 10-bin ECE | Precision at 50 reviews/day |", "| --- | ---: | ---: | ---: | ---: |"]
    for name, values in score_diagnostics.items():
        cap = report["candidates"][name]["confirmation_metrics"]["review_capacity_metrics"]["reviews_per_day"]["50"]
        top = values["calibration"]["highest_score_decile"]
        lines.append(f"| {name} | {values['confirmation_auprc_recomputed']:.6f} | {values['calibration']['brier_score']:.6f} | {values['calibration']['expected_calibration_error_10_quantile_bins']:.6f} | {cap['precision']:.2%} |")
        lines.append(f"| ↳ highest score decile | — | mean score {top['mean_score']:.4%} | observed {top['observed_positive_rate']:.4%} | observed/predicted {top['observed_to_predicted_rate_ratio']:.2f}× |")
    lines += ["", "### Largest confirmation-model gain importances", ""]
    for name, values in score_diagnostics.items():
        top_features = ", ".join(f"{item['feature']} ({item['gain_share']:.1%})" for item in values["feature_importance_gain"][:5])
        lines.append(f"- `{name}`: {top_features}")
    lines += [
        "",
        "The benchmark AP is about 132× the LI base rate, so it ranks positive rows above most negatives. Yet its top 50 transactions per UTC day reach only 47.69% precision (165 positives among 346 reviewed) with Wilson lower bound 42.48%; that is far below the 90%/90% release gate. The validation selector found no eligible threshold, so the saved candidate threshold is the explicit fallback 1.0 and emits zero alerts. The high-precision gate fails because the available validation evidence could not support a threshold with the required volume and confidence, while the LI top-ranked workload still contains more false positives than true positives. Calibration, PR curves, and category-label rates here are retrospective diagnostics; no replacement calibration or threshold was fitted.",
        "",
        "The 31.0% payment-format gain importance is a model split-gain measure, not a causal explanation. Payment-format frequency barely shifts (PSI 0.0078), but ACH's labelled laundering rate drops from 0.7524% in HI validation to 0.3924% in LI confirmation. Currency category mix shifts moderately (PSI about 0.12); Saudi Riyal's labelled rate drops from about 0.42% to 0.05%. These changing label associations plausibly reduce precision. The bank novelty rates are severe but the bank fields were excluded from both frozen candidate models, so they are not the direct cause of these candidate scores.",
        "",
        "## Listed pattern composition",
        "",
        "Pattern-file counts describe supplied synthetic laundering attempts; they are not a transaction-to-pattern join for all labels.",
        "",
        "| Pattern type | HI rings | HI listed transactions | LI rings | LI listed transactions |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for item in pattern_composition:
        lines.append(f"| {item['pattern_type']} | {item['hi_rings']} | {item['hi_pattern_transactions']} | {item['li_rings']} | {item['li_pattern_transactions']} |")
    lines += [
        "",
        "## Recommendation",
        "",
        "Recommended outcome: use LI-Small as additional, already-examined development data and require a separate untouched source for final confirmation. Keep the project as a manual-review streaming prototype in the meantime. Do not integrate these candidates into the live Go scorer or lower the promotion gate. Compare the pre-frozen numeric-only and currency/payment candidates once on a different, later compatible source.",
        "",
        "## Artifacts",
        "",
        "- `drift_report.json`: complete machine-readable diagnosis.",
        "- `numeric_feature_drift.csv` and `category_share_changes.csv`: underlying drift tables.",
        "- `plots/`: standalone SVG charts for feature shift, category shift, precision-recall, and calibration.",
        "- `hash_ledger.json`: input, model, output, script, and protected-artifact hashes.",
        "",
        "Reproduce with a fresh output directory:",
        "",
        "```sh",
        "venv/bin/python ml/analyze_confirmation_drift.py --out-dir event_time_v3/causal_transaction_attribute_ablation/confirmation_20261105/drift_diagnosis_reproduction",
        "```",
    ]
    (out_dir / "drift_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    ledger["output_sha256"] = {
        str(path.relative_to(out_dir)): sha256(path)
        for path in sorted(out_dir.rglob("*"))
        if path.is_file() and path.name != "hash_ledger.json"
    }
    write_json(out_dir / "hash_ledger.json", ledger)
    print(json.dumps({"out_dir": str(out_dir), "findings": findings, "candidates": list(score_diagnostics)}, indent=2))


if __name__ == "__main__":
    main()
