#!/usr/bin/env python3
"""Compare event-time transaction rankers at connected-case daily budgets.

The script is an offline development analysis. It never writes model, threshold,
feature, alert, M6, or release-status artifacts. Candidate selection and case
ranking use only timestamps, endpoints, detector reasons, and model scores;
labels are read only after cases have been selected for metric calculation.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
import polars as pl
from lightgbm import Booster

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml"))
from evaluate_pattern_recall import join_exactly, load_patterns  # noqa: E402

LEGACY_FEATURES = [
    "TxAmount", "Sender_InAmt24h", "Sender_OutAmt24h", "Sender_InDeg", "Sender_OutDeg",
    "Sender_PassRatio", "Sender_HoldMins", "Receiver_InAmt24h", "Receiver_OutAmt24h",
    "Receiver_InDeg", "Receiver_OutDeg", "Rule_Hit",
]
V3_FEATURES = [
    "TxAmount", "Sender_InAmt24h", "Sender_OutAmt24h", "Sender_InPeerDegree24h",
    "Sender_OutPeerDegree24h", "Sender_PassRatio24h", "Sender_HoldMins24h",
    "Receiver_InAmt24h", "Receiver_OutAmt24h", "Receiver_InPeerDegree24h",
    "Receiver_OutPeerDegree24h", "Rule_Hit",
]
MAPPING_COLUMNS = ["EventTimePosition", "SourceRowPosition", "Timestamp", "FromID", "ToID", "Amount", "Is_Laundering"]
BUDGETS = (50, 100, 250, 500)
SPLIT_NAMES = ("train", "validation", "test")


@dataclass(frozen=True)
class ReviewCase:
    members: tuple[int, ...]  # event-time row positions
    score: float
    first_timestamp: int
    first_source_position: int
    stable_key: int


class DisjointSet:
    def __init__(self, size: int) -> None:
        self.parent = list(range(size))
        self.rank = bytearray(size)

    def find(self, value: int) -> int:
        parent = self.parent
        root = value
        while parent[root] != root:
            root = parent[root]
        while parent[value] != value:
            next_value = parent[value]
            parent[value] = root
            value = next_value
        return root

    def union(self, left: int, right: int) -> None:
        left_root = self.find(left)
        right_root = self.find(right)
        if left_root == right_root:
            return
        if self.rank[left_root] < self.rank[right_root]:
            left_root, right_root = right_root, left_root
        self.parent[right_root] = left_root
        if self.rank[left_root] == self.rank[right_root]:
            self.rank[left_root] += 1


def build_cases(
    positions: np.ndarray,
    timestamps: np.ndarray,
    source_positions: np.ndarray,
    from_ids: np.ndarray,
    to_ids: np.ndarray,
    scores: np.ndarray,
) -> list[ReviewCase]:
    """Group same-day candidates by same-role endpoints, transitively.

    Labels are deliberately absent from this function and cannot affect case
    membership, score, tie-breaking, or ordering.
    """
    if positions.size == 0:
        return []
    dsu = DisjointSet(int(positions.size))
    last_sender: dict[tuple[int, int], int] = {}
    last_receiver: dict[tuple[int, int], int] = {}
    for local, event_pos in enumerate(positions):
        day = int(timestamps[event_pos]) // 86400
        sender = int(from_ids[event_pos])
        receiver = int(to_ids[event_pos])
        prior = last_sender.get((day, sender))
        if prior is not None:
            dsu.union(local, prior)
        last_sender[(day, sender)] = local
        prior = last_receiver.get((day, receiver))
        if prior is not None:
            dsu.union(local, prior)
        last_receiver[(day, receiver)] = local

    groups: dict[int, list[int]] = defaultdict(list)
    for local, event_pos in enumerate(positions):
        groups[dsu.find(local)].append(int(event_pos))

    cases: list[ReviewCase] = []
    for members in groups.values():
        member_array = np.asarray(members, dtype=np.int64)
        first_timestamp = int(timestamps[member_array].min())
        first_day_members = member_array[timestamps[member_array] == first_timestamp]
        first_source_position = int(source_positions[first_day_members].min())
        case_score = float(scores[member_array].max())
        if not math.isfinite(case_score):
            raise ValueError("case score is not finite")
        cases.append(ReviewCase(
            members=tuple(sorted(members)),
            score=case_score,
            first_timestamp=first_timestamp,
            first_source_position=first_source_position,
            stable_key=min(members),
        ))
    return cases


def select_top_cases(cases: Iterable[ReviewCase], budget: int) -> list[ReviewCase]:
    if budget < 0:
        raise ValueError("budget must be non-negative")
    ordered = sorted(cases, key=lambda case: (-case.score, case.first_timestamp, case.first_source_position, case.stable_key))
    return ordered[:budget]


def code_score(codes: str, motif_priority: bool = False) -> float:
    """Label-free, deterministic severity score from detector reason codes."""
    total = 0.0
    seen: set[str] = set()
    for raw in codes.split(","):
        token = raw.strip().upper()
        if not token or token in seen:
            continue
        seen.add(token)
        match = re.fullmatch(r"(FANIN|FANOUT)_(\d+)", token)
        if match:
            degree = int(match.group(2))
            total += (30.0 if motif_priority else 1.0) + min(math.log2(max(1, degree - 2)), 8.0)
            continue
        match = re.fullmatch(r"PASSTHRU_(\d+)", token)
        if match:
            ratio = int(match.group(1)) / 100.0
            closeness = max(0.0, 1.0 - abs(ratio - 1.0) / 0.20)
            total += (60.0 if motif_priority else 1.0) + closeness
            continue
        match = re.fullmatch(r"CYCLE_(\d+)", token)
        if match:
            total += (100.0 if motif_priority else 2.0) + int(match.group(1))
            continue
        match = re.fullmatch(r"CHAIN_(\d+)", token)
        if match:
            total += (90.0 if motif_priority else 2.0) + int(match.group(1))
            continue
    return total


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_mapping(path: Path) -> dict[str, np.ndarray]:
    frame = pl.read_csv(path, columns=MAPPING_COLUMNS, infer_schema_length=10_000)
    arrays = {
        "event": frame["EventTimePosition"].to_numpy().astype(np.int64, copy=False),
        "source": frame["SourceRowPosition"].to_numpy().astype(np.int64, copy=False),
        "timestamp": frame["Timestamp"].to_numpy().astype(np.int64, copy=False),
        "from": frame["FromID"].to_numpy().astype(np.int64, copy=False),
        "to": frame["ToID"].to_numpy().astype(np.int64, copy=False),
        "label": frame["Is_Laundering"].to_numpy().astype(np.int8, copy=False),
    }
    n = len(arrays["event"])
    if not np.array_equal(arrays["event"], np.arange(n, dtype=np.int64)):
        raise ValueError("event-time positions must be contiguous from zero")
    if np.unique(arrays["source"]).size != n or arrays["source"].min() != 0 or arrays["source"].max() != n - 1:
        raise ValueError("source-row positions must be a unique permutation of the full source range")
    if np.any(arrays["timestamp"][1:] < arrays["timestamp"][:-1]):
        raise ValueError("mapping is not timestamp ordered")
    same_time = arrays["timestamp"][1:] == arrays["timestamp"][:-1]
    if np.any(arrays["source"][1:][same_time] < arrays["source"][:-1][same_time]):
        raise ValueError("equal-timestamp mapping rows are not source-position ordered")
    if not np.isin(arrays["label"], [0, 1]).all():
        raise ValueError("mapping labels must be binary")
    source_to_event = np.empty(n, dtype=np.int64)
    source_to_event[arrays["source"]] = arrays["event"]
    arrays["source_to_event"] = source_to_event
    arrays["day"] = arrays["timestamp"] // 86400
    return arrays


def verify_feature_alignment(path: Path, mapping: dict[str, np.ndarray], feature_columns: list[str]) -> None:
    frame = pl.read_csv(path, columns=["Timestamp", "Is_Laundering", *feature_columns], infer_schema_length=10_000)
    if frame.height != mapping["event"].size:
        raise ValueError(f"{path} has {frame.height:,} rows; mapping has {mapping['event'].size:,}")
    if not np.array_equal(frame["Timestamp"].to_numpy(), mapping["timestamp"]):
        raise ValueError(f"timestamp mismatch between {path} and mapping")
    if not np.array_equal(frame["Is_Laundering"].to_numpy(), mapping["label"]):
        raise ValueError(f"label mismatch between {path} and mapping")


def model_scores(model_path: Path, features_path: Path, columns: list[str], mapping: dict[str, np.ndarray]) -> np.ndarray:
    frame = pl.read_csv(features_path, columns=["Timestamp", "Is_Laundering", *columns], infer_schema_length=10_000)
    if frame.height != mapping["event"].size:
        raise ValueError(f"feature/model row count mismatch for {features_path}")
    if not np.array_equal(frame["Timestamp"].to_numpy(), mapping["timestamp"]):
        raise ValueError(f"timestamp mismatch in {features_path}")
    if not np.array_equal(frame["Is_Laundering"].to_numpy(), mapping["label"]):
        raise ValueError(f"label mismatch in {features_path}")
    x = frame.select(columns).to_numpy()
    predictions = Booster(model_file=str(model_path)).predict(x)
    if predictions.shape != (mapping["event"].size,) or not np.isfinite(predictions).all():
        raise ValueError(f"invalid prediction vector from {model_path}")
    return predictions.astype(np.float64, copy=False)


def load_rule_candidates(path: Path, n_rows: int, labels: np.ndarray) -> tuple[np.ndarray, np.ndarray, list[str]]:
    mask = np.zeros(n_rows, dtype=np.bool_)
    scores = np.zeros(n_rows, dtype=np.float64)
    code_by_row = [""] * n_rows
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"EventTimePosition", "Is_Laundering", "RuleSignals"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"unexpected candidate columns in {path}: {reader.fieldnames}")
        for row in reader:
            pos = int(row["EventTimePosition"])
            if pos < 0 or pos >= n_rows:
                raise ValueError(f"candidate position out of range in {path}: {pos}")
            if int(row["Is_Laundering"]) != int(labels[pos]):
                raise ValueError(f"candidate label differs from mapping at event row {pos}")
            codes = row["RuleSignals"]
            mask[pos] = True
            code_by_row[pos] = codes
            scores[pos] = code_score(codes)
    return mask, scores, code_by_row


def load_m6_candidates(path: Path, mapping: dict[str, np.ndarray], labels: np.ndarray) -> tuple[np.ndarray, np.ndarray, list[str]]:
    n_rows = labels.size
    mask = np.zeros(n_rows, dtype=np.bool_)
    scores = np.zeros(n_rows, dtype=np.float64)
    motif_scores = np.zeros(n_rows, dtype=np.float64)
    code_by_row = [""] * n_rows
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"SourceRowPosition", "ReasonCodes", "HistoricalLabel"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"unexpected M6 columns in {path}: {reader.fieldnames}")
        for row in reader:
            source_pos = int(row["SourceRowPosition"])
            event_pos = int(mapping["source_to_event"][source_pos])
            if int(row["HistoricalLabel"]) != int(labels[event_pos]):
                raise ValueError(f"M6 label differs from mapping at event row {event_pos}")
            codes = row["ReasonCodes"]
            mask[event_pos] = True
            code_by_row[event_pos] = ",".join(sorted(set(filter(None, (code_by_row[event_pos] + "," + codes).split(",")))))
            scores[event_pos] = max(scores[event_pos], code_score(codes))
            motif_scores[event_pos] = max(motif_scores[event_pos], code_score(codes, motif_priority=True))
    return mask, scores, code_by_row, motif_scores


def pattern_positions(root: Path, mapping: dict[str, np.ndarray]) -> tuple[dict[int, tuple[int, str]], dict[int, set[int]]]:
    records = load_patterns(root / "HI-Small_Patterns.txt")
    source_map = join_exactly(root / "HI-Small_Trans.csv", records)
    by_event: dict[int, tuple[int, str]] = {}
    ring_events: dict[int, set[int]] = defaultdict(set)
    for record in records:
        source_pos = source_map[record["raw"]].pop(0)
        event_pos = int(mapping["source_to_event"][source_pos])
        if int(mapping["label"][event_pos]) != 1:
            raise ValueError(f"pattern row mapped to a non-positive event row {event_pos}")
        ring = int(record["ring_id"])
        kind = str(record["pattern"])
        if event_pos in by_event:
            raise ValueError(f"duplicate exact pattern event position {event_pos}")
        by_event[event_pos] = (ring, kind)
        ring_events[ring].add(event_pos)
    if len(by_event) != len(records):
        raise ValueError("pattern rows did not map one-to-one to unique event positions")
    return by_event, ring_events


def split_ranges(manifest_path: Path, n_rows: int) -> dict[str, tuple[int, int]]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    ranges = manifest["split_ranges"]
    result = {name: (int(ranges[name]["event_time_position_start_inclusive"]), int(ranges[name]["event_time_position_end_exclusive"])) for name in SPLIT_NAMES}
    if result["train"][0] != 0 or result["test"][1] != n_rows or result["train"][1] != result["validation"][0] or result["validation"][1] != result["test"][0]:
        raise ValueError("split ranges must cover the mapping contiguously with no overlap")
    return result


def _aggregate_budget(
    selected_by_day: list[tuple[int, list[ReviewCase]]],
    budget: int,
    arrays: dict[str, np.ndarray],
    split_range: tuple[int, int],
    by_event_pattern: dict[int, tuple[int, str]],
    ring_events: dict[int, set[int]],
    total_pattern_by_type: dict[str, int],
    total_positive_rows: int,
) -> dict[str, object]:
    selected_cases = 0
    surfaced_rows = 0
    positive_rows = 0
    positive_cases = 0
    repeated_cases = 0
    selected_case_sizes: list[int] = []
    seen_sender: set[int] = set()
    seen_receiver: set[int] = set()
    selected_pattern_positions: set[int] = set()
    selected_pattern_by_type: dict[str, int] = defaultdict(int)
    for _day, cases in selected_by_day:
        chosen = select_top_cases(cases, budget)
        for case in chosen:
            selected_cases += 1
            members = np.asarray(case.members, dtype=np.int64)
            selected_case_sizes.append(int(members.size))
            labels = arrays["label"][members]
            positive = int(labels.sum())
            positive_rows += positive
            surfaced_rows += int(members.size)
            positive_cases += int(positive > 0)
            senders = set(int(x) for x in arrays["from"][members])
            receivers = set(int(x) for x in arrays["to"][members])
            if senders.intersection(seen_sender) or receivers.intersection(seen_receiver):
                repeated_cases += 1
            seen_sender.update(senders)
            seen_receiver.update(receivers)
            for event_pos in case.members:
                pattern = by_event_pattern.get(event_pos)
                if pattern is not None:
                    selected_pattern_positions.add(event_pos)
                    selected_pattern_by_type[pattern[1]] += 1

    split_start, split_end = split_range
    total_pattern_positions = {event for event in by_event_pattern if split_start <= event < split_end}
    total_rings_in_split = {by_event_pattern[event][0] for event in total_pattern_positions}
    selected_rings = {by_event_pattern[event][0] for event in selected_pattern_positions}
    total_pattern_by_ring_in_split: dict[int, set[int]] = defaultdict(set)
    for event in total_pattern_positions:
        total_pattern_by_ring_in_split[by_event_pattern[event][0]].add(event)
    fully_contained_rings = {
        ring for ring, events in ring_events.items()
        if events and min(events) >= split_start and max(events) < split_end
    }
    full_rings = sum(ring_events[ring].issubset(selected_pattern_positions) for ring in fully_contained_rings)
    split_rows = split_end - split_start
    repeat_rate = repeated_cases / selected_cases if selected_cases else 0.0
    return {
        "daily_case_budget": budget,
        "days_with_data": len(selected_by_day),
        "selected_cases": selected_cases,
        "available_cases": sum(len(cases) for _, cases in selected_by_day),
        "selected_candidate_transactions": surfaced_rows,
        "mean_transactions_per_selected_case": surfaced_rows / selected_cases if selected_cases else 0.0,
        "selected_case_size_p50_transactions": float(np.percentile(selected_case_sizes, 50)) if selected_case_sizes else 0.0,
        "selected_case_size_p90_transactions": float(np.percentile(selected_case_sizes, 90)) if selected_case_sizes else 0.0,
        "selected_case_size_max_transactions": max(selected_case_sizes, default=0),
        "positive_transactions_selected": positive_rows,
        "total_positive_transactions_in_split": total_positive_rows,
        "transaction_precision": positive_rows / surfaced_rows if surfaced_rows else 0.0,
        "transaction_recall": positive_rows / total_positive_rows if total_positive_rows else 0.0,
        "cases_with_at_least_one_labeled_positive": positive_cases,
        "case_hit_rate": positive_cases / selected_cases if selected_cases else 0.0,
        "repeat_cases": repeated_cases,
        "repeat_case_rate": repeat_rate,
        "pattern_transactions_selected": len(selected_pattern_positions),
        "pattern_transactions_in_split": len(total_pattern_positions),
        "pattern_transaction_recall": len(selected_pattern_positions) / len(total_pattern_positions) if total_pattern_positions else 0.0,
        "rings_with_any_selected_pattern_transaction": len(selected_rings),
        "rings_with_pattern_transactions_in_split": len(total_rings_in_split),
        "rings_any_coverage": len(selected_rings) / len(total_rings_in_split) if total_rings_in_split else 0.0,
        "fully_contained_rings_in_split": len(fully_contained_rings),
        "fully_covered_rings": int(full_rings),
        "full_ring_coverage": full_rings / len(fully_contained_rings) if fully_contained_rings else 0.0,
        "pattern_type": {
            name: {
                "selected": int(selected_pattern_by_type.get(name, 0)),
                "total_in_split": int(total),
                "recall": selected_pattern_by_type.get(name, 0) / total if total else 0.0,
            }
            for name, total in sorted(total_pattern_by_type.items())
        },
        "split_rows": split_rows,
    }


def evaluate_ranker(
    name: str,
    candidate_mask: np.ndarray,
    scores: np.ndarray,
    arrays: dict[str, np.ndarray],
    ranges: dict[str, tuple[int, int]],
    by_event_pattern: dict[int, tuple[int, str]],
    ring_events: dict[int, set[int]],
) -> dict[str, object]:
    splits: dict[str, object] = {}
    n = arrays["event"].size
    for split_name, (start, end) in ranges.items():
        pattern_positions_in_split = [e for e in by_event_pattern if start <= e < end]
        total_pattern_by_type: dict[str, int] = defaultdict(int)
        for event_pos in pattern_positions_in_split:
            total_pattern_by_type[by_event_pattern[event_pos][1]] += 1
        total_positive = int(arrays["label"][start:end].sum())
        daily_cases: list[tuple[int, list[ReviewCase]]] = []
        day_slice = arrays["day"][start:end]
        for day in np.unique(day_slice):
            lo = max(start, int(np.searchsorted(arrays["day"], day, side="left")))
            hi = min(end, int(np.searchsorted(arrays["day"], day, side="right")))
            if hi <= lo:
                continue
            positions = np.flatnonzero(candidate_mask[lo:hi]).astype(np.int64) + lo
            cases = build_cases(
                positions,
                arrays["timestamp"],
                arrays["source"],
                arrays["from"],
                arrays["to"],
                scores,
            )
            daily_cases.append((int(day), cases))
        budgets = {
            str(budget): _aggregate_budget(
                daily_cases, budget, arrays, (start, end), by_event_pattern,
                ring_events, total_pattern_by_type, total_positive,
            )
            for budget in BUDGETS
        }
        splits[split_name] = {
            "event_time_positions": [start, end],
            "rows": end - start,
            "positive_transactions": total_positive,
            "pattern_transactions": len(pattern_positions_in_split),
            "days": len(daily_cases),
            "eligible_transactions": int(candidate_mask[start:end].sum()),
            "eligible_cases": sum(len(cases) for _, cases in daily_cases),
            "budgets": budgets,
        }
    return {
        "description": name,
        "selection_uses_labels": False,
        "case_unit": "same UTC day and split; transitive shared sender IDs or shared receiver IDs; sender and receiver roles are kept separate",
        "case_score": "maximum member transaction score",
        "tie_break": ["score descending", "earliest timestamp ascending", "source-row position ascending", "stable event-position ascending"],
        "splits": splits,
    }


def write_markdown(report: dict[str, object], path: Path) -> None:
    lines = [
        "# Connected-case workload and pattern-coverage comparison", "",
        "Exploratory retrospective analysis. The temporal test split is reported for context only; it has already been examined and was not used to select ranking logic.", "",
        "Cases are grouped within each UTC day and chronological split. Links are transitive across equal sender IDs or equal receiver IDs; sender and receiver roles remain separate. Case score is the maximum member transaction score.", "",
    ]
    for split in SPLIT_NAMES:
        lines += [f"## {split.title()} split", "", "| Ranker | Cases/day | Selected transactions | Mean tx/case | P90 tx/case | Precision | Recall | Pattern recall | Rings any | Fully covered rings | Repeat cases |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for name, result in report["rankers"].items():
            split_result = result["splits"][split]
            for budget in BUDGETS:
                metric = split_result["budgets"][str(budget)]
                lines.append(
                    f"| {name} | {budget} | {metric['selected_candidate_transactions']:,} | {metric['mean_transactions_per_selected_case']:.1f} | {metric['selected_case_size_p90_transactions']:.0f} | {metric['transaction_precision']:.3%} | {metric['transaction_recall']:.2%} | {metric['pattern_transaction_recall']:.2%} | "
                    f"{metric['rings_with_any_selected_pattern_transaction']}/{metric['rings_with_pattern_transactions_in_split']} ({metric['rings_any_coverage']:.2%}) | "
                    f"{metric['fully_covered_rings']}/{metric['fully_contained_rings_in_split']} ({metric['full_ring_coverage']:.2%}) | {metric['repeat_cases']:,} ({metric['repeat_case_rate']:.1%}) |"
                )
        lines.append("")
    lines += ["## Validation pattern recall by pattern type", "", "Values are selected labeled pattern transactions divided by listed pattern transactions of that type in validation.", ""]
    for name, result in report["rankers"].items():
        lines += [f"### {name}", "", "| Pattern type | 50 cases/day | 100 cases/day | 250 cases/day | 500 cases/day |", "|---|---:|---:|---:|---:|"]
        validation_budgets = result["splits"]["validation"]["budgets"]
        pattern_types = validation_budgets[str(BUDGETS[0])]["pattern_type"]
        for pattern_type in pattern_types:
            values = [validation_budgets[str(budget)]["pattern_type"][pattern_type]["recall"] for budget in BUDGETS]
            lines.append(f"| {pattern_type} | " + " | ".join(f"{value:.2%}" for value in values) + " |")
        lines.append("")
    lines += [
        "## Validation comparison to the two-signal baseline", "",
    ]
    eligible = report["development_comparison"]["validation_methods_meeting_condition"]
    if eligible:
        lines.append("At one or more configured budgets, these methods improved pattern-transaction recall or ring coverage without lowering labeled transaction precision versus the two-signal baseline: " + ", ".join(eligible) + ".")
    else:
        lines.append("No tested method improved pattern-transaction recall or ring coverage over the two-signal baseline at the same configured case budget while maintaining labeled transaction precision on validation.")
    lines += [
        "The comparison is descriptive development evidence. It does not establish independent confirmation or authorize changing a release threshold.", "",
        "## Scope and caveats", "",
        "- The rule and motif candidate pools are based on the isolated event-time v3 one/two-signal replay and the existing production M6 streaming flags. The v1/v3 model rankers use all transactions as candidate cases.",
        "- `motif_focused` ranks existing motif/rule outputs with a fixed label-free code priority; it does not add a dedicated detector for every supplied pattern class.",
        "- Pattern coverage is conditional on the 3,209 exact-joined transactions listed in `HI-Small_Patterns.txt`; it is not full-population AML recall.",
        "- Existing train/validation/test labels and pattern rows have been examined. Test values are retrospective and cannot confirm generalization.",
        "- Model and detector outputs remain manual-review-only. This comparison does not promote a model or threshold.",
        "- Full per-pattern-type metrics, hashes, and split details are in `case_workload_metrics.json`.", "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def run(root: Path, out_dir: Path) -> dict[str, object]:
    mapping_path = root / "event_time_v3/ordered_transactions.csv"
    features_v1 = root / "event_time/ml_features.csv"
    features_v3 = root / "event_time_v3/ml_features.csv"
    model_v1 = root / "event_time/lgbm_model.txt"
    model_v3 = root / "event_time_v3/lgbm_model.txt"
    one_path = root / "event_time_v3/pattern_ablation/one_signal_candidates.csv"
    two_path = root / "event_time_v3/pattern_ablation/two_signal_candidates.csv"
    m6_path = root / "event_time/m6_final_20261103/streaming_flags.csv"
    manifest_path = root / "event_time_v3/split_manifest.json"
    required_paths = [mapping_path, features_v1, features_v3, model_v1, model_v3, one_path, two_path, m6_path, manifest_path, root / "event_time/run_summary.json", root / "HI-Small_Trans.csv", root / "HI-Small_Patterns.txt"]
    missing = [str(path) for path in required_paths if not path.is_file()]
    if missing:
        raise FileNotFoundError("required case-workload input(s) missing: " + ", ".join(missing))
    out_dir.mkdir(parents=True, exist_ok=True)
    output_json = out_dir / "case_workload_metrics.json"
    output_md = out_dir / "case_workload_report.md"
    if output_json.exists() or output_md.exists():
        raise FileExistsError("refusing to overwrite an existing case-workload report")

    arrays = read_mapping(mapping_path)
    n_rows = arrays["event"].size
    verify_feature_alignment(features_v1, arrays, LEGACY_FEATURES)
    verify_feature_alignment(features_v3, arrays, V3_FEATURES)
    ranges = split_ranges(manifest_path, n_rows)
    v1_summary = json.loads((root / "event_time/run_summary.json").read_text(encoding="utf-8"))
    v3_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    v1_group_policy = v1_summary.get("timestamp_group_policy", "")
    v3_group_policy = v3_manifest.get("same_timestamp_policy", "")
    if "pre-group graph state" not in v1_group_policy or "graph state before the timestamp group" not in v3_group_policy:
        raise ValueError("model feature provenance does not establish same-timestamp pre-group isolation")
    by_event_pattern, ring_events = pattern_positions(root, arrays)

    two_mask, two_score, _two_codes = load_rule_candidates(two_path, n_rows, arrays["label"])
    one_mask, one_score, one_codes = load_rule_candidates(one_path, n_rows, arrays["label"])
    m6_mask, m6_score, m6_codes, m6_motif_score = load_m6_candidates(m6_path, arrays, arrays["label"])

    motif_mask = one_mask | m6_mask
    motif_score = np.maximum(m6_motif_score, np.asarray([code_score(c, motif_priority=True) for c in one_codes], dtype=np.float64))
    # Rule-focused sources rank only their candidate rows. The model rankers
    # score every transaction; labels are never fed into scoring or grouping.
    v1_scores = model_scores(model_v1, features_v1, LEGACY_FEATURES, arrays)
    v3_scores = model_scores(model_v3, features_v3, V3_FEATURES, arrays)
    all_rows = np.ones(n_rows, dtype=np.bool_)

    ranker_specs = [
        ("two_signal_rules", two_mask, two_score),
        ("one_signal_rules", one_mask, one_score),
        ("motif_focused", motif_mask, motif_score),
        ("ml_v1_score", all_rows, v1_scores),
        ("ml_v3_score", all_rows, v3_scores),
    ]
    rankers: dict[str, object] = {}
    for name, mask, scores in ranker_specs:
        rankers[name] = evaluate_ranker(name, mask, scores, arrays, ranges, by_event_pattern, ring_events)

    development_comparison: dict[str, object] = {"baseline": "two_signal_rules", "selection_split": "validation", "methods": {}}
    baseline = rankers["two_signal_rules"]["splits"]["validation"]["budgets"]
    qualifying_methods: list[str] = []
    for method, result in rankers.items():
        if method == "two_signal_rules":
            continue
        method_budgets = result["splits"]["validation"]["budgets"]
        budget_rows: dict[str, object] = {}
        qualifies = False
        for budget in BUDGETS:
            key = str(budget)
            base_metrics = baseline[key]
            candidate_metrics = method_budgets[key]
            improved_coverage = (
                candidate_metrics["pattern_transaction_recall"] > base_metrics["pattern_transaction_recall"]
                or candidate_metrics["rings_any_coverage"] > base_metrics["rings_any_coverage"]
                or candidate_metrics["full_ring_coverage"] > base_metrics["full_ring_coverage"]
            )
            precision_maintained = candidate_metrics["transaction_precision"] >= base_metrics["transaction_precision"]
            budget_qualifies = bool(improved_coverage and precision_maintained)
            qualifies |= budget_qualifies
            budget_rows[key] = {
                "improved_pattern_or_ring_coverage": bool(improved_coverage),
                "labeled_precision_maintained": bool(precision_maintained),
                "qualifies": budget_qualifies,
                "precision_delta": candidate_metrics["transaction_precision"] - base_metrics["transaction_precision"],
                "pattern_transaction_recall_delta": candidate_metrics["pattern_transaction_recall"] - base_metrics["pattern_transaction_recall"],
                "rings_any_coverage_delta": candidate_metrics["rings_any_coverage"] - base_metrics["rings_any_coverage"],
                "full_ring_coverage_delta": candidate_metrics["full_ring_coverage"] - base_metrics["full_ring_coverage"],
            }
        if qualifies:
            qualifying_methods.append(method)
        development_comparison["methods"][method] = {"qualifies_at_any_budget": qualifies, "budgets": budget_rows}
    development_comparison["validation_methods_meeting_condition"] = qualifying_methods
    development_comparison["criterion"] = "higher pattern-transaction recall or any/full ring coverage at the same daily case budget, with labeled transaction precision no lower than the two-signal baseline"

    input_hashes = {str(path.relative_to(root)): sha256(path) for path in required_paths}
    report: dict[str, object] = {
        "analysis": "offline connected-case ranking comparison; labels are used after selection only for metrics",
        "generated_utc": None,
        "budgets_cases_per_utc_day": list(BUDGETS),
        "daily_case_definition": "candidate transactions linked transitively by shared sender IDs or shared receiver IDs within a UTC day and chronological split; sender and receiver roles do not cross-link",
        "review_case_score": "maximum transaction score in the case",
        "selection_tie_break": ["score descending", "earliest timestamp ascending", "source-row position ascending", "stable event position ascending"],
        "test_use": "retrospective context only; existing temporal test labels have already been examined",
        "pattern_join": {
            "method": "exact equality across all 11 raw transaction columns",
            "pattern_transactions": len(by_event_pattern),
            "rings": len(ring_events),
            "unique_event_positions": len(set(by_event_pattern)),
        },
        "candidate_pool_policy": {
            "two_signal_rules": "offline corrected-24h two-signal account-rule candidates",
            "one_signal_rules": "offline corrected-24h one-signal account-rule candidates",
            "motif_focused": "union of one-signal account-rule candidates and existing production M6 streaming candidates, ranked with label-free motif priorities",
            "ml_v1_score": "all transaction rows ranked by existing v1 LightGBM scores",
            "ml_v3_score": "all transaction rows ranked by existing v3 LightGBM scores",
        },
        "feature_provenance": {
            "v1_timestamp_group_policy": v1_group_policy,
            "v3_timestamp_group_policy": v3_group_policy,
            "feature_rows_verified_against_ordered_mapping": True,
            "future_features_added_in_this_study": False,
        },
        "motif_scope_note": "motif_focused is a label-free ranking of existing event-time one-signal and M6 motif/rule codes; this study adds no new detector and does not claim a dedicated detector for every supplied pattern class",
        "development_comparison": development_comparison,
        "hashes": input_hashes,
        "rankers": rankers,
    }
    output_json.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_markdown(report, output_md)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--out-dir", type=Path, default=ROOT / "event_time_v3/case_workload")
    args = parser.parse_args()
    report = run(args.root, args.out_dir)
    print(f"case workload report saved: {report['pattern_join']['pattern_transactions']} pattern rows; {len(report['rankers'])} rankers; budgets={BUDGETS}")


if __name__ == "__main__":
    main()
