#!/usr/bin/env python3
"""Development-only reproduction of public IBM AML modeling practices.

Uses existing causal event-time-v3 features. Reads no test rows and never writes
or changes a model, threshold, alert, or release artifact.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import polars as pl
from lightgbm import Booster, LGBMClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml"))

FEATURES = [
    "TxAmount", "Sender_InAmt24h", "Sender_OutAmt24h",
    "Sender_InPeerDegree24h", "Sender_OutPeerDegree24h",
    "Sender_PassRatio24h", "Sender_HoldMins24h",
    "Receiver_InAmt24h", "Receiver_OutAmt24h",
    "Receiver_InPeerDegree24h", "Receiver_OutPeerDegree24h", "Rule_Hit",
]
CAPACITIES_PER_DAY = (50, 250, 1000, 5000)


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def timestamp_boundary(ts: np.ndarray, target: int, lower: int, upper: int) -> int:
    boundaries = np.flatnonzero(ts[1:] != ts[:-1]) + 1
    boundaries = boundaries[(boundaries >= lower) & (boundaries <= upper)]
    if not boundaries.size:
        raise ValueError("no timestamp-group boundary available for internal split")
    return int(boundaries[np.argmin(np.abs(boundaries - target))])


def sample_training_rows(y: np.ndarray, seed: int = 42) -> np.ndarray:
    """Retain every positive and at most 20 negatives per positive."""
    positive = np.flatnonzero(y == 1)
    negative = np.flatnonzero(y == 0)
    if not len(positive):
        raise ValueError("training portion contains no positive rows")
    n_negative = min(len(negative), 20 * len(positive))
    sampled_negative = np.random.default_rng(seed).choice(negative, n_negative, replace=False)
    return np.sort(np.concatenate((positive, sampled_negative)))


def capacity_metrics(scores: np.ndarray, y: np.ndarray, ts: np.ndarray) -> dict[str, object]:
    day = ts // 86400
    unique_days = np.unique(day)
    result: dict[str, object] = {"utc_days": int(len(unique_days)), "daily_capacities": {}}
    total_positive = int(y.sum())
    for capacity in CAPACITIES_PER_DAY:
        selected: list[np.ndarray] = []
        for d in unique_days:
            rows = np.flatnonzero(day == d)
            order = np.argsort(-scores[rows], kind="stable")
            selected.append(rows[order[: min(capacity, len(rows))]])
        chosen = np.concatenate(selected) if selected else np.empty(0, dtype=np.int64)
        tp = int(y[chosen].sum())
        count = len(chosen)
        result["daily_capacities"][str(capacity)] = {
            "budget_per_utc_day": capacity,
            "selected_transactions": count,
            "true_positives": tp,
            "false_positives": count - tp,
            "precision": tp / count if count else 0.0,
            "recall": tp / total_positive if total_positive else 0.0,
            "alerts_per_day_actual_mean": count / len(unique_days) if len(unique_days) else 0.0,
        }
    return result


def fit_candidate(name: str, x: np.ndarray, y: np.ndarray, train_idx: np.ndarray):
    if name == "lightgbm_20to1":
        model = LGBMClassifier(
            objective="binary", n_estimators=500, learning_rate=0.05,
            num_leaves=15, max_depth=4, min_child_samples=100,
            subsample=0.8, subsample_freq=1, colsample_bytree=0.9,
            reg_lambda=10.0, random_state=42, n_jobs=6, verbosity=-1,
        )
    elif name == "random_forest_20to1":
        model = RandomForestClassifier(
            n_estimators=300, max_depth=18, min_samples_leaf=20,
            max_features="sqrt", random_state=42, n_jobs=6,
        )
    elif name == "logistic_regression_20to1":
        model = make_pipeline(
            SimpleImputer(strategy="median"), StandardScaler(),
            LogisticRegression(C=1.0, max_iter=500, solver="lbfgs", random_state=42),
        )
    else:
        raise ValueError(name)
    sampled = sample_training_rows(y[train_idx])
    fit_idx = train_idx[sampled]
    model.fit(x[fit_idx], y[fit_idx])
    return model, len(fit_idx), int(y[fit_idx].sum())


def run() -> dict[str, object]:
    work = ROOT / "event_time_v3"
    feature_path = work / "ml_features.csv"
    manifest_path = work / "split_manifest.json"
    baseline_path = work / "lgbm_model.txt"
    output_dir = work / "public_method_reproduction"
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "comparison_full.json"
    if report_path.exists():
        raise FileExistsError(f"refusing to overwrite {report_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    ranges = manifest["split_ranges"]
    train_end = int(ranges["train"]["event_time_position_end_exclusive"])
    validation_end = int(ranges["validation"]["event_time_position_end_exclusive"])
    columns = ["Timestamp", "Is_Laundering", *FEATURES]
    data = pl.read_csv(
        feature_path, columns=columns, n_rows=validation_end,
        infer_schema_length=10000,
        schema_overrides={"Timestamp": pl.Int64, "Is_Laundering": pl.Int8},
    )
    if data.height != validation_end:
        raise ValueError("feature data ended before validation boundary")
    x = data.select(FEATURES).to_numpy().astype(np.float32, copy=False)
    y = data["Is_Laundering"].to_numpy().astype(np.int8, copy=False)
    ts = data["Timestamp"].to_numpy().astype(np.int64, copy=False)
    del data
    if np.any(ts[1:] < ts[:-1]):
        raise ValueError("feature rows are not event-time ordered")
    internal_end = timestamp_boundary(ts[:train_end], int(train_end * 0.8), 1, train_end - 1)
    candidates = ["lightgbm_20to1", "random_forest_20to1", "logistic_regression_20to1"]
    candidate_results = []
    winner = None
    winner_ap = -1.0
    best_iterations: dict[str, int] = {}

    for name in candidates:
        model, sampled_count, sampled_positive = fit_candidate(
            name, x, y, np.arange(internal_end, dtype=np.int64),
        )
        scores = model.predict_proba(x[internal_end:train_end])[:, 1]
        ap = float(average_precision_score(y[internal_end:train_end], scores))
        best_iterations[name] = int(model.best_iteration_ or model.n_estimators_) if isinstance(model, LGBMClassifier) else 0
        candidate_results.append({
            "name": name,
            "internal_selection_auprc": ap,
            "sampled_fit_rows": sampled_count,
            "sampled_fit_positives": sampled_positive,
            "sampled_negative_to_positive_ratio": (sampled_count - sampled_positive) / sampled_positive,
            "parameters": {
                "random_forest": "300 trees, max_depth=18, min_samples_leaf=20",
                "logistic_regression": "median imputation, standard scaling, C=1.0",
                "lightgbm": "500 estimators, 15 leaves, depth 4, L2=10",
            }[name.split("_20to1")[0]],
        })
        if ap > winner_ap:
            winner, winner_ap = name, ap

    if winner is None:
        raise RuntimeError("no candidate model was fitted")
    validation_y = y[train_end:validation_end]
    validation_ts = ts[train_end:validation_end]

    def summarize(name: str, scores: np.ndarray) -> dict[str, object]:
        return {
            "model": name,
            "validation_auprc": float(average_precision_score(validation_y, scores)),
            "validation_roc_auc": float(roc_auc_score(validation_y, scores)),
            "validation_prevalence": float(validation_y.mean()),
            "capacity_metrics": capacity_metrics(scores, validation_y, validation_ts),
        }

    validation_candidate_results = []
    refit_counts = {}
    for name in candidates:
        refit_model, fit_count, fit_positive = fit_candidate(
            name, x, y, np.arange(train_end, dtype=np.int64),
        )
        scores = refit_model.predict_proba(x[train_end:validation_end])[:, 1]
        validation_candidate_results.append({
            **summarize(name, scores),
            "selected_by_internal_train_split": name == winner,
            "refit_rows": fit_count,
            "refit_positives": fit_positive,
        })
        refit_counts[name] = {"rows": fit_count, "positives": fit_positive}
    baseline = Booster(model_file=str(baseline_path))
    baseline_scores = baseline.predict(x[train_end:validation_end])

    report = {
        "study": "reproduction of transferable public IBM AML methods on UPIShield event-time-v3 features",
        "data_source_reference": "Kaggle IBM AML HI-Small; local event-time-v3 feature table",
        "test_rows_loaded": False,
        "test_labels_used": False,
        "release_artifacts_modified": False,
        "model_threshold_alert_release_files_modified": False,
        "features_added": False,
        "entity_resolution_reproduced": False,
        "entity_resolution_limitation": "HI-Small_accounts.csv is absent locally; Kaggle credentials are absent, so account-to-entity features were not reproduced.",
        "currency_normalization_reproduced": False,
        "currency_normalization_limitation": "event-time-v3 feature rows do not retain receiving currency; the existing event-time split and feature schema were kept fixed.",
        "xgboost_reproduced": False,
        "xgboost_limitation": "XGBoost is not installed; LightGBM is used as the available boosted-tree comparison, alongside the public notebook's Random Forest and Logistic Regression families.",
        "class_sampling": "All positives and a deterministic random sample of at most 20 negatives per positive; sampling only on each fit window.",
        "ranking_evaluation": "Natural-prevalence AUPRC and top transaction scores at fixed daily review capacities; no threshold was tuned.",
        "split_ranges": {
            "internal_fit": [0, internal_end],
            "internal_chronological_selection": [internal_end, train_end],
            "refit": [0, train_end],
            "validation_diagnostic": [train_end, validation_end],
            "test": "not loaded",
        },
        "row_counts": {
            "internal_fit": internal_end,
            "internal_selection": train_end - internal_end,
            "full_train": train_end,
            "validation": validation_end - train_end,
            "validation_positive_count": int(validation_y.sum()),
            "validation_positive_prevalence": float(validation_y.mean()),
            "test_rows_loaded": 0,
        },
        "selection": {
            "selected_model_by_internal_chronological_auprc": winner,
            "internal_selection_auprc": winner_ap,
            "refit_rows": refit_counts[winner]["rows"],
            "refit_positives": refit_counts[winner]["positives"],
            "validation_is_development_only": True,
            "validation_was_examined_in_prior_work": True,
        },
        "candidate_models": candidate_results,
        "validation_comparison": [
            summarize("saved_event_time_v3_baseline", baseline_scores),
            *validation_candidate_results,
        ],
        "input_hashes": {
            "feature_file_sha256": file_hash(feature_path),
            "split_manifest_sha256": file_hash(manifest_path),
            "baseline_model_sha256": file_hash(baseline_path),
        },
        "interpretation": "Public headline results are not directly comparable: their feature set includes account-to-entity aggregation and currency-aware amount normalization; their split, alert unit, and validation history may differ. This is a development comparison on the existing event-time split, not independent confirmation or a release result.",
    }
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    result = run()
    print(json.dumps({
        "report": str((ROOT / "event_time_v3/public_method_reproduction/comparison_full.json")),
        "selected": result["selection"]["selected_model_by_internal_chronological_auprc"],
        "candidates": result["candidate_models"],
        "validation": result["validation_comparison"],
        "test_rows_loaded": result["test_rows_loaded"],
    }, indent=2))
