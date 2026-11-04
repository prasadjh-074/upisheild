#!/usr/bin/env python3
"""Finalize v2 evaluations from the already-saved model; never retrains."""
from __future__ import annotations

import json
from pathlib import Path
import lightgbm as lgb
import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score, precision_score, recall_score

try:
    from train_event_time_v2_lgbm import FEATURES, metrics, sha256, write_exclusive
except ModuleNotFoundError:
    from ml.train_event_time_v2_lgbm import FEATURES, metrics, sha256, write_exclusive

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "event_time_v2"

def main() -> None:
    manifest = json.loads((OUT / "split_manifest.json").read_text())
    model_path, feature_path, mapping_path = OUT / "lgbm_model.txt", OUT / "ml_features.csv", OUT / "ordered_transactions.csv"
    model = lgb.Booster(model_file=str(model_path))
    frame = pl.read_csv(feature_path, infer_schema_length=10_000)
    x = frame.select(FEATURES).to_numpy().astype(np.float32, copy=False)
    y = frame["Is_Laundering"].to_numpy().astype(np.int8, copy=False)
    ts = frame["Timestamp"].to_numpy().astype(np.int64, copy=False)
    mapping = pl.read_csv(mapping_path, columns=["SourceRowPosition"], infer_schema_length=10_000)
    source = mapping["SourceRowPosition"].to_numpy().astype(np.int64, copy=False)
    scores = model.predict(x, num_threads=1)
    threshold = float((OUT / "lgbm_threshold.txt").read_text().strip())
    bounds = {name: (int(v["event_time_position_start_inclusive"]), int(v["event_time_position_end_exclusive"])) for name, v in manifest["split_ranges"].items()}
    model_hash, feature_hash, threshold_hash = sha256(model_path), sha256(feature_path), sha256(OUT / "lgbm_threshold.txt")
    baseline_model, baseline_feature = ROOT / "event_time/lgbm_model.txt", ROOT / "event_time/ml_features.csv"
    baseline = {"available": False}
    if baseline_model.exists() and baseline_feature.exists():
        bmodel = lgb.Booster(model_file=str(baseline_model)); bframe = pl.read_csv(baseline_feature, infer_schema_length=10_000); bx = bframe.select(FEATURES[:12]).to_numpy().astype(np.float32, copy=False); by = bframe["Is_Laundering"].to_numpy().astype(np.int8, copy=False); bscore = bmodel.predict(bx, num_threads=1); baseline = {"available": True, "model_sha256": sha256(baseline_model), "threshold": float((ROOT/"event_time/lgbm_threshold.txt").read_text().strip()), "splits": {name: metrics(by[a:b], bscore[a:b], float((ROOT/"event_time/lgbm_threshold.txt").read_text().strip())) for name,(a,b) in bounds.items()}}
    for name in ("development", "confirmation_holdout"):
        a,b = bounds[name]; doc = {"pipeline": "event_time_v2", "evaluation": name, "rows": b-a, "row_range": [a,b], "timestamp_range": [int(ts[a]), int(ts[b-1])], "model_sha256": model_hash, "features_sha256": feature_hash, "threshold_sha256": threshold_hash, "threshold_frozen_from_validation": True, "test_labels_used_for_selection": False, "metrics": metrics(y[a:b], scores[a:b], threshold), "event_time_v1_baseline": baseline.get("splits", {}).get(name) if baseline.get("available") else None}
        path = OUT / ("development_evaluation.json" if name == "development" else "confirmation_holdout.json")
        if not path.exists(): write_exclusive(path, json.dumps(doc, indent=2)+"\n")
    positions = np.unique(np.r_[np.linspace(0,len(y)-1,128,dtype=np.int64), np.argsort(scores)[-128:]])
    fixture = {"model_sha256": model_hash, "feature_sha256": feature_hash, "absolute_tolerance": 1e-12, "samples": [{"event_time_position": int(i), "source_row_position": int(source[i]), "features": [float(v) for v in x[i]], "python_probability": float(scores[i])} for i in positions]}
    if not (OUT/"parity_fixture.json").exists(): write_exclusive(OUT/"parity_fixture.json", json.dumps(fixture, indent=2)+"\n")
    release = {"release_status": "manual_review_only", "model_sha256": model_hash, "threshold_sha256": threshold_hash, "automated_actions_allowed": False, "reason": "isolated v2 experiment; no promotion from this experiment"}
    if not (OUT/"release_status.json").exists(): write_exclusive(OUT/"release_status.json", json.dumps(release, indent=2)+"\n")
    comparison = {"event_time_v2": {name: metrics(y[a:b], scores[a:b], threshold) for name,(a,b) in bounds.items()}, "event_time_v1": baseline, "threshold_selection": json.loads((OUT/"threshold_policy_report.json").read_text())["selection"]}
    if not (OUT/"comparison_metrics.json").exists(): write_exclusive(OUT/"comparison_metrics.json", json.dumps(comparison, indent=2)+"\n")
    if not (OUT/"README.md").exists(): write_exclusive(OUT/"README.md", "# Event-time v2 experiment\n\nThis isolated 14-feature LightGBM 4.7.0 v4 experiment leaves source-order and event-time v1 artifacts unchanged.\n\n`sender_inbound_lag_seconds` is the current timestamp minus the latest strictly earlier inbound timestamp for the sender; it is `-1` with no prior inbound. `sender_forwarded_amount_fraction_1h` is current amount divided by strictly earlier inbound amount in the preceding 3600 seconds; it is `0` with no prior amount and clipped to `[0,1]`. Equal-timestamp rows use pre-group state and are applied afterward.\n\nCommands: `go run ./cmd/eventtimev2 -mode batch -input HI-Small_Clean.csv -out-dir event_time_v2`; `venv/bin/python ml/train_event_time_v2_lgbm.py`; `venv/bin/python ml/finalize_event_time_v2.py`; `go run ./cmd/eventtimev2 -mode score -out-dir event_time_v2`.\n\nThreshold policy uses validation labels only: at least 50 candidates, 90% point precision, and Wilson lower bound at least 90%. This run used the explicit fallback 1.0 because no threshold qualified. Development and confirmation holdout labels were not used for selection. Release remains `manual_review_only`.\n")
    print(json.dumps({"threshold": threshold, "model_sha256": model_hash, "development": json.loads((OUT/"development_evaluation.json").read_text())["metrics"], "confirmation_holdout": json.loads((OUT/"confirmation_holdout.json").read_text())["metrics"]}, indent=2))

if __name__ == "__main__": main()
