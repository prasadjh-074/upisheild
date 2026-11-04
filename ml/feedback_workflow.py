#!/usr/bin/env python3
"""Score future source-order feature batches and gate release on later labels."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import polars as pl

import analyze_source_order_drift as drift


FEATURE_COLUMNS = drift.FEATURE_COLUMNS
LABEL_COLUMN = "EventualLabel"
LEDGER_COLUMNS = [
    "SourceRowBatchStartInclusive",
    "SourceRowBatchEndExclusive",
    "SourceRowPosition",
    "Timestamp",
    "FeaturesSHA256",
    "ModelSHA256",
    "ThresholdFileSHA256",
    "Threshold",
    "ThresholdSelectionRowStartInclusive",
    "ThresholdSelectionRowEndExclusive",
    "Score",
    "Decision",
    "ReleaseStatus",
    "EventualLabel",
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as tmp:
        temp_path = Path(tmp.name)
        tmp.write(value)
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(temp_path, path)


def load_release_context(status_path: Path, model_path: Path, threshold_path: Path) -> dict[str, Any]:
    status = json.loads(status_path.read_text(encoding="utf-8"))
    model_hash = sha256_file(model_path)
    threshold_hash = sha256_file(threshold_path)
    if model_hash != status["model_sha256"]:
        raise ValueError("current model hash does not match release status")
    if threshold_hash != status["threshold_file_sha256"]:
        raise ValueError("current threshold hash does not match release status")
    if lgb.__version__ != status["lightgbm_version"]:
        raise ValueError(f"release expects LightGBM {status['lightgbm_version']}, found {lgb.__version__}")
    threshold = float(threshold_path.read_text(encoding="utf-8").strip())
    if threshold != float(status["threshold"]):
        raise ValueError("threshold value does not match release status")
    return {
        "status": status,
        "model_hash": model_hash,
        "threshold_hash": threshold_hash,
        "threshold": threshold,
    }


def write_csv_atomically(path: Path, header: list[str], rows: Any, *, refuse_existing: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if refuse_existing and path.exists():
        raise FileExistsError(f"refusing to overwrite existing feedback ledger {path}")
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as target:
            writer = csv.writer(target)
            writer.writerow(header)
            writer.writerows(rows)
            target.flush()
            os.fsync(target.fileno())
        if refuse_existing:
            try:
                # The temporary file lives beside the destination, so this
                # hard link is an atomic no-clobber commit on the same volume.
                os.link(temp_path, path)
            except FileExistsError:
                raise FileExistsError(f"refusing to overwrite existing feedback ledger {path}") from None
            temp_path.unlink()
        else:
            os.replace(temp_path, path)
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise


def decision_for_score(score: float, threshold: float, release_status: str) -> str:
    if score < threshold:
        return "below_threshold"
    if release_status == "high_precision":
        return "high_precision_candidate"
    return "manual_review_candidate"


def score_command(args: argparse.Namespace) -> None:
    if lgb.__version__ != "4.7.0":
        raise RuntimeError(f"scoring requires LightGBM 4.7.0; found {lgb.__version__}")
    if args.source_row_start < 0:
        raise ValueError("--source-row-start must be non-negative")
    context = load_release_context(args.status, args.model, args.threshold_file)
    status = context["status"]
    source_row_start = int(args.source_row_start)
    if source_row_start < int(status["history_source_row_end_exclusive"]):
        raise ValueError(
            f"new scoring rows must start at or after existing history end "
            f"{status['history_source_row_end_exclusive']}; got {source_row_start}"
        )
    selection = status["threshold_selection_source_rows"]
    selection_start = int(selection["start_inclusive"])
    selection_end = int(selection["end_exclusive"])
    validate_threshold_provenance(selection_start, selection_end, source_row_start)

    columns = ["Timestamp", *FEATURE_COLUMNS]
    schema = {column: pl.Float32 for column in FEATURE_COLUMNS}
    schema["Timestamp"] = pl.Int64
    frame = pl.read_csv(args.features, columns=columns, schema_overrides=schema, infer_schema_length=10_000)
    if frame.height == 0:
        raise ValueError("feature batch is empty")
    features = frame.select(FEATURE_COLUMNS).to_numpy()
    timestamps = frame.get_column("Timestamp").to_numpy()
    if not np.isfinite(features).all():
        raise ValueError("new feature batch contains NaN or infinite values")
    model = lgb.Booster(model_file=str(args.model))
    if model.num_feature() != len(FEATURE_COLUMNS):
        raise ValueError(f"model has {model.num_feature()} features, expected {len(FEATURE_COLUMNS)}")
    scores = model.predict(features)
    if not np.isfinite(scores).all() or np.any(scores < 0) or np.any(scores > 1):
        raise ValueError("model produced invalid probabilities")

    row_count = frame.height
    source_row_end = source_row_start + row_count
    feature_hash = sha256_file(args.features)
    release_status = str(status["release_status"])

    def rows():
        for offset, (timestamp, score) in enumerate(zip(timestamps, scores)):
            yield [
                source_row_start,
                source_row_end,
                source_row_start + offset,
                int(timestamp),
                feature_hash,
                context["model_hash"],
                context["threshold_hash"],
                f"{context['threshold']:.17g}",
                selection_start,
                selection_end,
                f"{float(score):.17g}",
                decision_for_score(float(score), context["threshold"], release_status),
                release_status,
                "",
            ]

    write_csv_atomically(args.out, LEDGER_COLUMNS, rows(), refuse_existing=True)
    print(f"Scored rows [{source_row_start:,}, {source_row_end:,}) in source order")
    print(f"Model SHA-256: {context['model_hash']}")
    print(f"Threshold: {context['threshold']:.17g}")
    print(f"Release status: {release_status}; above-threshold rows remain review candidates")
    print(f"Feedback ledger: {args.out}")


def validate_threshold_provenance(selection_start: int, selection_end: int, evaluation_start: int) -> None:
    if selection_start < 0 or selection_end <= selection_start:
        raise ValueError("threshold-selection source-row range is invalid")
    if selection_end > evaluation_start:
        raise ValueError(
            f"threshold selection ends at row {selection_end}, after evaluation starts at row {evaluation_start}; "
            "evaluation labels cannot be used to select the threshold"
        )


def evaluate_labeled_window(
    labels: np.ndarray,
    scores: np.ndarray,
    threshold: float,
    selection_start: int,
    selection_end: int,
    evaluation_start: int,
) -> dict[str, Any]:
    # Check provenance before calculating any metric from evaluation labels.
    validate_threshold_provenance(selection_start, selection_end, evaluation_start)
    return drift.metrics_for_window(labels, scores, threshold)


def promotion_gate(
    metrics: dict[str, Any],
    target_precision: float = 0.90,
    minimum_alerts: int = drift.MIN_ALERTS_FOR_MEANINGFUL_VOLUME,
) -> dict[str, Any]:
    ci = metrics["precision_95_ci_wilson"]
    precision = metrics["precision_at_threshold"]
    lower = None if ci is None else float(ci["lower"])
    passed = (
        int(metrics["alert_count"]) >= minimum_alerts
        and precision is not None
        and float(precision) >= target_precision
        and lower is not None
        and lower >= target_precision
    )
    return {
        "passed": passed,
        "target_precision": target_precision,
        "minimum_alert_count": minimum_alerts,
        "alert_count": int(metrics["alert_count"]),
        "precision": precision,
        "wilson_95_lower": lower,
    }


def load_evaluation_ledger(path: Path) -> tuple[list[dict[str, str]], int, int]:
    with path.open("r", encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        missing = [column for column in LEDGER_COLUMNS if column not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"feedback ledger is missing columns: {missing}")
        rows = list(reader)
    if not rows:
        raise ValueError("evaluation ledger contains no rows")
    start = int(rows[0]["SourceRowBatchStartInclusive"])
    end = int(rows[0]["SourceRowBatchEndExclusive"])
    if end <= start or len(rows) != end - start:
        raise ValueError("evaluation ledger range does not match its row count")
    for offset, row in enumerate(rows):
        if int(row["SourceRowBatchStartInclusive"]) != start or int(row["SourceRowBatchEndExclusive"]) != end:
            raise ValueError("evaluation ledger contains inconsistent batch source ranges")
        if int(row["SourceRowPosition"]) != start + offset:
            raise ValueError("evaluation ledger source positions are not contiguous and in source order")
        if row[LABEL_COLUMN] not in {"0", "1"}:
            raise ValueError(f"eventual label missing or non-binary at source row {start + offset}")
    return rows, start, end


def prior_history_block_metrics(
    history_features: Path,
    history_end: int,
    model: lgb.Booster,
    threshold: float,
) -> tuple[str, list[dict[str, Any]]]:
    columns = [*FEATURE_COLUMNS, "Is_Laundering"]
    schema = {column: pl.Float32 for column in FEATURE_COLUMNS}
    schema["Is_Laundering"] = pl.Int8
    # Bound ingestion as well as metric calculation at the evaluation start.
    # This prevents later labels in an extended history file from entering the
    # analysis frame at all.
    frame = pl.read_csv(
        history_features,
        columns=columns,
        schema_overrides=schema,
        infer_schema_length=10_000,
        n_rows=history_end,
    )
    if frame.height < history_end:
        raise ValueError(f"history feature file has {frame.height:,} rows but evaluation begins at {history_end:,}")
    # If the supplied history file includes later rows, discard them before scoring.
    frame = frame.slice(0, history_end)
    if frame.height == 0:
        raise ValueError("no pre-evaluation history rows available")
    features = frame.select(FEATURE_COLUMNS).to_numpy()
    labels = frame.get_column("Is_Laundering").to_numpy()
    if not np.isfinite(features).all() or not np.isin(labels, [0, 1]).all():
        raise ValueError("pre-evaluation history has invalid features or labels")
    scores = model.predict(features)
    block_metrics = []
    block_count = 10
    for block in range(block_count):
        start = block * history_end // block_count
        end = (block + 1) * history_end // block_count
        block_metrics.append(
            {
                "block": block + 1,
                "row_range": drift.row_range(start, end),
                **drift.metrics_for_window(labels[start:end], scores[start:end], threshold),
            }
        )
    return sha256_file(history_features), block_metrics


def evaluate_command(args: argparse.Namespace) -> None:
    context = load_release_context(args.status, args.model, args.threshold_file)
    status = context["status"]
    rows, evaluation_start, evaluation_end = load_evaluation_ledger(args.ledger)
    selection = status["threshold_selection_source_rows"]
    selection_start = int(selection["start_inclusive"])
    selection_end = int(selection["end_exclusive"])
    validate_threshold_provenance(selection_start, selection_end, evaluation_start)
    if evaluation_start < int(status["history_source_row_end_exclusive"]):
        raise ValueError("evaluation window overlaps the already processed history")

    for row in rows:
        if row["ModelSHA256"] != context["model_hash"]:
            raise ValueError("evaluation ledger model hash does not match the active release")
        if row["ThresholdFileSHA256"] != context["threshold_hash"]:
            raise ValueError("evaluation ledger threshold hash does not match the active release")
        if float(row["Threshold"]) != context["threshold"]:
            raise ValueError("evaluation ledger threshold differs from the active saved threshold")
        if int(row["ThresholdSelectionRowStartInclusive"]) != selection_start or int(row["ThresholdSelectionRowEndExclusive"]) != selection_end:
            raise ValueError("evaluation ledger threshold-selection provenance differs from release status")

    labels = np.asarray([int(row[LABEL_COLUMN]) for row in rows], dtype=np.int8)
    scores = np.asarray([float(row["Score"]) for row in rows], dtype=np.float64)
    if not np.isfinite(scores).all() or np.any(scores < 0) or np.any(scores > 1):
        raise ValueError("evaluation ledger contains invalid scores")
    evaluation_metrics = evaluate_labeled_window(
        labels,
        scores,
        context["threshold"],
        selection_start,
        selection_end,
        evaluation_start,
    )
    gate = promotion_gate(evaluation_metrics)

    model = lgb.Booster(model_file=str(args.model))
    history_hash, history_blocks = prior_history_block_metrics(
        args.history_features,
        evaluation_start,
        model,
        context["threshold"],
    )
    evaluation_hash = sha256_file(args.ledger)
    prior_history_hash = sha256_file(args.history_features)
    next_status = dict(status)
    next_status["release_status"] = "high_precision" if gate["passed"] else "manual_review_only"
    next_status["automated_actions_allowed"] = False
    next_status["history_source_row_end_exclusive"] = evaluation_end
    next_status["latest_evaluation"] = {
        "passed": gate["passed"],
        "evaluation_row_start_inclusive": evaluation_start,
        "evaluation_row_end_exclusive": evaluation_end,
        "threshold_selection_row_end_exclusive": selection_end,
        "alert_count": gate["alert_count"],
        "precision": gate["precision"] if gate["precision"] is not None else 0.0,
        "wilson_95_lower": gate["wilson_95_lower"] if gate["wilson_95_lower"] is not None else 0.0,
        "reason": "passed promotion gate" if gate["passed"] else "later labelled window failed promotion gate",
    }

    report = {
        "evaluation_ledger": str(args.ledger),
        "evaluation_ledger_sha256": evaluation_hash,
        "evaluation_source_row_range": drift.row_range(evaluation_start, evaluation_end),
        "evaluation_labels_used_for_threshold_selection": False,
        "threshold_selection_source_row_range": drift.row_range(selection_start, selection_end),
        "threshold": context["threshold"],
        "model_sha256": context["model_hash"],
        "threshold_file_sha256": context["threshold_hash"],
        "evaluation_metrics": evaluation_metrics,
        "promotion_gate": gate,
        "release_status_after_evaluation": next_status["release_status"],
        "automated_actions_allowed": False,
        "history_features_path": str(args.history_features),
        "history_features_sha256": prior_history_hash,
        "history_rows_used": evaluation_start,
        "history_drift_blocks": history_blocks,
        "notes": [
            "The threshold is loaded from the release status and is not recalculated using evaluation labels.",
            "History drift blocks contain only source rows strictly before the evaluation window.",
            "High-precision status is a review classification; automated actions remain disabled.",
        ],
    }
    atomic_write_text(args.report_out, json.dumps(report, indent=2, allow_nan=False) + "\n")
    atomic_write_text(args.status, json.dumps(next_status, indent=2) + "\n")
    print(f"Evaluation rows [{evaluation_start:,}, {evaluation_end:,})")
    print(f"Precision={gate['precision']!s}; alerts={gate['alert_count']}; Wilson lower={gate['wilson_95_lower']!s}")
    print(f"Promotion passed: {gate['passed']}; release status: {next_status['release_status']}")
    print(f"Evaluation report: {args.report_out}")
    print(f"Release status: {args.status}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    score = subparsers.add_parser("score", help="score a new source-order feature batch and create a feedback ledger")
    score.add_argument("--features", type=Path, required=True, help="new CSV with Timestamp and the 12 feature columns")
    score.add_argument("--source-row-start", type=int, required=True, help="global zero-based source position of the first row")
    score.add_argument("--out", type=Path, required=True, help="new ledger CSV; existing files are never overwritten")
    score.add_argument("--model", type=Path, default=Path("lgbm_model.txt"))
    score.add_argument("--threshold-file", type=Path, default=Path("lgbm_threshold.txt"))
    score.add_argument("--status", type=Path, default=Path("ml/release_status.json"))

    evaluate = subparsers.add_parser("evaluate", help="evaluate a later labelled window using only earlier history")
    evaluate.add_argument("--ledger", type=Path, required=True, help="copy of a scored ledger with EventualLabel filled")
    evaluate.add_argument("--history-features", type=Path, default=Path("ml_features.csv"))
    evaluate.add_argument("--report-out", type=Path, default=Path("ml/feedback_evaluation.json"))
    evaluate.add_argument("--model", type=Path, default=Path("lgbm_model.txt"))
    evaluate.add_argument("--threshold-file", type=Path, default=Path("lgbm_threshold.txt"))
    evaluate.add_argument("--status", type=Path, default=Path("ml/release_status.json"))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.command == "score":
        score_command(args)
    elif args.command == "evaluate":
        evaluate_command(args)
    else:
        raise ValueError(f"unknown command {args.command}")


if __name__ == "__main__":
    main()
