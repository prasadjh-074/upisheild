#!/usr/bin/env python3
"""Compare label-free connected-case time buckets on validation only.

Candidate masks, ranking scores, case membership, and daily-budget selections
are frozen before validation labels or pattern labels are opened.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
sys.path.insert(0, str(STUDY))
import analyze as core  # noqa: E402

ROOT = core.ROOT
BUDGETS = core.BUDGETS
GROUPINGS = {
    "current_24h_connected": 86_400,
    "6h_time_buckets": 21_600,
    "1h_time_buckets": 3_600,
    "15m_time_buckets": 900,
}


@dataclass(frozen=True)
class FrozenPolicy:
    selections: dict[int, list[list[core.ReviewCase]]]
    eligible_cases_by_day: tuple[int, ...]
    pool_diagnostics: dict[str, float | int]


class DisjointSet:
    def __init__(self, size: int) -> None:
        self.parent = list(range(size))
        self.rank = bytearray(size)

    def find(self, value: int) -> int:
        root = value
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[value] != value:
            following = self.parent[value]
            self.parent[value] = root
            value = following
        return root

    def union(self, left: int, right: int) -> None:
        a, b = self.find(left), self.find(right)
        if a == b:
            return
        if self.rank[a] < self.rank[b]:
            a, b = b, a
        self.parent[b] = a
        if self.rank[a] == self.rank[b]:
            self.rank[a] += 1


def build_bucket_cases(
    positions: np.ndarray,
    timestamps: np.ndarray,
    source: np.ndarray,
    senders: np.ndarray,
    receivers: np.ndarray,
    scores: np.ndarray,
    bucket_seconds: int,
) -> list[core.ReviewCase]:
    """Transitive same-role endpoint components confined to UTC time buckets."""
    if bucket_seconds <= 0 or 86_400 % bucket_seconds != 0:
        raise ValueError("bucket length must be a positive divisor of one UTC day")
    if positions.size == 0:
        return []
    dsu = DisjointSet(int(positions.size))
    last_sender: dict[tuple[int, int], int] = {}
    last_receiver: dict[tuple[int, int], int] = {}
    for local, pos in enumerate(positions):
        bucket = int(timestamps[pos]) // bucket_seconds
        sender, receiver = int(senders[pos]), int(receivers[pos])
        key = (bucket, sender)
        prior = last_sender.get(key)
        if prior is not None:
            dsu.union(local, prior)
        last_sender[key] = local
        key = (bucket, receiver)
        prior = last_receiver.get(key)
        if prior is not None:
            dsu.union(local, prior)
        last_receiver[key] = local

    groups: dict[int, list[int]] = {}
    for local, position in enumerate(positions):
        groups.setdefault(dsu.find(local), []).append(int(position))
    cases: list[core.ReviewCase] = []
    for members in groups.values():
        member_array = np.asarray(members, dtype=np.int64)
        earliest = int(timestamps[member_array].min())
        earliest_rows = member_array[timestamps[member_array] == earliest]
        cases.append(core.ReviewCase(
            members=tuple(sorted(members)),
            score=float(scores[member_array].max()),
            first_timestamp=earliest,
            first_source_position=int(source[earliest_rows].min()),
            stable_key=min(members),
        ))
    return cases


def group_by_day(mask: np.ndarray, scores: np.ndarray, arrays: dict[str, object], bucket_seconds: int) -> dict[int, list[core.ReviewCase]]:
    by_day: dict[int, list[core.ReviewCase]] = {}
    days = arrays["day"]
    for day in np.unique(days):
        lo = int(np.searchsorted(days, day, side="left"))
        hi = int(np.searchsorted(days, day, side="right"))
        positions = np.flatnonzero(mask[lo:hi]).astype(np.int64) + lo
        by_day[int(day)] = build_bucket_cases(
            positions, arrays["timestamp"], arrays["source"], arrays["from"], arrays["to"], scores, bucket_seconds,
        )
    return by_day


def pool_diagnostics(cases: list[core.ReviewCase], timestamps: np.ndarray) -> dict[str, float | int]:
    sizes = np.asarray([len(case.members) for case in cases], dtype=np.int64)
    durations = np.asarray([
        int(timestamps[max(case.members)]) - int(timestamps[min(case.members)])
        for case in cases
    ], dtype=np.int64)
    return {
        "eligible_cases": len(cases),
        "eligible_candidate_transactions": int(sizes.sum()) if sizes.size else 0,
        "case_size_p50": float(np.percentile(sizes, 50)) if sizes.size else 0,
        "case_size_p90": float(np.percentile(sizes, 90)) if sizes.size else 0,
        "case_size_p99": float(np.percentile(sizes, 99)) if sizes.size else 0,
        "case_size_max": int(sizes.max()) if sizes.size else 0,
        "cases_over_100_transactions": int((sizes > 100).sum()) if sizes.size else 0,
        "cases_over_500_transactions": int((sizes > 500).sum()) if sizes.size else 0,
        "cases_over_1000_transactions": int((sizes > 1000).sum()) if sizes.size else 0,
        "case_duration_p90_seconds": float(np.percentile(durations, 90)) if durations.size else 0,
        "case_duration_max_seconds": int(durations.max()) if durations.size else 0,
    }


def freeze_policy(mask: np.ndarray, scores: np.ndarray, arrays: dict[str, object], bucket_seconds: int) -> FrozenPolicy:
    daily = group_by_day(mask, scores, arrays, bucket_seconds)
    day_order = sorted(daily)
    flat_cases = [case for day in day_order for case in daily[day]]
    return FrozenPolicy(
        selections={
            budget: [core.rank_cases(daily[day], budget) for day in day_order]
            for budget in BUDGETS
        },
        eligible_cases_by_day=tuple(len(daily[day]) for day in day_order),
        pool_diagnostics=pool_diagnostics(flat_cases, arrays["timestamp"]),
    )


def selected_span(daily_cases: list[list[core.ReviewCase]], timestamps: np.ndarray) -> dict[str, float | int | None]:
    durations = [
        int(timestamps[max(case.members)]) - int(timestamps[min(case.members)])
        for day_cases in daily_cases for case in day_cases
    ]
    return {
        "selected_case_duration_p50_seconds": float(np.percentile(durations, 50)) if durations else None,
        "selected_case_duration_p90_seconds": float(np.percentile(durations, 90)) if durations else None,
        "selected_case_duration_max_seconds": max(durations, default=0),
    }


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--signals", type=Path, default=STUDY / "signals/run_20261106/window_24h/signals.csv")
    parser.add_argument("--out-dir", type=Path, required=True, help="new output directory; existing paths are refused")
    args = parser.parse_args()
    if args.out_dir.exists():
        raise SystemExit(f"refusing to overwrite existing output: {args.out_dir}")
    args.signals = args.signals.resolve()
    args.out_dir.mkdir(parents=True)

    protected_ledger_path = ROOT / "event_time_v3/causal_transaction_attribute_ablation/amlsim_cross_generator/results/run_20261106/hash_ledger.json"
    protected_expected = json.loads(protected_ledger_path.read_text(encoding="utf-8"))["protected_artifacts_after_sha256"]
    protected_before = {relative: sha256(ROOT / relative) for relative in sorted(protected_expected)}
    mismatches = {relative: (protected_expected[relative], protected_before[relative]) for relative in protected_expected if protected_expected[relative] != protected_before[relative]}
    if mismatches:
        raise ValueError(f"protected artifact hash mismatch before analysis: {mismatches}")
    (args.out_dir / "protected_hashes_before.json").write_text(json.dumps(protected_before, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    mapping = ROOT / "event_time_v3/ordered_transactions.csv"
    manifest_path = ROOT / "event_time_v3/split_manifest.json"
    manifest, start, end, validation_ts_start, validation_ts_end = core.load_manifest(manifest_path)
    arrays = core.load_validation_context(mapping, start, end)
    signals = core.load_window_signals(args.signals, arrays, start, end)
    v1_scores = core.model_scores(ROOT / "event_time/ml_features.csv", ROOT / "event_time/lgbm_model.txt", core.V1_FEATURES, start, end, arrays["timestamp"])
    v3_scores = core.model_scores(ROOT / "event_time_v3/ml_features.csv", ROOT / "event_time_v3/lgbm_model.txt", core.V3_FEATURES, start, end, arrays["timestamp"])

    rankers = {
        "two_signal_rules": (signals["two_mask"], signals["two_score"]),
        "one_signal_rules": (signals["one_mask"], signals["one_score"]),
        "motif_focused": (signals["motif_mask"], signals["motif_score"]),
        "ml_v1_score": (np.ones(end - start, dtype=np.bool_), v1_scores),
        "ml_v3_score": (np.ones(end - start, dtype=np.bool_), v3_scores),
    }

    # Freeze case membership, ranking, and every daily budget before loading
    # validation labels or supplied pattern labels.
    frozen: dict[str, dict[str, FrozenPolicy]] = {}
    for grouping, bucket_seconds in GROUPINGS.items():
        frozen[grouping] = {
            method: freeze_policy(mask, scores, arrays, bucket_seconds)
            for method, (mask, scores) in rankers.items()
        }

    labels = core.load_validation_labels(mapping, start, end)
    if int(labels.sum()) != int(manifest["split_ranges"]["validation"]["positive_count"]):
        raise ValueError("validation label count differs from the saved split manifest")
    by_event_pattern, ring_events = core.load_validation_patterns(
        ROOT / "HI-Small_Patterns.txt", ROOT / "HI-Small_Trans.csv", arrays,
        validation_ts_start, validation_ts_end,
    )
    for local in by_event_pattern:
        if labels[local] != 1:
            raise ValueError(f"exact pattern row at validation event {local + start} is not positive")

    days = [int(day) for day in np.unique(arrays["day"])]
    results: dict[str, object] = {}
    for grouping, methods in frozen.items():
        grouping_result: dict[str, object] = {}
        for method, policy in methods.items():
            budget_results: dict[str, object] = {}
            for budget, daily_cases in policy.selections.items():
                metric = core.evaluate_selection(
                    daily_cases, arrays, labels, by_event_pattern, ring_events, days, policy.eligible_cases_by_day,
                )
                metric["daily_case_budget"] = budget
                metric.update(selected_span(daily_cases, arrays["timestamp"]))
                budget_results[str(budget)] = metric
            grouping_result[method] = {
                "selection_uses_labels": False,
                "candidate_transactions": int(rankers[method][0].sum()),
                "available_case_pool": policy.pool_diagnostics,
                "budgets": budget_results,
            }
        results[grouping] = grouping_result

    comparisons: dict[str, object] = {}
    baseline = results["current_24h_connected"]
    for grouping, methods in results.items():
        if grouping == "current_24h_connected":
            continue
        methods_compare: dict[str, object] = {}
        for method, method_result in methods.items():
            by_budget: dict[str, object] = {}
            base_method = baseline[method]
            for budget in BUDGETS:
                key = str(budget)
                base_metric = base_method["budgets"][key]
                metric = method_result["budgets"][key]
                base_precision = base_metric["transaction_precision"]
                precision_ok = base_precision is not None and metric["transaction_precision"] is not None and metric["transaction_precision"] >= base_precision
                coverage_fields = ("pattern_transaction_recall", "rings_any_coverage", "fully_covered_validation_visible_ring_rate")
                coverage_ok = all(
                    base_metric[field] is not None and metric[field] is not None and metric[field] >= base_metric[field]
                    for field in coverage_fields
                )
                workload_reduced = metric["selected_candidate_transactions"] < base_metric["selected_candidate_transactions"]
                by_budget[key] = {
                    "transactions_reviewed_delta": metric["selected_candidate_transactions"] - base_metric["selected_candidate_transactions"],
                    "precision_delta": metric["transaction_precision"] - base_precision if metric["transaction_precision"] is not None and base_precision is not None else None,
                    "pattern_transaction_recall_delta": metric["pattern_transaction_recall"] - base_metric["pattern_transaction_recall"] if metric["pattern_transaction_recall"] is not None and base_metric["pattern_transaction_recall"] is not None else None,
                    "rings_any_coverage_delta": metric["rings_any_coverage"] - base_metric["rings_any_coverage"] if metric["rings_any_coverage"] is not None and base_metric["rings_any_coverage"] is not None else None,
                    "review_workload_reduced": bool(workload_reduced),
                    "precision_not_reduced": bool(precision_ok),
                    "pattern_and_ring_coverage_not_reduced": bool(coverage_ok),
                    "meets_predeclared_workload_comparison": bool(workload_reduced and precision_ok and coverage_ok),
                }
            methods_compare[method] = by_budget
        comparisons[grouping] = methods_compare

    protected_after = {relative: sha256(ROOT / relative) for relative in sorted(protected_expected)}
    if protected_before != protected_after:
        raise ValueError("protected artifacts changed during the study")
    (args.out_dir / "protected_hashes_after.json").write_text(json.dumps(protected_after, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    statuses: dict[str, object] = {}
    for relative in ("event_time/release_status.json", "event_time_v2/release_status.json", "event_time_v3/release_status.json", "ml/release_status.json"):
        status = json.loads((ROOT / relative).read_text(encoding="utf-8"))
        if status.get("release_status") != "manual_review_only" or status.get("automated_actions_allowed") is not False:
            raise ValueError(f"release state is not safe in {relative}")
        statuses[relative] = {"release_status": status["release_status"], "automated_actions_allowed": status["automated_actions_allowed"]}

    input_paths = [
        mapping, manifest_path, args.signals,
        ROOT / "event_time/ml_features.csv", ROOT / "event_time/lgbm_model.txt", ROOT / "event_time/lgbm_threshold.txt",
        ROOT / "event_time_v3/ml_features.csv", ROOT / "event_time_v3/lgbm_model.txt", ROOT / "event_time_v3/lgbm_threshold.txt",
        ROOT / "HI-Small_Patterns.txt", ROOT / "HI-Small_Trans.csv",
    ]
    doc = {
        "analysis": "validation-only case-segmentation sensitivity for fixed candidate pools and frozen v1/v3 model scores",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "validation_split": {"event_time_positions": [start, end], "rows": end-start, "positive_rows": int(labels.sum()), "positive_prevalence": float(labels.mean()), "utc_days": days},
        "validation_pattern_join": {"transactions": len(by_event_pattern), "visible_rings": len(ring_events), "types": sorted({kind for _, kind in by_event_pattern.values()})},
        "grouping_policies": {
            "current_24h_connected": "current transitive same-role sender/sender and receiver/receiver connected components within each UTC day",
            "6h_time_buckets": "same transitive links, confined to fixed UTC six-hour buckets; selections remain budgeted per UTC day",
            "1h_time_buckets": "same transitive links, confined to fixed UTC hourly buckets; selections remain budgeted per UTC day",
            "15m_time_buckets": "same transitive links, confined to fixed UTC 15-minute buckets; selections remain budgeted per UTC day",
        },
        "candidate_and_score_policy": "24-hour replay signals and frozen v1/v3 scores; candidate membership and transaction scores do not change across grouping policies; saved thresholds are not applied or modified",
        "selection_policy": "case score is the maximum member transaction score; tie-break is score descending, earliest detection timestamp, source-row position, then event position; 50/100/250/500 cases per UTC day",
        "label_boundary": {
            "grouping_and_ranking_use_labels": False,
            "validation_labels_loaded_after_all_selections": True,
            "confirmation_rows_loaded": False,
            "pattern_metrics": "only exact-joined pattern rows in the validation timestamp interval; ring completeness is validation-visible rows only",
        },
        "predeclared_comparison": "A bucket policy qualifies only when it reviews fewer transactions than current connected cases at the same method/budget, while not reducing transaction precision, validation pattern-transaction recall, any-ring coverage, or validation-visible full-ring coverage.",
        "results_by_grouping": results,
        "comparison_to_current_connected_cases": comparisons,
        "release_statuses": statuses,
        "protected_artifacts_unchanged": protected_before == protected_after,
        "protected_artifact_hashes_before": protected_before,
        "protected_artifact_hashes_after": protected_after,
        "protected_hashes_before_path": "protected_hashes_before.json",
        "protected_hashes_after_path": "protected_hashes_after.json",
        "input_sha256": {str(path.relative_to(ROOT)): sha256(path) for path in input_paths},
        "limitations": [
            "This is validation-only development analysis and is not independent confirmation.",
            "Fixed time buckets deliberately split connected activity at UTC boundaries; that improves boundedness but can separate related transactions.",
            "Case budgets are not transaction budgets. A selected case can still contain many transactions; inspect the pool and selected case-size distributions.",
            "No model, threshold, production case policy, alert, or release file was changed.",
        ],
    }
    report_json = args.out_dir / "report.json"
    report_json.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_markdown(doc, args.out_dir / "report.md")
    write_csv(doc, args.out_dir / "budget_summary.csv")
    result_hashes = {
        name: sha256(args.out_dir / name)
        for name in ("report.json", "report.md", "budget_summary.csv", "protected_hashes_before.json", "protected_hashes_after.json")
    }
    source_hashes = {
        str(path.relative_to(ROOT)): sha256(path)
        for path in (HERE / "analyze_case_segmentation.py", HERE / "test_case_segmentation.py", HERE / "README.md", STUDY / "analyze.py")
    }
    ledger = {
        "protected_artifacts_unchanged": True,
        "protected_artifact_hashes_before": protected_before,
        "protected_artifact_hashes_after": protected_after,
        "input_sha256": doc["input_sha256"],
        "study_source_sha256": source_hashes,
        "result_files_sha256": result_hashes,
    }
    (args.out_dir / "hash_ledger.json").write_text(json.dumps(ledger, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_markdown(doc: dict[str, object], path: Path) -> None:
    pct = lambda value: "n/a" if value is None else f"{value:.2%}"
    lines = [
        "# Review-case segmentation sensitivity", "",
        "Validation-only exploratory comparison. Candidate pools, labels-independent scores, grouping, ranking, and budget selections are frozen before validation labels are opened. No saved model, threshold, alert, or production review case is changed.", "",
        f"Validation: {doc['validation_split']['rows']:,} rows, {doc['validation_split']['positive_rows']:,} positives, {len(doc['validation_split']['utc_days'])} UTC days; exact-joined pattern rows: {doc['validation_pattern_join']['transactions']:,} across {doc['validation_pattern_join']['visible_rings']:,} validation-visible rings.", "",
        "## Budget results", "",
        "Precision and recall are transaction-level across transactions contained in selected cases. Transactions reviewed is shown because a case budget can hide very large case sizes.", "",
        "| Grouping | Ranker | Cases/day | Cases selected | Transactions reviewed | Precision | Recall | Pattern-row recall | Rings any | Full visible rings | Case size p90 / max | Duration p90 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for grouping, methods in doc["results_by_grouping"].items():
        for method, result in methods.items():
            for budget, metric in result["budgets"].items():
                size_p90 = metric["selected_case_size_p90"]
                size = f"{size_p90:.1f} / {metric['selected_case_size_max']}"
                duration = metric["selected_case_duration_p90_seconds"]
                duration_text = "n/a" if duration is None else f"{duration:,.0f}s"
                lines.append(
                    f"| {grouping} | {method} | {budget} | {metric['selected_cases']:,} | {metric['selected_candidate_transactions']:,} | "
                    f"{pct(metric['transaction_precision'])} | {pct(metric['transaction_recall'])} | {pct(metric['pattern_transaction_recall'])} | "
                    f"{metric['rings_with_any_selected_pattern_transaction']}/{metric['validation_visible_rings']} ({pct(metric['rings_any_coverage'])}) | "
                    f"{metric['fully_covered_validation_visible_rings']} ({pct(metric['fully_covered_validation_visible_ring_rate'])}) | {size} | {duration_text} |"
                )
    lines += ["", "## Does segmentation reduce workload without losing quality?", ""]
    qualifiers = []
    for grouping, methods in doc["comparison_to_current_connected_cases"].items():
        for method, budgets in methods.items():
            for budget, item in budgets.items():
                if item["meets_predeclared_workload_comparison"]:
                    qualifiers.append(f"{grouping}/{method} at {budget} cases/day")
    if qualifiers:
        lines.append("Methods meeting the predeclared validation comparison: " + "; ".join(qualifiers) + ".")
    else:
        lines.append("No bucket policy reduced transaction workload while preserving precision and all measured validation pattern/ring coverage at the same method and daily case budget.")
    lines += [
        "", "## Candidate-pool case-size diagnostics", "",
        "| Grouping | Ranker | Available cases | Candidate transactions | Case size p90 | Case size p99 | Largest case | Cases >500 rows | Cases >1,000 rows |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for grouping, methods in doc["results_by_grouping"].items():
        for method, result in methods.items():
            pool = result["available_case_pool"]
            lines.append(
                f"| {grouping} | {method} | {pool['eligible_cases']:,} | {pool['eligible_candidate_transactions']:,} | "
                f"{pool['case_size_p90']:.1f} | {pool['case_size_p99']:.1f} | {pool['case_size_max']:,} | "
                f"{pool['cases_over_500_transactions']:,} | {pool['cases_over_1000_transactions']:,} |"
            )
    lines += [
        "", "## Interpretation limits", "",
        "- Time buckets intentionally split connections at fixed UTC boundaries. The 6h/1h/15m comparisons are candidate case definitions for study only.",
        "- Validation labels were not used to pick a grouping policy. No independent confirmation is available in this experiment.",
        "- The current 24-hour connected grouping is preserved as the baseline; all saved release statuses remain `manual_review_only`.",
        "- A lower case count or smaller p90 does not by itself prove a better analyst workflow. Inspect transactions reviewed, maximum case size, precision, and pattern coverage together.",
        "", "Protected artifacts are recorded in `hash_ledger.json`; machine-readable details are in `report.json` and `budget_summary.csv`.",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_csv(doc: dict[str, object], path: Path) -> None:
    fields = ["grouping", "ranker", "cases_per_day", "selected_cases", "transactions_reviewed", "precision", "wilson_lower", "recall", "pattern_row_recall", "rings_any_coverage", "visible_ring_full_coverage", "case_size_p50", "case_size_p90", "case_size_max", "case_duration_p90_seconds", "repeat_cases", "candidate_pool_cases", "candidate_pool_max_case_size"]
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for grouping, methods in doc["results_by_grouping"].items():
            for method, result in methods.items():
                for budget, metric in result["budgets"].items():
                    pool = result["available_case_pool"]
                    writer.writerow({
                        "grouping": grouping, "ranker": method, "cases_per_day": budget,
                        "selected_cases": metric["selected_cases"], "transactions_reviewed": metric["selected_candidate_transactions"],
                        "precision": metric["transaction_precision"], "wilson_lower": metric["transaction_precision_wilson_95_lower"],
                        "recall": metric["transaction_recall"], "pattern_row_recall": metric["pattern_transaction_recall"],
                        "rings_any_coverage": metric["rings_any_coverage"], "visible_ring_full_coverage": metric["fully_covered_validation_visible_ring_rate"],
                        "case_size_p50": metric["selected_case_size_p50"], "case_size_p90": metric["selected_case_size_p90"],
                        "case_size_max": metric["selected_case_size_max"], "case_duration_p90_seconds": metric["selected_case_duration_p90_seconds"],
                        "repeat_cases": metric["repeat_cases"], "candidate_pool_cases": pool["eligible_cases"], "candidate_pool_max_case_size": pool["case_size_max"],
                    })


if __name__ == "__main__":
    main()
