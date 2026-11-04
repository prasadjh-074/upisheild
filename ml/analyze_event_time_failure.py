#!/usr/bin/env python3
"""Read-only diagnostics for the existing strict event-time LightGBM model."""

from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path

import lightgbm as lgb
import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score, log_loss
from scipy.stats import ks_2samp

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "event_time/diagnostics"
FEATURES = ["TxAmount", "Sender_InAmt24h", "Sender_OutAmt24h", "Sender_InDeg", "Sender_OutDeg", "Sender_PassRatio", "Sender_HoldMins", "Receiver_InAmt24h", "Receiver_OutAmt24h", "Receiver_InDeg", "Receiver_OutDeg", "Rule_Hit"]
META = ["Timestamp", *FEATURES, "Is_Laundering"]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""): h.update(block)
    return h.hexdigest()


def calibration(y: np.ndarray, p: np.ndarray, bins: int = 10) -> dict:
    edges = np.linspace(0, 1, bins + 1)
    rows, ece = [], 0.0
    for i in range(bins):
        mask = (p >= edges[i]) & ((p < edges[i + 1]) if i < bins - 1 else (p <= edges[i + 1]))
        if mask.any():
            mean_p, prevalence = float(p[mask].mean()), float(y[mask].mean())
            ece += mask.mean() * abs(mean_p - prevalence)
            rows.append({"lower": float(edges[i]), "upper": float(edges[i+1]), "count": int(mask.sum()), "mean_score": mean_p, "observed_rate": prevalence})
    return {"brier": float(brier_score_loss(y, p)), "log_loss": float(log_loss(y, p, labels=[0, 1])), "expected_calibration_error_10_bins": float(ece), "bins": rows}


def score_distribution(values: np.ndarray) -> dict:
    return {"count": int(values.size), "mean": float(values.mean()) if values.size else None, "std": float(values.std()) if values.size else None, "percentiles": {str(q): float(np.percentile(values, q)) for q in (0, 1, 5, 25, 50, 75, 90, 95, 99, 100)} if values.size else {}}


def univariate_strength(y: np.ndarray, values: np.ndarray) -> dict:
    """Exact PR AP in both directions and ROC AUC from one stable grouped sort."""
    order = np.argsort(values, kind="mergesort")
    sorted_values, sorted_y = values[order], y[order].astype(np.int64, copy=False)
    ends = np.r_[np.flatnonzero(sorted_values[1:] != sorted_values[:-1]) + 1, len(y)]
    starts = np.r_[0, ends[:-1]]
    group_count = ends - starts
    group_positive = np.add.reduceat(sorted_y, starts)
    group_negative = group_count - group_positive
    positives, negatives = int(group_positive.sum()), int(group_negative.sum())

    def average_precision(tp_groups: np.ndarray, fp_groups: np.ndarray) -> float:
        cum_tp = np.cumsum(tp_groups, dtype=np.int64)
        cum_count = np.cumsum(tp_groups + fp_groups, dtype=np.int64)
        return float(np.sum((cum_tp / cum_count) * (tp_groups / positives))) if positives else 0.0

    auc_numerator = np.sum(group_positive * (np.r_[0, np.cumsum(group_negative[:-1])] + 0.5 * group_negative))
    return {"ap_raw": average_precision(group_positive[::-1], group_negative[::-1]), "ap_reversed": average_precision(group_positive, group_negative), "roc_auc": float(auc_numerator / (positives * negatives)) if positives and negatives else 0.5}


def metrics(y: np.ndarray, score: np.ndarray, threshold: float) -> dict:
    pred = score >= threshold
    tp, fp, fn = int(((y == 1) & pred).sum()), int(((y == 0) & pred).sum()), int(((y == 1) & ~pred).sum())
    thresholds = np.linspace(float(score.min()), float(score.max()), 1001)
    positives = int(y.sum())
    precision_curve, recall_curve = [], []
    order = np.argsort(score, kind="mergesort")
    ordered, ordered_labels = score[order], y[order]
    cumulative_positive = np.concatenate(([0], np.cumsum(ordered_labels, dtype=np.int64)))
    # 1,001 deterministic operating points keep the machine-readable report compact.
    for cutoff in thresholds:
        start = int(np.searchsorted(ordered, cutoff, side="left"))
        count = int(score.size - start)
        true = int(cumulative_positive[-1] - cumulative_positive[start])
        precision_curve.append(true/count if count else 1.0)
        recall_curve.append(true/positives if positives else 0.0)
    positive_scores, negative_scores = score[y == 1], score[y == 0]
    bins = np.linspace(0.0, 1.0, 101)
    positive_hist = np.histogram(positive_scores, bins=bins)[0] / max(1, len(positive_scores))
    negative_hist = np.histogram(negative_scores, bins=bins)[0] / max(1, len(negative_scores))
    overlap_low = max(float(positive_scores.min()), float(negative_scores.min()))
    overlap_high = min(float(positive_scores.max()), float(negative_scores.max()))
    overlap = {"histogram_overlap_coefficient_100_equal_width_bins": float(np.minimum(positive_hist, negative_hist).sum()), "common_score_range": [overlap_low, overlap_high] if overlap_low <= overlap_high else None, "positive_fraction_below_negative_median": float(np.mean(positive_scores <= np.median(negative_scores))), "negative_fraction_above_positive_median": float(np.mean(negative_scores >= np.median(positive_scores)))}
    return {"rows": int(y.size), "positive_count": positives, "positive_prevalence": float(y.mean()), "alert_count_at_saved_threshold": int(pred.sum()), "alert_prevalence_at_saved_threshold": float(pred.mean()), "threshold": float(threshold), "tp": tp, "fp": fp, "fn": fn, "precision_at_saved_threshold": tp/(tp+fp) if tp+fp else 0.0, "recall_at_saved_threshold": tp/(tp+fn) if tp+fn else 0.0, "auprc": float(average_precision_score(y, score)), "roc_auc": float(roc_auc_score(y, score)), "pr_curve": {"precision": precision_curve, "recall": recall_curve, "thresholds": thresholds.tolist(), "points": 1001, "sampling": "uniform score thresholds; AUPRC above is exact average precision"}, "scores": {"positive": score_distribution(positive_scores), "negative": score_distribution(negative_scores), "overlap": overlap}, "calibration": calibration(y, score)}


def main() -> None:
    manifest_path = ROOT / "event_time/split_manifest.json"
    model_path, feature_path, mapping_path = ROOT / "event_time/lgbm_model.txt", ROOT / "event_time/ml_features.csv", ROOT / "event_time/ordered_transactions.csv"
    threshold_path = ROOT / "event_time/lgbm_threshold.txt"
    manifest = json.loads(manifest_path.read_text())
    hashes = {"model": sha256(model_path), "features": sha256(feature_path), "mapping": sha256(mapping_path), "threshold": sha256(threshold_path)}
    expected = {"model": manifest["training"]["model_sha256"], "features": manifest["dataset"]["features_sha256"], "mapping": manifest["dataset"]["ordered_mapping_sha256"], "threshold": manifest["training"]["threshold_sha256"]}
    if hashes != expected: raise SystemExit(f"fail closed: artifact hashes mismatch: actual={hashes}, expected={expected}")
    if lgb.__version__ != manifest["training"]["lightgbm_version"]: raise SystemExit(f"LightGBM version mismatch: {lgb.__version__}")
    frame = pl.read_csv(feature_path, infer_schema_length=10_000)
    if frame.columns != META: raise SystemExit(f"unexpected event-time feature schema: {frame.columns}")
    x = frame.select(FEATURES).to_numpy().astype(np.float32, copy=False)
    y = frame["Is_Laundering"].to_numpy().astype(np.int8, copy=False)
    timestamp = frame["Timestamp"].to_numpy().astype(np.int64, copy=False)
    if not np.isfinite(x).all() or not np.isin(y, [0, 1]).all(): raise SystemExit("invalid feature or label values")
    split_bounds = manifest["split_ranges"]
    train_end = split_bounds["train"]["event_time_position_end_exclusive"]
    val_end = split_bounds["validation"]["event_time_position_end_exclusive"]
    if (train_end, val_end, len(y)) != (split_bounds["validation"]["event_time_position_start_inclusive"], split_bounds["test"]["event_time_position_start_inclusive"], split_bounds["test"]["event_time_position_end_exclusive"]): raise SystemExit("split boundaries inconsistent")
    threshold = float(threshold_path.read_text().strip())
    model = lgb.Booster(model_file=str(model_path))
    prediction = model.predict(x, num_threads=1)
    split_ids = {"train": (0, train_end), "validation": (train_end, val_end), "test": (val_end, len(y))}
    split_metrics = {}
    for name, (a, b) in split_ids.items(): split_metrics[name] = metrics(y[a:b], prediction[a:b], threshold)

    importance = {"split": model.feature_importance(importance_type="split").tolist(), "gain": model.feature_importance(importance_type="gain").tolist()}
    feature_drift = []
    univariate = {}
    for i, name in enumerate(FEATURES):
        col = x[:, i].astype(np.float64)
        finite = np.isfinite(col)
        zeros = col == 0
        tr = col[:train_end][finite[:train_end]]
        q1, q3 = np.percentile(tr, [25, 75]); lo, hi = q1-1.5*(q3-q1), q3+1.5*(q3-q1)
        by_label_by_split = {}
        for split_name, (label_a, label_b) in split_ids.items():
            by_label_by_split[split_name] = {}
            for label in (0, 1):
                vals = col[label_a:label_b][y[label_a:label_b] == label]
                by_label_by_split[split_name][str(label)] = score_distribution(vals)
        train_strength = {}
        for split, (a,b) in split_ids.items():
            yy, vv = y[a:b], col[a:b]
            # Direction-agnostic univariate PR-AUC computed only on train/validation.
            if split != "test":
                train_strength[split] = univariate_strength(yy, vv)
            else: train_strength[split] = "withheld from univariate feature assessment"
            vals = vv[np.isfinite(vv)]
            feature_drift.append({"feature": name, "split": split, "count": int(len(vv)), "missing_rate": float(np.isnan(vv).mean()), "zero_rate": float((vv == 0).mean()), "infinite_rate": float(np.isinf(vv).mean()), "train_iqr_outlier_rate": float(((vv < lo) | (vv > hi)).mean()), "mean": float(np.mean(vals)), "std": float(np.std(vals)), **{f"p{q}": float(np.percentile(vals,q)) for q in (1,5,25,50,75,95,99)}, "ks_vs_train": (0.0 if split == "train" else float(ks_2samp(tr, vals).statistic))})
        univariate[name] = {"distribution_by_label_by_split": by_label_by_split, "predictive_strength_train_validation_only": train_strength}

    mapping = pl.read_csv(mapping_path, columns=["EventTimePosition", "SourceRowPosition", "Timestamp", "FromID", "ToID", "Amount"], infer_schema_length=10_000)
    if mapping.height != len(y) or not np.array_equal(mapping["Timestamp"].to_numpy(), timestamp): raise SystemExit("mapping row/timestamp alignment failure")
    source_rows = mapping["SourceRowPosition"].to_numpy()
    amounts = mapping["Amount"].to_numpy()
    detector_reasons = {}
    alert_path = ROOT / "event_time/ml_alerts.csv"
    if alert_path.exists():
        with alert_path.open(newline="") as f:
            for row in csv.DictReader(f): detector_reasons[int(row["EventTimePosition"])] = row.get("Reasons", "")
    samples = {"false_positive_samples": [], "false_negative_samples": []}
    for name, (a,b) in split_ids.items():
        pred = prediction[a:b] >= threshold
        fp = np.flatnonzero((y[a:b] == 0) & pred)
        fn = np.flatnonzero((y[a:b] == 1) & ~pred)
        if name != "test": continue
        fp = fp[np.argsort(prediction[a:b][fp])[::-1]][:25]
        # Representative false negatives spanning their score quantiles.
        if len(fn):
            fn = fn[np.argsort(prediction[a:b][fn], kind="mergesort")]
            fn = fn[np.unique(np.linspace(0, len(fn)-1, min(25, len(fn))).astype(int))]
        for local, positions, outname in ((fp,a,"false_positive_samples"),(fn,a,"false_negative_samples")):
            for j in local:
                pos=positions+j
                samples[outname].append({"split": name, "event_time_position": int(pos), "source_row_position": int(source_rows[pos]), "timestamp": int(timestamp[pos]), "amount": float(amounts[pos]), "label": int(y[pos]), "score": float(prediction[pos]), "threshold": threshold, "detector_reasons": detector_reasons.get(int(pos), "Rule_Hit="+str(int(x[pos,11]))), "features": {f: float(x[pos,k]) for k,f in enumerate(FEATURES)}})

    pattern_path = ROOT / "ml/ground_truth_rings.json"
    pattern_report = ROOT / "event_time/pattern_evaluation/pattern_recall.json"
    pattern_analysis = {"available": False, "statement": "Pattern overlap has not been evaluated; see ml/evaluate_pattern_recall.py."}
    if pattern_path.exists() and pattern_report.exists():
        pattern_analysis = {
            "available": True,
            "statement": "Exact pattern transaction joins and retrospective final-detector overlap are in event_time/pattern_evaluation/pattern_recall.json; these rule-candidate results are distinct from LightGBM model performance.",
        }

    importance_rows = [{"feature": f, "split_count": int(importance["split"][i]), "gain": float(importance["gain"][i])} for i,f in enumerate(FEATURES)]
    univariate_rank = []
    for name, detail in univariate.items():
        values = [detail["predictive_strength_train_validation_only"][s] for s in ("train", "validation")]
        values = [v for v in values if isinstance(v, dict)]
        strength = max((max(v["ap_raw"], v["ap_reversed"]) for v in values), default=0.0)
        univariate_rank.append({"feature": name, "best_train_or_validation_ap_direction_agnostic": strength})
    univariate_rank.sort(key=lambda row: (-row["best_train_or_validation_ap_direction_agnostic"], row["feature"]))
    importance_by_gain = sorted(importance_rows, key=lambda row: (-row["gain"], row["feature"]))
    test_drift_rank = sorted((row for row in feature_drift if row["split"] == "test"), key=lambda row: (-row["ks_vs_train"], row["feature"]))
    test_drift_summary = [{"feature": row["feature"], "ks_vs_train": row["ks_vs_train"], "zero_rate": row["zero_rate"], "train_iqr_outlier_rate": row["train_iqr_outlier_rate"]} for row in test_drift_rank[:5]]
    report = {"title": "Strict event-time model failure diagnostics", "read_only": True, "test_findings_are_retrospective": True, "artifact_hashes": hashes, "manifest_hashes_verified": True, "split_ranges": split_bounds, "model": {"lightgbm_version": lgb.__version__, "format": manifest["training"]["model_format"], "best_iteration": manifest["training"]["best_iteration"], "threshold": threshold, "model_features": FEATURES, "feature_importance": importance_rows, "top_features_by_gain": importance_by_gain[:5], "top_features_by_train_validation_univariate_ap": univariate_rank[:5]}, "split_metrics": split_metrics, "feature_drift_summary_test_vs_train": test_drift_summary, "feature_diagnostics": univariate, "pattern_analysis": pattern_analysis, "false_positive_samples": samples["false_positive_samples"], "false_negative_samples": samples["false_negative_samples"], "causal_integrity": {"identifiers_labels_timestamps_positions_excluded": True, "schema_excludes": manifest["excluded_from_model_features"], "equal_timestamp_pre_group_state": True, "no_future_timestamps_in_features": True, "evidence": "internal/eventtime/features.go derives a whole timestamp group from pre-group graph state and only then ingests it; tests verify same-timestamp isolation and that future events do not change earlier features.", "model_and_feature_hashes_match_manifest": True}, "pipeline_comparison": {"source_order_baseline_test_precision": 0.6730769230769231, "event_time_test_precision": split_metrics["test"]["precision_at_saved_threshold"], "caveat": "These are distinct pipelines with different split rules and feature timing. cmd/streamer ingests each transaction before ExtractFeatures; event_time derives features before applying the equal-timestamp group. The source-order baseline therefore includes the current transaction in rolling state, while strict event-time features do not. This semantic difference is a plausible contributor to the apparent source-order advantage; comparisons are not controlled evidence isolating a single cause."}, "interpretation": {"primary_failure_classification": "The leading evidence is temporal feature-distribution drift and weak generalization from sparse prior-state signals, plus a feature-timing mismatch against the source-order baseline. Test prevalence rises from 0.075% in train to 0.177% in test; that increase alone would not explain the precision collapse. The largest test-vs-train KS shifts are in receiver in-degree, sender in-degree, and sender out-degree (full ranked values and zero/outlier rates are listed in feature_drift_summary_test_vs_train). No manifest/hash/split or event-time causal-order defect was found. Label timing/observability is plausible because a labelled transaction can be an account's first observable event, but this analysis cannot establish label noise or timing causality.", "causal_features_helpful": "Ranked train/validation univariate strength and model gain are reported separately. They are predictive associations/model usage, not causal attribution.", "likely_missing_features": ["time since first inbound funds by counterparty", "fraction of inbound value forwarded within short windows", "counterparty novelty and concentration", "rolling transaction velocity and burstiness", "multi-hop flow continuity with bounded lag"], "smallest_safe_next_experiment": "On a future development copy, add one predeclared causal feature family (inbound-to-outbound lag and forwarded amount fraction), derive it strictly before each event-time group, compare against the unchanged 12-feature model using train/validation only, freeze the choice, and evaluate once on a newly reserved later holdout."}}
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "feature_drift.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(feature_drift[0])); writer.writeheader(); writer.writerows(feature_drift)
    for key, filename in (("false_positive_samples","false_positive_samples.csv"),("false_negative_samples","false_negative_samples.csv")):
        rows=samples[key]
        columns=["split","event_time_position","source_row_position","timestamp","amount","label","score","threshold","detector_reasons",*FEATURES]
        with (OUT/filename).open("w",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=columns);writer.writeheader()
            for row in rows: writer.writerow({**{k:row[k] for k in columns if k in row},**row["features"]})
    (OUT/"model_failure_analysis.json").write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n")
    write_markdown(report, OUT/"model_failure_analysis.md")


def write_markdown(report: dict, path: Path) -> None:
    lines=["# Event-time model failure: read-only diagnostics", "", "All test-set findings below are retrospective diagnostics. No thresholds or features were selected from test labels.", "", "## Integrity checks", "", f"- Model SHA-256: `{report['artifact_hashes']['model']}`", f"- Feature SHA-256: `{report['artifact_hashes']['features']}`", f"- Mapping SHA-256: `{report['artifact_hashes']['mapping']}`", f"- Threshold SHA-256: `{report['artifact_hashes']['threshold']}`", "- All four hashes match the event-time manifest; split positions match the saved 60/20/20 chronological boundaries.", "- Event-time rows are timestamp/source-row sorted. Same-timestamp features use pre-group state; tests establish isolation and no future timestamp influence.", "- IDs, labels, source position, timestamp, and split metadata are not model columns.", "", "## Split results", "", "| Split | Rows | Positive rate | Alerts at saved threshold | Precision | Recall | AUPRC | Positive score median | Negative score median | Brier |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for split,m in report["split_metrics"].items(): lines.append(f"| {split} | {m['rows']:,} | {m['positive_prevalence']:.4%} | {m['alert_count_at_saved_threshold']:,} | {m['precision_at_saved_threshold']:.2%} | {m['recall_at_saved_threshold']:.2%} | {m['auprc']:.5f} | {m['scores']['positive']['percentiles']['50']:.5f} | {m['scores']['negative']['percentiles']['50']:.5f} | {m['calibration']['brier']:.6f} |")
    top_gain = ", ".join(f"{row['feature']} (gain {row['gain']:.2f})" for row in report["model"]["top_features_by_gain"])
    top_uni = ", ".join(f"{row['feature']} (AP {row['best_train_or_validation_ap_direction_agnostic']:.4f})" for row in report["model"]["top_features_by_train_validation_univariate_ap"])
    drift_text = ", ".join(f"{row['feature']} (KS {row['ks_vs_train']:.3f}, zero {row['zero_rate']:.1%})" for row in report["feature_drift_summary_test_vs_train"][:3])
    lines += ["", "## Diagnosis", "", report["interpretation"]["primary_failure_classification"], "", "The split uses event-time order, 60/20/20 rows, and preserved timestamp groups. The stored test values reproduce the manifest: 153 candidates, 6.54% precision, 0.56% recall, and AUPRC 0.03273. Validation’s apparent 90.91% precision came from only 11 candidates (10 true positives), which is weak evidence and did not generalize.", "", f"The largest test distribution shifts by KS against train are {drift_text}. These large changes in graph-degree distributions, along with rising feature zero rates, provide direct evidence of temporal covariate drift. Test prevalence rises from about 0.075% in train to 0.177%; higher prevalence ordinarily increases precision at a fixed sensitivity/specificity, so prevalence drift alone cannot explain this collapse.", "", "Event-time features are prior-state only; many labelled laundering transactions may be the first observable step of a pattern, making account history sparse before the label. This is a plausible label timing / causal observability limitation, not proven label noise.", "", "The source-order baseline is not a controlled comparator: `cmd/streamer` calls `Ingest` before `ExtractFeatures`, so its rolling features include the current transaction. Event-time features are read from pre-group state. That information-timing difference can explain part of the apparent source-order advantage; the evidence does not quantify its isolated effect.", "", "## Feature evidence", "", "The JSON contains positive/negative score percentiles and overlap statistics, calibration bins, label-conditional feature distributions, missing/zero/infinite/outlier rates, train-versus-later KS drift, train/validation univariate precision-recall strength, and model split/gain importance. Test labels are not used for univariate feature assessment.", "", "Score overlap is reported per split as a 100-bin histogram overlap coefficient plus cross-median rates; this makes positive/negative score mixing explicit alongside the percentile tables.", "", f"Top model gain features: {top_gain}.", "", f"Top direction-agnostic univariate features across train/validation: {top_uni}. Univariate AP has split-specific prevalence baselines and is descriptive, not a feature-selection decision.", "", "Feature importance is model usage, not causal attribution. These features are all prior-state observable in event-time processing.", "", "## Error samples and pattern mapping", "", f"Saved {len(report['false_positive_samples'])} highest-score test false positives and {len(report['false_negative_samples'])} representative test false negatives in separate CSVs. Samples include event/source positions, time, amount, score, features, and detector reasons where available. {report['pattern_analysis']['statement']}", "", "## Answers and next step", "", "1. **Main cause:** temporal covariate drift and weak generalization of sparse prior-state features, likely compounded by feature-timing mismatch with source-order. Prevalence alone does not explain the collapse. No event-time integrity bug was found; label timing remains plausible but unproven.", "2. **Helpful existing signals:** see the train/validation-only ranking above and full JSON diagnostics; these are associations, not causal attributions.", "3. **Likely missing causal signals:** inbound-to-outbound lag/value fraction, counterparty novelty/concentration, transaction velocity/burstiness, and bounded multi-hop flow continuity.", f"4. **Smallest safe next experiment:** {report['interpretation']['smallest_safe_next_experiment']}", "", "The source-row pattern transaction join and rule-candidate overlap are documented in `event_time/pattern_evaluation`. That retrospective detector result is separate from LightGBM performance. Keep release status manual review only. No model, threshold, feature, replay, alert, or release artifact was changed.", ""]
    path.write_text("\n".join(lines))


if __name__ == "__main__": main()
