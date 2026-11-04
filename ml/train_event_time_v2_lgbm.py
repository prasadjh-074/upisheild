#!/usr/bin/env python3
"""Train the isolated event-time v2 two-feature experiment once."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import lightgbm as lgb
import numpy as np
import polars as pl
from lightgbm import LGBMClassifier
from sklearn.metrics import average_precision_score, precision_score, recall_score

try:
    from threshold_policy import ThresholdPolicySettings, select_validation_threshold, wilson_interval
except ModuleNotFoundError:  # package execution
    from ml.threshold_policy import ThresholdPolicySettings, select_validation_threshold, wilson_interval

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "event_time_v2"
FEATURES = [
    "TxAmount", "Sender_InAmt24h", "Sender_OutAmt24h", "Sender_InDeg", "Sender_OutDeg",
    "Sender_PassRatio", "Sender_HoldMins", "Receiver_InAmt24h", "Receiver_OutAmt24h",
    "Receiver_InDeg", "Receiver_OutDeg", "Rule_Hit", "sender_inbound_lag_seconds",
    "sender_forwarded_amount_fraction_1h",
]
ALL_COLUMNS = ["Timestamp", *FEATURES, "Is_Laundering"]

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""): h.update(block)
    return h.hexdigest()

def nearest_boundary(timestamps: np.ndarray, target: int, lower: int, upper: int) -> int:
    cuts = np.flatnonzero(timestamps[1:] != timestamps[:-1]) + 1
    cuts = cuts[(cuts >= lower) & (cuts <= upper)]
    if not len(cuts): raise ValueError("cannot preserve timestamp groups at split boundary")
    return int(cuts[np.argmin(np.abs(cuts - target))])

def metrics(y: np.ndarray, scores: np.ndarray, threshold: float) -> dict:
    pred = scores >= threshold
    candidates = int(pred.sum()); tp = int(((pred) & (y == 1)).sum()); fp = candidates - tp
    lower, upper = wilson_interval(tp, candidates)
    return {"rows": int(len(y)), "positive_count": int(y.sum()), "positive_prevalence": float(y.mean()), "threshold": float(threshold), "candidate_count": candidates, "true_positives": tp, "false_positives": fp, "false_negatives": int((~pred & (y == 1)).sum()), "precision": float(precision_score(y, pred, zero_division=0)), "recall": float(recall_score(y, pred, zero_division=0)), "auprc": float(average_precision_score(y, scores)), "precision_95_ci_wilson": {"lower": lower, "upper": upper}}

def write_exclusive(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f: f.write(text)

def baseline_metrics(split_bounds: dict[str, tuple[int, int]], threshold: float, timestamps: np.ndarray) -> dict:
    model_path, feature_path = ROOT / "event_time/lgbm_model.txt", ROOT / "event_time/ml_features.csv"
    if not model_path.exists() or not feature_path.exists(): return {"available": False}
    baseline = lgb.Booster(model_file=str(model_path))
    frame = pl.read_csv(feature_path, infer_schema_length=10_000)
    x = frame.select(FEATURES[:12]).to_numpy().astype(np.float32, copy=False)
    y = frame["Is_Laundering"].to_numpy().astype(np.int8, copy=False)
    ts = frame["Timestamp"].to_numpy().astype(np.int64, copy=False)
    if len(ts) != len(timestamps) or not np.array_equal(ts, timestamps): return {"available": False, "reason": "v1 timestamps differ"}
    scores = baseline.predict(x, num_threads=1)
    return {"available": True, "model_sha256": sha256(model_path), "threshold": threshold, "splits": {name: metrics(y[a:b], scores[a:b], threshold) for name, (a,b) in split_bounds.items()}}

def main() -> None:
    if lgb.__version__ != "4.7.0": raise RuntimeError(f"requires LightGBM 4.7.0, found {lgb.__version__}")
    paths = {"features": OUT / "ml_features.csv", "mapping": OUT / "ordered_transactions.csv", "model": OUT / "lgbm_model.txt", "threshold": OUT / "lgbm_threshold.txt", "manifest": OUT / "split_manifest.json", "policy": OUT / "threshold_policy_report.json", "development": OUT / "development_evaluation.json", "confirmation": OUT / "confirmation_holdout.json", "parity": OUT / "parity_fixture.json", "release": OUT / "release_status.json"}
    existing = [str(p) for p in paths.values() if p.exists() and p.name not in {"ml_features.csv", "ordered_transactions.csv"}]
    if existing: raise FileExistsError("refusing to overwrite v2 artifacts: " + ", ".join(existing))
    frame = pl.read_csv(paths["features"], infer_schema_length=10_000)
    if frame.columns != ALL_COLUMNS: raise ValueError(f"unexpected v2 schema: {frame.columns}")
    ts = frame["Timestamp"].to_numpy().astype(np.int64, copy=False); y = frame["Is_Laundering"].to_numpy().astype(np.int8, copy=False); x = frame.select(FEATURES).to_numpy().astype(np.float32, copy=False)
    if not np.isfinite(x).all() or not np.isin(y, [0,1]).all(): raise ValueError("invalid v2 feature or label values")
    n = len(y); b60 = nearest_boundary(ts, int(n*.60), 1, n-3); b80 = nearest_boundary(ts, int(n*.80), b60+1, n-2); b90 = nearest_boundary(ts, int(n*.90), b80+1, n-1)
    splits = {"train": (0,b60), "validation": (b60,b80), "development": (b80,b90), "confirmation_holdout": (b90,n)}
    for name, (a,b) in splits.items():
        if len(np.unique(y[a:b])) != 2: raise ValueError(f"{name} lacks both labels")
    model = LGBMClassifier(objective="binary", n_estimators=1000, learning_rate=0.05, num_leaves=15, max_depth=4, min_child_samples=300, subsample=0.8, subsample_freq=1, colsample_bytree=0.9, reg_lambda=10.0, min_split_gain=0.01, random_state=42, n_jobs=-1, verbosity=-1)
    model.fit(x[:b60], y[:b60], eval_set=[(x[b60:b80], y[b60:b80])], eval_names=["validation"], eval_metric="average_precision", callbacks=[lgb.early_stopping(50, first_metric_only=True), lgb.log_evaluation(100)])
    best = model.best_iteration_ or model.n_estimators_; scores = model.predict_proba(x, num_iteration=best)[:,1]
    policy = ThresholdPolicySettings(); selection = select_validation_threshold(y[b60:b80], scores[b60:b80], policy); threshold = selection.selected_threshold
    split_metrics = {name: metrics(y[a:b], scores[a:b], threshold) for name,(a,b) in splits.items()}
    model.booster_.save_model(str(paths["model"]), num_iteration=best); model_text = paths["model"].read_text(); model_format = next(line.split("=",1)[1] for line in model_text.splitlines() if line.startswith("version="));
    if model_format != "v4": raise RuntimeError(f"expected v4 model, got {model_format}")
    write_exclusive(paths["threshold"], f"{threshold:.17g}\n")
    model_hash, threshold_hash, feature_hash, mapping_hash = sha256(paths["model"]), sha256(paths["threshold"]), sha256(paths["features"]), sha256(paths["mapping"])
    candidate_report = {"generated_utc": datetime.now(timezone.utc).isoformat(), "pipeline": "event_time_v2", "model": {"path": str(paths["model"]), "sha256": model_hash, "lightgbm_version": lgb.__version__, "format": model_format, "best_iteration": best}, "features": {"path": str(paths["features"]), "sha256": feature_hash, "rows": n, "model_features": FEATURES, "excluded_from_model_features": ["Timestamp", "Is_Laundering", "SourceRowPosition", "EventTimePosition", "split_metadata"]}, "validation_split": {"start": b60, "end": b80, "timestamp_start": int(ts[b60]), "timestamp_end": int(ts[b80-1])}, "policy": {"target_point_precision": .90, "minimum_validation_candidates": policy.minimum_validation_candidates, "minimum_wilson_95_lower_bound": policy.minimum_wilson_lower_bound, "selection_labels": "validation only", "selection_objective": "highest validation recall", "safe_fallback_threshold": 1.0}, "candidate_thresholds": selection.candidates, "selection": {"status": "succeeded" if selection.selection_succeeded else "failed", "selection_succeeded": selection.selection_succeeded, "selected_threshold": threshold if selection.selection_succeeded else None, "fallback_used": not selection.selection_succeeded, "fallback_threshold": 1.0 if not selection.selection_succeeded else None, "outcome": "qualified validation threshold" if selection.selection_succeeded else "no threshold qualified; explicit safe fallback 1.0 retained for manual review only"}, "test_labels_used_for_selection": False}
    write_exclusive(paths["policy"], json.dumps(candidate_report, indent=2)+"\n")
    split_doc = {name: {"event_time_position_start_inclusive": a, "event_time_position_end_exclusive": b, "rows": b-a, "timestamp_start_inclusive": int(ts[a]), "timestamp_end_inclusive": int(ts[b-1]), "positive_count": int(y[a:b].sum()), "positive_prevalence": float(y[a:b].mean())} for name,(a,b) in splits.items()}
    source = ROOT / "HI-Small_Clean.csv"; source_hash = sha256(source); manifest = {"generated_utc": datetime.now(timezone.utc).isoformat(), "pipeline": "event_time_v2", "source_transactions_sha256": source_hash, "ordered_mapping_sha256": mapping_hash, "features_sha256": feature_hash, "model_sha256": model_hash, "threshold_sha256": threshold_hash, "rows": n, "split_method": "60/20/10/10 chronological timestamp groups", "split_ranges": split_doc, "model_features": FEATURES, "excluded_from_model_features": ["Timestamp", "Is_Laundering", "SourceRowPosition", "EventTimePosition", "split_metadata"], "causal_features": {"sender_inbound_lag_seconds": {"definition": "current timestamp minus most recent strictly earlier inbound timestamp for sender", "no_prior_value": -1, "same_timestamp_isolation": True}, "sender_forwarded_amount_fraction_1h": {"definition": "current outgoing amount divided by sender inbound amount from strictly earlier transactions in preceding 3600 seconds", "no_prior_amount_value": 0.0, "clip_min": 0.0, "clip_max": 1.0, "same_timestamp_isolation": True}}, "training": {"lightgbm_version": lgb.__version__, "model_format": model_format, "best_iteration": best, "parameters_inherited_from_event_time_v1": True, "threshold": threshold, "threshold_selection_succeeded": selection.selection_succeeded, "validation_metrics": split_metrics["validation"], "development_metrics": split_metrics["development"], "confirmation_holdout_metrics": split_metrics["confirmation_holdout"]}}
    write_exclusive(paths["manifest"], json.dumps(manifest, indent=2)+"\n")
    baseline_threshold = float((ROOT/"event_time/lgbm_threshold.txt").read_text().strip()); baseline = baseline_metrics(splits, baseline_threshold, ts)
    for name, filename, path_key in (("development", "development_evaluation.json", "development"), ("confirmation_holdout", "confirmation_holdout.json", "confirmation")):
        a,b = splits[name]; doc = {"pipeline": "event_time_v2", "evaluation": name, "rows": b-a, "row_range": [a,b], "timestamp_range": [int(ts[a]),int(ts[b-1])], "model_sha256": model_hash, "features_sha256": feature_hash, "threshold_sha256": threshold_hash, "threshold_frozen_from_validation": True, "test_labels_used_for_selection": False, "metrics": split_metrics[name], "event_time_v1_baseline": baseline.get("splits",{}).get(name, None) if baseline.get("available") else None}
        write_exclusive(paths[path_key], json.dumps(doc, indent=2)+"\n")
    sample_positions = np.unique(np.r_[np.linspace(0,n-1,128,dtype=np.int64), np.argsort(scores)[-128:]])
    fixture = {"model_sha256": model_hash, "feature_sha256": feature_hash, "absolute_tolerance": 1e-12, "samples": [{"event_time_position": int(i), "source_row_position": int(i), "features": [float(v) for v in x[i]], "python_probability": float(scores[i])} for i in sample_positions]}
    write_exclusive(paths["parity"], json.dumps(fixture, indent=2)+"\n")
    release = {"release_status": "manual_review_only", "model_sha256": model_hash, "threshold_sha256": threshold_hash, "automated_actions_allowed": False, "reason": "isolated v2 experiment; no promotion from this experiment"}
    write_exclusive(paths["release"], json.dumps(release, indent=2)+"\n")
    comparison = {"event_time_v2": split_metrics, "event_time_v1": baseline, "threshold_selection": {"succeeded": selection.selection_succeeded, "threshold": threshold}}
    write_exclusive(OUT/"comparison_metrics.json", json.dumps(comparison, indent=2)+"\n")
    write_exclusive(OUT/"README.md", "# Event-time v2 experiment\n\nThis is an isolated 14-feature LightGBM 4.7.0 v4 experiment. It does not modify event-time v1 or source-order artifacts.\n\n## Causal features\n\n`sender_inbound_lag_seconds` is the current timestamp minus the sender's latest strictly earlier inbound timestamp; it is `-1` when none exists. `sender_forwarded_amount_fraction_1h` is current outgoing amount divided by inbound amount received by the sender in the preceding 3600 seconds, considering strictly earlier transactions only. It is `0` with no earlier inbound amount and clipped to `[0,1]`. Equal-timestamp rows are derived from pre-group state and applied afterward.\n\n## Commands\n\n`go run ./cmd/eventtimev2 -mode batch -input HI-Small_Clean.csv -out-dir event_time_v2`\n\n`venv/bin/python ml/train_event_time_v2_lgbm.py`\n\n`go run ./cmd/eventtimev2 -mode score -out-dir event_time_v2`\n\nThreshold selection uses validation labels only, with at least 50 candidates, 90% point precision, and a two-sided 95% Wilson lower bound of 90%; it uses explicit fallback 1.0 when no threshold qualifies. Development and confirmation holdout labels are never used for selection. Release remains `manual_review_only`.\n\nThe replay is timestamp ascending with source-row tie-breaking. The experiment does not establish strict live event-time behavior under late arrivals.\n")
    print(json.dumps({"rows": n, "best_iteration": best, "threshold": threshold, "selection_succeeded": selection.selection_succeeded, "metrics": split_metrics}, indent=2))

if __name__ == "__main__": main()
