#!/usr/bin/env python3
"""Generate threshold-policy evidence from existing UPIShield artifacts.

This script never trains, rewrites a model/threshold, regenerates features, or
uses test labels for selection. It writes only the two requested policy reports.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import lightgbm as lgb
import numpy as np
import polars as pl

try:  # works when run as a script from ml/ or imported as ml.*
    from threshold_policy import (
        DEFAULT_MIN_VALIDATION_CANDIDATES,
        DEFAULT_MIN_WILSON_LOWER_BOUND,
        DEFAULT_TARGET_PRECISION,
        SAFE_FALLBACK_THRESHOLD,
        ThresholdPolicySettings,
        select_validation_threshold,
    )
except ModuleNotFoundError:  # pragma: no cover - import-mode compatibility
    from ml.threshold_policy import (
        DEFAULT_MIN_VALIDATION_CANDIDATES,
        DEFAULT_MIN_WILSON_LOWER_BOUND,
        DEFAULT_TARGET_PRECISION,
        SAFE_FALLBACK_THRESHOLD,
        ThresholdPolicySettings,
        select_validation_threshold,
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
TIMESTAMP_COLUMN = "Timestamp"
LABEL_COLUMN = "Is_Laundering"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-features", type=Path, default=Path("ml_features.csv"))
    parser.add_argument("--source-model", type=Path, default=Path("lgbm_model.txt"))
    parser.add_argument("--source-manifest", type=Path, default=Path("ml_split_manifest.json"))
    parser.add_argument("--source-report", type=Path, default=Path("ml/source_order_threshold_policy_report.json"))
    parser.add_argument("--event-features", type=Path, default=Path("event_time/ml_features.csv"))
    parser.add_argument("--event-model", type=Path, default=Path("event_time/lgbm_model.txt"))
    parser.add_argument("--event-manifest", type=Path, default=Path("event_time/split_manifest.json"))
    parser.add_argument("--event-report", type=Path, default=Path("event_time/threshold_policy_report.json"))
    parser.add_argument("--target-precision", type=float, default=DEFAULT_TARGET_PRECISION)
    parser.add_argument("--minimum-validation-candidates", type=int, default=DEFAULT_MIN_VALIDATION_CANDIDATES)
    parser.add_argument("--minimum-wilson-lower-bound", type=float, default=DEFAULT_MIN_WILSON_LOWER_BOUND)
    return parser.parse_args()


def load_validation_data(features_path: Path, model_path: Path, manifest_path: Path, event_time: bool) -> tuple[np.ndarray, np.ndarray, dict, int]:
    frame = pl.read_csv(features_path, infer_schema_length=10_000, try_parse_dates=False)
    required = [TIMESTAMP_COLUMN, *FEATURE_COLUMNS, LABEL_COLUMN]
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise ValueError(f"{features_path} is missing required columns: {missing}")
    frame = frame.select(required).with_columns(
        pl.col(TIMESTAMP_COLUMN).cast(pl.Int64, strict=True),
        *[pl.col(column).cast(pl.Float32, strict=True) for column in FEATURE_COLUMNS],
        pl.col(LABEL_COLUMN).cast(pl.Int8, strict=True),
    )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if event_time:
        split = manifest["split_ranges"]["validation"]
        best_iteration = int(manifest["training"]["best_iteration"])
    else:
        split = manifest["dataset"]["row_ranges"]["validation"]
        best_iteration = int(manifest["training"]["best_iteration"])
    start = int(split["event_time_position_start_inclusive"] if event_time else split["row_position_start_inclusive"])
    end = int(split["event_time_position_end_exclusive"] if event_time else split["row_position_end_exclusive"])
    if not 0 <= start < end <= frame.height:
        raise ValueError(f"invalid validation range [{start}, {end}) for {features_path} rows={frame.height}")
    x_validation = frame.select(FEATURE_COLUMNS).to_numpy()[start:end]
    y_validation = frame.get_column(LABEL_COLUMN).to_numpy()[start:end]
    booster = lgb.Booster(model_file=str(model_path))
    scores = booster.predict(x_validation, num_iteration=best_iteration)
    return np.asarray(y_validation, dtype=np.int8), np.asarray(scores, dtype=np.float64), split, best_iteration


def build_report(
    pipeline: str,
    features_path: Path,
    model_path: Path,
    manifest_path: Path,
    event_time: bool,
    settings: ThresholdPolicySettings,
) -> dict:
    labels, scores, validation_split, best_iteration = load_validation_data(
        features_path, model_path, manifest_path, event_time
    )
    selection = select_validation_threshold(labels, scores, settings)
    selected_candidate = None
    if selection.selection_succeeded:
        selected_candidate = next(
            candidate
            for candidate in selection.candidates
            if candidate["threshold"] == selection.selected_threshold
        )
    return {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "pipeline": pipeline,
        "model": {
            "path": str(model_path),
            "sha256": sha256_file(model_path),
            "lightgbm_version": lgb.__version__,
            "best_iteration": best_iteration,
            "format": "v4",
        },
        "features": {
            "path": str(features_path),
            "sha256": sha256_file(features_path),
            "rows": int(labels.size),
            "model_features": FEATURE_COLUMNS,
            "excluded_from_model_features": [TIMESTAMP_COLUMN, LABEL_COLUMN, "source_row_index", "split_metadata"],
        },
        "validation_split": validation_split,
        "policy": {
            "target_point_precision": settings.target_precision,
            "minimum_validation_candidates": settings.minimum_validation_candidates,
            "minimum_wilson_95_lower_bound": settings.minimum_wilson_lower_bound,
            "wilson_confidence": 0.95,
            "selection_labels": "validation only",
            "selection_objective": "highest validation recall",
            "tie_breaking": ["lower threshold", "higher candidate count", "lower false positives"],
            "safe_fallback_threshold": SAFE_FALLBACK_THRESHOLD,
        },
        "candidate_thresholds": selection.candidates,
        "selection": {
            "status": "selected" if selection.selection_succeeded else "failed",
            "selection_succeeded": selection.selection_succeeded,
            "selected_threshold": selection.selected_threshold if selection.selection_succeeded else None,
            "selected_candidate": selected_candidate,
            "fallback_used": not selection.selection_succeeded,
            "fallback_threshold": SAFE_FALLBACK_THRESHOLD if not selection.selection_succeeded else None,
            "outcome": (
                "eligible validation threshold selected"
                if selection.selection_succeeded
                else "no threshold qualified; explicit safe fallback 1.0 retained for manual review only"
            ),
        },
        "test_labels_used_for_selection": False,
        "test_labels_statement": "Final test labels were not loaded or used by threshold selection; any test evaluation is a separate diagnostic/release step.",
    }


def write_report(path: Path, report: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as output:
        json.dump(report, output, separators=(",", ":"))
        output.write("\n")


def main() -> None:
    args = parse_args()
    if lgb.__version__ != "4.7.0":
        raise RuntimeError(f"LightGBM 4.7.0 is required; found {lgb.__version__}")
    settings = ThresholdPolicySettings(
        target_precision=args.target_precision,
        minimum_validation_candidates=args.minimum_validation_candidates,
        minimum_wilson_lower_bound=args.minimum_wilson_lower_bound,
    )
    source_report = build_report(
        "source_order",
        args.source_features,
        args.source_model,
        args.source_manifest,
        False,
        settings,
    )
    event_report = build_report(
        "event_time",
        args.event_features,
        args.event_model,
        args.event_manifest,
        True,
        settings,
    )
    write_report(args.source_report, source_report)
    write_report(args.event_report, event_report)
    for report in (source_report, event_report):
        selection = report["selection"]
        print(
            f"{report['pipeline']}: status={selection['status']} "
            f"threshold={selection['selected_threshold'] if selection['selection_succeeded'] else SAFE_FALLBACK_THRESHOLD} "
            f"candidates_evaluated={len(report['candidate_thresholds'])}"
        )


if __name__ == "__main__":
    main()
