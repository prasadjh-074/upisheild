#!/usr/bin/env python3
"""Read-only evaluation of the source-order policy-locked threshold."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score

try:
    from threshold_policy import wilson_interval
except ModuleNotFoundError:  # pragma: no cover - package import compatibility
    from ml.threshold_policy import wilson_interval


EXPECTED_LOCKED_THRESHOLD = 0.6342798965047625
FEATURE_COLUMNS = [
    "TxAmount", "Sender_InAmt24h", "Sender_OutAmt24h", "Sender_InDeg",
    "Sender_OutDeg", "Sender_PassRatio", "Sender_HoldMins",
    "Receiver_InAmt24h", "Receiver_OutAmt24h", "Receiver_InDeg",
    "Receiver_OutDeg", "Rule_Hit",
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_locked_threshold(
    policy_report: dict[str, Any], model_hash: str, feature_hash: str
) -> tuple[float, dict[str, Any]]:
    """Validate provenance and return the immutable validation-selected cutoff."""
    if policy_report.get("pipeline") != "source_order":
        raise ValueError("threshold policy report is not for the source-order pipeline")
    if policy_report.get("model", {}).get("sha256") != model_hash:
        raise ValueError("policy report model hash does not match the current source-order model")
    if policy_report.get("features", {}).get("sha256") != feature_hash:
        raise ValueError("policy report feature hash does not match the current feature file")
    selection = policy_report.get("selection", {})
    if selection.get("status") != "selected" or selection.get("selection_succeeded") is not True:
        raise ValueError("policy report does not contain a successful threshold selection")
    threshold = selection.get("selected_threshold")
    if threshold != EXPECTED_LOCKED_THRESHOLD:
        raise ValueError(f"locked threshold must equal {EXPECTED_LOCKED_THRESHOLD!r}; found {threshold!r}")
    if policy_report.get("test_labels_used_for_selection") is not False:
        raise ValueError("policy report does not confirm test-label isolation")
    return float(threshold), selection.get("selected_candidate", {})


def passes_promotion_gate(candidate_count: int, precision: float, wilson_lower: float) -> bool:
    return candidate_count >= 25 and precision >= 0.90 and wilson_lower >= 0.90


def score_metrics(labels: np.ndarray, scores: np.ndarray, threshold: float) -> dict[str, Any]:
    labels = np.asarray(labels, dtype=np.int8)
    scores = np.asarray(scores, dtype=np.float64)
    decisions = scores >= threshold
    candidate_count = int(decisions.sum())
    true_positives = int(np.count_nonzero(decisions & (labels == 1)))
    false_positives = candidate_count - true_positives
    false_negatives = int(np.count_nonzero(~decisions & (labels == 1)))
    precision = true_positives / candidate_count if candidate_count else 0.0
    positive_count = int((labels == 1).sum())
    recall = true_positives / positive_count if positive_count else 0.0
    lower, upper = wilson_interval(true_positives, candidate_count)
    return {
        "threshold": float(threshold),
        "candidate_count": candidate_count,
        "true_positives": true_positives,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
        "precision": precision,
        "recall": recall,
        "auprc": float(average_precision_score(labels, scores)),
        "wilson_95": {"lower": lower, "upper": upper},
        "promotion_quality_gate": {
            "minimum_candidates": 25,
            "minimum_point_precision": 0.90,
            "minimum_wilson_95_lower_bound": 0.90,
            "passed": passes_promotion_gate(candidate_count, precision, lower),
        },
    }


def read_test_partition(feature_path: Path, start: int, stop: int) -> tuple[np.ndarray, np.ndarray]:
    required = [*FEATURE_COLUMNS, "Is_Laundering"]
    frame = (
        pl.scan_csv(feature_path, infer_schema_length=10_000, try_parse_dates=False)
        .slice(start, stop - start)
        .select(required)
        .collect()
    )
    if frame.height != stop - start:
        raise ValueError(f"test partition has {frame.height} rows; expected {stop - start}")
    x = frame.select(FEATURE_COLUMNS).cast(pl.Float32).to_numpy()
    y = frame.get_column("Is_Laundering").cast(pl.Int8).to_numpy()
    if not np.isfinite(x).all() or not np.isin(y, [0, 1]).all():
        raise ValueError("test partition contains invalid feature values or labels")
    return x, y


def build_reports(root: Path) -> tuple[dict[str, Any], str]:
    model_path = root / "lgbm_model.txt"
    feature_path = root / "ml_features.csv"
    policy_path = root / "ml/source_order_threshold_policy_report.json"
    manifest_path = root / "ml_split_manifest.json"
    deployed_threshold_path = root / "lgbm_threshold.txt"

    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    model_hash = sha256_file(model_path)
    feature_hash = sha256_file(feature_path)
    threshold, validation_evidence = load_locked_threshold(policy, model_hash, feature_hash)

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    test_range = manifest["dataset"]["row_ranges"]["test"]
    start = int(test_range["row_position_start_inclusive"])
    stop = int(test_range["row_position_end_exclusive"])
    if stop - start != int(test_range["rows"]):
        raise ValueError("test range row count is internally inconsistent")

    features, labels = read_test_partition(feature_path, start, stop)
    booster = lgb.Booster(model_file=str(model_path))
    scores = np.asarray(booster.predict(features), dtype=np.float64)
    if scores.shape != labels.shape or not np.isfinite(scores).all():
        raise ValueError("model returned invalid test scores")

    locked_metrics = score_metrics(labels, scores, threshold)
    deployed_threshold = float(deployed_threshold_path.read_text(encoding="utf-8").strip())
    historical_metrics = score_metrics(labels, scores, deployed_threshold)
    report: dict[str, Any] = {
        "evaluation": "single untouched source-order test evaluation",
        "pipeline": "source_order",
        "model": {"path": "lgbm_model.txt", "sha256": model_hash},
        "features": {"path": "ml_features.csv", "sha256": feature_hash},
        "locked_threshold_provenance": {
            "policy_report": "ml/source_order_threshold_policy_report.json",
            "selection_status": policy["selection"]["status"],
            "selected_by": "validation labels only",
            "test_labels_used_for_selection": False,
            "threshold": threshold,
            "validation_split": policy["validation_split"],
            "validation_policy": policy["policy"],
            "validation_selected_candidate": validation_evidence,
        },
        "test_partition": {
            "row_position_start_inclusive": start,
            "row_position_end_exclusive": stop,
            "csv_line_start_inclusive": int(test_range["csv_line_start_inclusive"]),
            "csv_line_end_inclusive": int(test_range["csv_line_end_inclusive"]),
            "rows": stop - start,
        },
        "locked_threshold_test_metrics": locked_metrics,
        "historical_baseline_only": {
            "description": "Existing deployed threshold; included only as a historical baseline, not considered for selection or tuning.",
            "threshold_file": "lgbm_threshold.txt",
            "threshold": deployed_threshold,
            "metrics": historical_metrics,
        },
        "production_automation_authorized": False,
        "statement": "This is one untouched test evaluation. Test labels were not used to select or revise the locked threshold, and this evaluation does not authorize production automation.",
    }
    markdown = render_markdown(report)
    return report, markdown


def render_markdown(report: dict[str, Any]) -> str:
    metrics = report["locked_threshold_test_metrics"]
    ci = metrics["wilson_95"]
    gate = metrics["promotion_quality_gate"]
    baseline = report["historical_baseline_only"]
    b = baseline["metrics"]
    validation = report["locked_threshold_provenance"]["validation_selected_candidate"]
    test_range = report["test_partition"]
    outcome = "PASS" if gate["passed"] else "FAIL"
    return f"""# Locked source-order threshold: untouched test evaluation

## Provenance

- Locked threshold: `{report['locked_threshold_provenance']['threshold']:.17g}`, read from `ml/source_order_threshold_policy_report.json`.
- Selection used validation labels only. Validation candidate: {validation['candidate_count']} candidates, {validation['true_positives']} TP, {validation['false_positives']} FP, precision {validation['point_precision']:.4%}, recall {validation['recall']:.4%}, 95% Wilson interval [{validation['wilson_95_lower']:.4%}, {validation['wilson_95_upper']:.4%}].
- Model SHA-256: `{report['model']['sha256']}`
- Feature SHA-256: `{report['features']['sha256']}`
- Test source-row positions: `[{test_range['row_position_start_inclusive']}, {test_range['row_position_end_exclusive']})` ({test_range['rows']:,} rows); CSV lines {test_range['csv_line_start_inclusive']:,}–{test_range['csv_line_end_inclusive']:,} inclusive.

## Locked-threshold test result

- Candidates: {metrics['candidate_count']:,}; TP: {metrics['true_positives']:,}; FP: {metrics['false_positives']:,}
- Precision: {metrics['precision']:.4%}; recall: {metrics['recall']:.4%}; AUPRC: {metrics['auprc']:.6f}
- 95% Wilson precision interval: [{ci['lower']:.4%}, {ci['upper']:.4%}]
- Promotion-quality criteria (at least 25 candidates, precision at least 90%, Wilson lower bound at least 90%): **{outcome}**

## Historical baseline (deployed threshold)

This is a labelled historical comparison only. It was not used to select or revise the locked threshold.

- Deployed threshold: `{baseline['threshold']:.17g}`; candidates {b['candidate_count']:,}; TP {b['true_positives']:,}; FP {b['false_positives']:,}
- Precision {b['precision']:.4%}; recall {b['recall']:.4%}; AUPRC {b['auprc']:.6f}; Wilson interval [{b['wilson_95']['lower']:.4%}, {b['wilson_95']['upper']:.4%}]

This is a single untouched test evaluation. It does not authorize production automation. No alternative thresholds were evaluated or tuned against test labels.
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    root = args.root.resolve()
    json_out = root / "ml/source_order_locked_threshold_test_report.json"
    md_out = root / "ml/source_order_locked_threshold_test_report.md"
    if json_out.exists() or md_out.exists():
        raise FileExistsError("refusing to overwrite an existing locked-threshold report")
    report, markdown = build_reports(root)
    json_out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_out.write_text(markdown, encoding="utf-8")
    print(json.dumps({
        "threshold": report["locked_threshold_provenance"]["threshold"],
        "test_metrics": report["locked_threshold_test_metrics"],
        "reports": [str(json_out), str(md_out)],
    }, indent=2))


if __name__ == "__main__":
    main()
