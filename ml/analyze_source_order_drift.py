#!/usr/bin/env python3
"""Analyze fixed-model score drift without changing model or input artifacts."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import lightgbm as lgb
import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score, precision_recall_curve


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
LABEL_COLUMN = "Is_Laundering"
Z_95 = 1.959963984540054
MIN_ALERTS_FOR_MEANINGFUL_VOLUME = 25


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features", type=Path, default=Path("ml_features.csv"))
    parser.add_argument("--model", type=Path, default=Path("lgbm_model.txt"))
    parser.add_argument("--threshold-file", type=Path, default=Path("lgbm_threshold.txt"))
    parser.add_argument("--split-manifest", type=Path, default=Path("ml_split_manifest.json"))
    parser.add_argument("--blocks", type=int, default=10)
    parser.add_argument("--report", type=Path, default=Path("ml/source_order_drift_report.md"))
    parser.add_argument("--json-out", type=Path, default=Path("ml/source_order_drift_report.json"))
    return parser.parse_args()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def row_range(start: int, stop: int) -> dict[str, int]:
    return {
        "row_position_start_inclusive": start,
        "row_position_end_exclusive": stop,
        "csv_line_start_inclusive": start + 2,
        "csv_line_end_inclusive": stop + 1,
        "rows": stop - start,
    }


def wilson_interval(successes: int, trials: int) -> dict[str, float] | None:
    if trials == 0:
        return None
    rate = successes / trials
    z2 = Z_95 * Z_95
    denominator = 1.0 + z2 / trials
    center = (rate + z2 / (2.0 * trials)) / denominator
    margin = Z_95 * np.sqrt(rate * (1.0 - rate) / trials + z2 / (4.0 * trials * trials)) / denominator
    return {"lower": float(max(0.0, center - margin)), "upper": float(min(1.0, center + margin))}


def metrics_for_window(labels: np.ndarray, scores: np.ndarray, threshold: float) -> dict[str, object]:
    positive = labels == 1
    predicted = scores >= threshold
    positives = int(positive.sum())
    alerts = int(predicted.sum())
    true_positives = int(np.logical_and(positive, predicted).sum())
    false_positives = alerts - true_positives
    false_negatives = positives - true_positives
    precision = true_positives / alerts if alerts else None
    recall = true_positives / positives if positives else None
    ap = float(average_precision_score(labels, scores)) if positives else None
    return {
        "rows": int(labels.size),
        "positive_count": positives,
        "positive_prevalence": positives / labels.size if labels.size else None,
        "average_predicted_score": float(scores.mean()) if scores.size else None,
        "average_precision": ap,
        "precision_at_threshold": precision,
        "recall_at_threshold": recall,
        "alert_count": alerts,
        "true_positives": true_positives,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
        "precision_95_ci_wilson": wilson_interval(true_positives, alerts),
    }


def select_threshold_for_precision(labels: np.ndarray, scores: np.ndarray, target: float) -> float | None:
    precisions, _recalls, thresholds = precision_recall_curve(labels, scores)
    qualified = np.flatnonzero(precisions[:-1] >= target)
    if not qualified.size:
        return None
    # Thresholds are ascending; the first qualifying threshold maximizes recall.
    return float(thresholds[qualified[0]])


def format_range(window: dict[str, object]) -> str:
    row_range_value = window["row_range"]
    assert isinstance(row_range_value, dict)
    return f"[{row_range_value['row_position_start_inclusive']:,}, {row_range_value['row_position_end_exclusive']:,})"


def percent(value: object) -> str:
    return "—" if value is None else f"{float(value):.2%}"


def number(value: object) -> str:
    return "—" if value is None else f"{float(value):.6f}"


def confidence_interval(value: object) -> str:
    if value is None:
        return "—"
    interval = value
    assert isinstance(interval, dict)
    return f"[{float(interval['lower']):.2%}, {float(interval['upper']):.2%}]"


def make_walk_forward_fold(
    name: str,
    selection_start: int,
    selection_stop: int,
    evaluation_ranges: list[tuple[str, int, int]],
    labels: np.ndarray,
    scores: np.ndarray,
    target: float,
) -> dict[str, object]:
    selection_labels = labels[selection_start:selection_stop]
    selection_scores = scores[selection_start:selection_stop]
    threshold = select_threshold_for_precision(selection_labels, selection_scores, target)
    selection_range = row_range(selection_start, selection_stop)
    fold: dict[str, object] = {
        "name": name,
        "threshold_selection_range": selection_range,
        "threshold_selected": threshold,
        "selection_uses_final_test_labels": selection_stop > int(labels.size * 0.8),
        "selection_metrics_at_selected_threshold": (
            metrics_for_window(selection_labels, selection_scores, threshold) if threshold is not None else None
        ),
        "evaluation_windows": [],
    }
    if threshold is None:
        return fold

    evaluation_windows: list[dict[str, object]] = []
    later_start: int | None = None
    for window_name, start, stop in evaluation_ranges:
        if start < selection_stop:
            raise ValueError(f"walk-forward window {name} selects from rows after evaluation begins")
        details: dict[str, object] = {
            "name": window_name,
            "row_range": row_range(start, stop),
            **metrics_for_window(labels[start:stop], scores[start:stop], threshold),
        }
        evaluation_windows.append(details)
        later_start = start if later_start is None else min(later_start, start)
    fold["evaluation_windows"] = evaluation_windows
    if later_start is not None:
        fold["combined_later_window"] = {
            "row_range": row_range(later_start, labels.size),
            **metrics_for_window(labels[later_start:], scores[later_start:], threshold),
        }

    all_windows_credible = bool(evaluation_windows)
    for window in evaluation_windows:
        alerts = int(window["alert_count"])
        ci = window["precision_95_ci_wilson"]
        point_precision = window["precision_at_threshold"]
        if (
            alerts < MIN_ALERTS_FOR_MEANINGFUL_VOLUME
            or point_precision is None
            or point_precision < target
            or ci is None
            or float(ci["lower"]) < target
        ):
            all_windows_credible = False
    combined = fold.get("combined_later_window")
    if combined is None:
        all_windows_credible = False
    else:
        combined_alerts = int(combined["alert_count"])
        combined_precision = combined["precision_at_threshold"]
        combined_ci = combined["precision_95_ci_wilson"]
        if (
            combined_alerts < MIN_ALERTS_FOR_MEANINGFUL_VOLUME
            or combined_precision is None
            or combined_precision < target
            or combined_ci is None
            or float(combined_ci["lower"]) < target
        ):
            all_windows_credible = False
    fold["credibly_maintains_target_on_all_later_windows"] = all_windows_credible
    return fold


def render_markdown(report: dict[str, object]) -> str:
    dataset = report["dataset"]
    model = report["model"]
    split = report["source_order_split"]
    blocks = report["contiguous_blocks"]
    walk_forward = report["walk_forward"]
    assert isinstance(dataset, dict) and isinstance(model, dict)
    assert isinstance(split, dict) and isinstance(blocks, list) and isinstance(walk_forward, dict)

    lines = [
        "# Source-order score drift and walk-forward threshold report",
        "",
        f"Generated: {report['generated_utc']}",
        "",
        "This analysis reads the existing feature file in its original row order. It does not sort or rewrite features, retrain the model, or change the saved threshold. Blocks are contiguous source-order windows; they are not event-time-sorted windows.",
        "",
        "## Inputs and hashes",
        "",
        f"- Feature file: `{dataset['path']}`; rows: {dataset['rows']:,}; bytes: {dataset['bytes']:,}",
        f"- Feature SHA-256: `{dataset['sha256']}`",
        f"- Model: `{model['path']}`; format `{model['format']}`; LightGBM {model['lightgbm_version']}; SHA-256 `{model['sha256']}`",
        f"- Current threshold: `{model['threshold']:.17g}`; threshold-file SHA-256 `{model['threshold_file_sha256']}`",
        "- Model input columns are the 12 declared numeric features; timestamp and label are not model inputs.",
        "",
        "## Source-order split and current operating point",
        "",
        f"The existing source-order split is train `{format_range({'row_range': split['train']})}`, validation `{format_range({'row_range': split['validation']})}`, and final test `{format_range({'row_range': split['test']})}` (all ranges are zero-based and end-exclusive).",
        "",
        "| Window | Rows | Positive prevalence | Average predicted score | Average precision | Precision at saved threshold | Recall | Alerts | Precision 95% Wilson CI | TP / FP |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    validation_test = report["validation_test_metrics"]
    assert isinstance(validation_test, dict)
    for name in ("validation", "test"):
        entry = validation_test[name]
        assert isinstance(entry, dict)
        lines.append(
            f"| {name} `{format_range({'row_range': entry['row_range']})}` | {entry['rows']:,} | "
            f"{percent(entry['positive_prevalence'])} | {number(entry['average_predicted_score'])} | "
            f"{percent(entry['average_precision'])} | {percent(entry['precision_at_threshold'])} | "
            f"{percent(entry['recall_at_threshold'])} | {entry['alert_count']:,} | "
            f"{confidence_interval(entry['precision_95_ci_wilson'])} | {entry['true_positives']} / {entry['false_positives']} |"
        )
    lines.extend(
        [
            "",
            "The validation-to-test precision drop is accompanied by the following selected-threshold counts: validation "
            f"{validation_test['validation']['true_positives']} TP / {validation_test['validation']['false_positives']} FP; "
            f"test {validation_test['test']['true_positives']} TP / {validation_test['test']['false_positives']} FP. "
            "Compare the prevalence, mean score, and average precision columns to distinguish class-rate change from score-ranking change.",
            "",
            "## Contiguous source-order blocks",
            "",
            "Average precision is sklearn average precision (area under the stepwise precision-recall curve). Precision intervals use the 95% Wilson score interval over alerts.",
            "",
            "| Block | Source-row positions | Rows | Positive prevalence | Average predicted score | Average precision | Precision at threshold | Recall | Alerts | Precision 95% Wilson CI |",
            "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for block in blocks:
        assert isinstance(block, dict)
        lines.append(
            f"| {block['block']} | `{format_range(block)}` | {block['rows']:,} | "
            f"{percent(block['positive_prevalence'])} | {number(block['average_predicted_score'])} | "
            f"{percent(block['average_precision'])} | {percent(block['precision_at_threshold'])} | "
            f"{percent(block['recall_at_threshold'])} | {block['alert_count']:,} | "
            f"{confidence_interval(block['precision_95_ci_wilson'])} |"
        )
    lines.extend(
        [
            "",
            "## Walk-forward threshold study",
            "",
            f"Each candidate is the lowest threshold achieving at least {walk_forward['target_precision']:.0%} precision on its selection window, which maximizes recall on that earlier window. Final-test labels are excluded from every selection window. A later window is considered credible only when it has at least {walk_forward['minimum_alerts_per_window']} alerts, point precision at least {walk_forward['target_precision']:.0%}, and a Wilson 95% lower bound at least {walk_forward['target_precision']:.0%}; the combined later window must also meet those conditions.",
            "",
            "| Candidate | Selection rows | Selected threshold | Selection precision / recall / alerts | Evaluation window | Evaluation rows | Precision | Recall | Alerts | Precision 95% Wilson CI | Credible window? |",
            "|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---|",
        ]
    )
    folds = walk_forward["folds"]
    assert isinstance(folds, list)
    for fold in folds:
        assert isinstance(fold, dict)
        selection_metrics = fold["selection_metrics_at_selected_threshold"]
        selection_summary = "no qualifying threshold"
        if isinstance(selection_metrics, dict):
            selection_summary = (
                f"{percent(selection_metrics['precision_at_threshold'])} / "
                f"{percent(selection_metrics['recall_at_threshold'])} / {selection_metrics['alert_count']:,}"
            )
        evaluation_windows = fold["evaluation_windows"]
        assert isinstance(evaluation_windows, list)
        if not evaluation_windows:
            lines.append(
                f"| {fold['name']} | `{format_range({'row_range': fold['threshold_selection_range']})}` | — | "
                f"{selection_summary} | — | — | — | — | — | — | No |"
            )
            continue
        for evaluation in evaluation_windows:
            assert isinstance(evaluation, dict)
            window_credible = (
                evaluation["alert_count"] >= walk_forward["minimum_alerts_per_window"]
                and evaluation["precision_at_threshold"] is not None
                and evaluation["precision_at_threshold"] >= walk_forward["target_precision"]
                and evaluation["precision_95_ci_wilson"] is not None
                and evaluation["precision_95_ci_wilson"]["lower"] >= walk_forward["target_precision"]
            )
            threshold_text = "—" if fold["threshold_selected"] is None else f"{fold['threshold_selected']:.12g}"
            lines.append(
                f"| {fold['name']} | `{format_range({'row_range': fold['threshold_selection_range']})}` | {threshold_text} | "
                f"{selection_summary} | {evaluation['name']} | `{format_range(evaluation)}` | "
                f"{percent(evaluation['precision_at_threshold'])} | {percent(evaluation['recall_at_threshold'])} | "
                f"{evaluation['alert_count']:,} | {confidence_interval(evaluation['precision_95_ci_wilson'])} | "
                f"{'Yes' if window_credible else 'No'} |"
            )
        combined = fold.get("combined_later_window")
        if isinstance(combined, dict):
            lines.append(
                f"| {fold['name']} combined later | `{format_range({'row_range': fold['threshold_selection_range']})}` | "
                f"{fold['threshold_selected']:.12g} | {selection_summary} | combined later | `{format_range(combined)}` | "
                f"{percent(combined['precision_at_threshold'])} | {percent(combined['recall_at_threshold'])} | "
                f"{combined['alert_count']:,} | {confidence_interval(combined['precision_95_ci_wilson'])} | "
                f"{'Yes' if fold['credibly_maintains_target_on_all_later_windows'] else 'No'} |"
            )
    assessment = walk_forward["assessment"]
    lines.extend(
        [
            "",
            "## Assessment",
            "",
            str(assessment),
            "",
            "No oracle threshold was selected from final-test labels. The final test partition appears only as an evaluation window for thresholds selected on rows ending before the final test begins.",
            "",
            "These findings describe ingestion-order scoring of the existing feature sequence. They do not establish behavior under strict event-time ordering.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    args = parse_args()
    if args.blocks != 10:
        raise ValueError("this walk-forward design uses exactly 10 contiguous source-order blocks")
    if lgb.__version__ != "4.7.0":
        raise RuntimeError(f"analysis requires LightGBM 4.7.0; found {lgb.__version__}")

    protected_paths = {
        "features": args.features,
        "model": args.model,
        "threshold": args.threshold_file,
        "old_alerts": Path("ml_alerts.csv"),
        "source_order_alerts": Path("ml_alerts_v4_source_order.csv"),
    }
    hashes_before = {name: sha256_file(path) for name, path in protected_paths.items() if path.is_file()}
    if "features" not in hashes_before or "model" not in hashes_before or "threshold" not in hashes_before:
        raise FileNotFoundError("feature file, model, and threshold file are all required")

    manifest = json.loads(args.split_manifest.read_text(encoding="utf-8"))
    if manifest["dataset"]["sha256"] != hashes_before["features"]:
        raise ValueError("split manifest hash does not match the current immutable feature file")
    row_count = int(manifest["dataset"]["rows"])
    threshold = float(args.threshold_file.read_text(encoding="utf-8").strip())
    if not 0 <= threshold <= 1:
        raise ValueError(f"saved threshold is outside [0, 1]: {threshold}")

    model_lines = args.model.read_text(encoding="utf-8").splitlines()
    model_format = next((line.split("=", 1)[1] for line in model_lines if line.startswith("version=")), None)
    booster = lgb.Booster(model_file=str(args.model))
    if booster.num_feature() != len(FEATURE_COLUMNS):
        raise ValueError(f"model has {booster.num_feature()} features, expected {len(FEATURE_COLUMNS)}")

    schema = {column: pl.Float32 for column in FEATURE_COLUMNS}
    schema[LABEL_COLUMN] = pl.Int8
    frame = pl.read_csv(
        args.features,
        columns=[*FEATURE_COLUMNS, LABEL_COLUMN],
        schema_overrides=schema,
        infer_schema_length=10_000,
    )
    if frame.height != row_count:
        raise ValueError(f"feature rows changed or manifest is stale: found {frame.height:,}, expected {row_count:,}")
    features = frame.select(FEATURE_COLUMNS).to_numpy()
    labels = frame.get_column(LABEL_COLUMN).to_numpy()
    if not np.isfinite(features).all() or not np.isin(labels, [0, 1]).all():
        raise ValueError("feature file contains non-finite features or non-binary labels")
    scores = booster.predict(features)
    if not np.isfinite(scores).all() or np.any(scores < 0) or np.any(scores > 1):
        raise ValueError("model produced invalid probabilities")

    blocks: list[dict[str, object]] = []
    block_ranges: list[tuple[int, int]] = []
    for block_index in range(args.blocks):
        start = block_index * row_count // args.blocks
        stop = (block_index + 1) * row_count // args.blocks
        block_ranges.append((start, stop))
        blocks.append(
            {
                "block": block_index + 1,
                "row_range": row_range(start, stop),
                **metrics_for_window(labels[start:stop], scores[start:stop], threshold),
            }
        )

    train_range = manifest["dataset"]["row_ranges"]["train"]
    validation_range = manifest["dataset"]["row_ranges"]["validation"]
    test_range = manifest["dataset"]["row_ranges"]["test"]
    validation_start = int(validation_range["row_position_start_inclusive"])
    validation_stop = int(validation_range["row_position_end_exclusive"])
    test_start = int(test_range["row_position_start_inclusive"])
    test_stop = int(test_range["row_position_end_exclusive"])
    if (validation_start, validation_stop, test_start, test_stop) != (int(row_count * 0.6), int(row_count * 0.8), int(row_count * 0.8), row_count):
        raise ValueError("manifest source-order split boundaries are unexpected")

    validation_test_metrics = {
        "validation": {"row_range": validation_range, **metrics_for_window(labels[validation_start:validation_stop], scores[validation_start:validation_stop], threshold)},
        "test": {"row_range": test_range, **metrics_for_window(labels[test_start:test_stop], scores[test_start:test_stop], threshold)},
    }

    # The model was fitted on rows 0..60%. Use only held-out validation rows for
    # threshold calibration in these walk-forward comparisons. Test labels are
    # never passed to threshold selection.
    half_validation = (validation_start + validation_stop) // 2
    block6_start, block6_stop = block_ranges[6]
    block7_start, block7_stop = block_ranges[7]
    block8_start, block8_stop = block_ranges[8]
    block9_start, block9_stop = block_ranges[9]
    if (block6_start, block6_stop, block7_start, block7_stop, block8_start, block9_stop) != (
        validation_start,
        half_validation,
        half_validation,
        validation_stop,
        test_start,
        test_stop,
    ):
        raise ValueError("walk-forward study requires the ten-block 60/20/20 boundaries")

    target_precision = 0.90
    fold_one = make_walk_forward_fold(
        "calibrate block 7, evaluate later blocks",
        block6_start,
        block6_stop,
        [("block 8", block7_start, block7_stop), ("block 9", block8_start, block8_stop), ("block 10", block9_start, block9_stop)],
        labels,
        scores,
        target_precision,
    )
    fold_two = make_walk_forward_fold(
        "calibrate validation blocks 7–8, evaluate final test",
        validation_start,
        validation_stop,
        [("block 9", block8_start, block8_stop), ("block 10", block9_start, block9_stop)],
        labels,
        scores,
        target_precision,
    )
    folds = [fold_one, fold_two]
    credible = any(bool(fold.get("credibly_maintains_target_on_all_later_windows")) for fold in folds)
    if credible:
        assessment = (
            "At least one threshold selected without final-test labels met the report's 90% precision credibility "
            "criterion across its later windows while retaining the minimum alert volume."
        )
    else:
        assessment = (
            "No threshold policy selected from prior source-row windows credibly maintained at least 90% precision "
            "across all later windows while retaining the defined alert volume. Under the stated criterion, the model "
            "cannot meet the operating requirement with the available history."
        )

    report: dict[str, object] = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "sequence_semantics": "original source-row ingestion order; no sort, shuffle, or feature regeneration",
        "dataset": {
            "path": str(args.features),
            "sha256": hashes_before["features"],
            "bytes": args.features.stat().st_size,
            "rows": row_count,
            "block_count": args.blocks,
            "block_boundary_rule": "block k covers [floor(k*N/B), floor((k+1)*N/B)) for k=0..B-1",
            "model_features": FEATURE_COLUMNS,
            "excluded_model_inputs": ["Timestamp", LABEL_COLUMN, "source_row_index", "split_metadata"],
        },
        "model": {
            "path": str(args.model),
            "sha256": hashes_before["model"],
            "format": model_format,
            "lightgbm_version": lgb.__version__,
            "threshold": threshold,
            "threshold_file_path": str(args.threshold_file),
            "threshold_file_sha256": hashes_before["threshold"],
        },
        "source_order_split": {"train": train_range, "validation": validation_range, "test": test_range},
        "validation_test_metrics": validation_test_metrics,
        "contiguous_blocks": blocks,
        "walk_forward": {
            "target_precision": target_precision,
            "threshold_selection_rule": "lowest threshold meeting target precision on the selection window; maximizes selection-window recall",
            "final_test_labels_used_for_selection": False,
            "minimum_alerts_per_window": MIN_ALERTS_FOR_MEANINGFUL_VOLUME,
            "credibility_rule": "each later window and the combined later window must have >=25 alerts, point precision >=90%, and Wilson 95% lower bound >=90%",
            "folds": folds,
            "any_policy_credibly_maintains_target": credible,
            "assessment": assessment,
        },
        "protected_files_sha256_before_after": {},
        "notes": [
            "Per-block performance for source rows before the training boundary is descriptive and in-sample for this fixed model.",
            "Threshold selection in the walk-forward study is restricted to held-out rows from the existing validation period, which precedes the final test partition.",
            "No oracle threshold or oracle precision-recall curve was computed on final-test labels.",
            "The report evaluates ingestion-order features and does not establish strict event-time performance.",
        ],
    }

    hashes_after = {name: sha256_file(path) for name, path in protected_paths.items() if path.is_file()}
    if hashes_before != hashes_after:
        raise RuntimeError(f"a protected input changed during analysis: before={hashes_before}, after={hashes_after}")
    report["protected_files_sha256_before_after"] = {
        name: {"before": digest, "after": hashes_after[name]}
        for name, digest in hashes_before.items()
    }

    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    args.report.write_text(render_markdown(report), encoding="utf-8")
    print(f"Saved report: {args.report}")
    print(f"Saved machine-readable data: {args.json_out}")
    print(f"Rows analyzed: {row_count:,}; blocks: {args.blocks}; current threshold: {threshold:.17g}")
    print(f"Validation precision/recall/alerts: {validation_test_metrics['validation']['precision_at_threshold']:.6f}/{validation_test_metrics['validation']['recall_at_threshold']:.6f}/{validation_test_metrics['validation']['alert_count']}")
    print(f"Test precision/recall/alerts: {validation_test_metrics['test']['precision_at_threshold']:.6f}/{validation_test_metrics['test']['recall_at_threshold']:.6f}/{validation_test_metrics['test']['alert_count']}")
    print(f"Credible prior-selected 90% policy: {credible}")
    print(f"Feature SHA-256: {hashes_before['features']}")
    print(f"Model SHA-256: {hashes_before['model']}")


if __name__ == "__main__":
    main()
