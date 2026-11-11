#!/usr/bin/env python3
"""Evaluate frozen detector/model rankings at validation-only case budgets.

Signals, case membership, scores, ranking, and selection are constructed before
the validation labels or pattern labels are opened. No confirmation/test row is
read by this program.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import numpy as np
from lightgbm import Booster

ROOT = Path(__file__).resolve().parents[3]
STUDY = Path(__file__).resolve().parent
BUDGETS = (50, 100, 250, 500)
WINDOWS = {"24h": 86_400, "7d": 604_800, "30d": 2_592_000}
MAPPING_HEADER = ["EventTimePosition", "SourceRowPosition", "Timestamp", "FromID", "ToID", "Amount", "Is_Laundering"]
V1_FEATURES = [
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
BEGIN = re.compile(r"BEGIN LAUNDERING ATTEMPT - ([A-Z-]+)")


@dataclass(frozen=True)
class ReviewCase:
    members: tuple[int, ...]
    score: float
    first_timestamp: int
    first_source_position: int
    stable_key: int


@dataclass(frozen=True)
class FrozenSelections:
    by_budget: dict[int, list[list[ReviewCase]]]
    eligible_cases_by_day: tuple[int, ...]


class DisjointSet:
    def __init__(self, size: int) -> None:
        self.parent = list(range(size))
        self.rank = bytearray(size)

    def find(self, value: int) -> int:
        root = value
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[value] != value:
            nxt = self.parent[value]
            self.parent[value] = root
            value = nxt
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


def build_cases(
    positions: np.ndarray,
    timestamps: np.ndarray,
    source: np.ndarray,
    senders: np.ndarray,
    receivers: np.ndarray,
    scores: np.ndarray,
) -> list[ReviewCase]:
    """Group label-free transaction positions into same-day connected cases."""
    if positions.size == 0:
        return []
    dsu = DisjointSet(int(positions.size))
    last_sender: dict[tuple[int, int], int] = {}
    last_receiver: dict[tuple[int, int], int] = {}
    for local, pos in enumerate(positions):
        day = int(timestamps[pos]) // 86_400
        sender, receiver = int(senders[pos]), int(receivers[pos])
        prior = last_sender.get((day, sender))
        if prior is not None:
            dsu.union(local, prior)
        last_sender[(day, sender)] = local
        prior = last_receiver.get((day, receiver))
        if prior is not None:
            dsu.union(local, prior)
        last_receiver[(day, receiver)] = local
    groups: dict[int, list[int]] = defaultdict(list)
    for local, pos in enumerate(positions):
        groups[dsu.find(local)].append(int(pos))
    cases: list[ReviewCase] = []
    for members in groups.values():
        member_array = np.asarray(members, dtype=np.int64)
        earliest = int(timestamps[member_array].min())
        earliest_rows = member_array[timestamps[member_array] == earliest]
        cases.append(ReviewCase(
            members=tuple(sorted(members)),
            score=float(scores[member_array].max()),
            first_timestamp=earliest,
            first_source_position=int(source[earliest_rows].min()),
            stable_key=min(members),
        ))
    return cases


def rank_cases(cases: Iterable[ReviewCase], budget: int) -> list[ReviewCase]:
    return sorted(cases, key=lambda c: (-c.score, c.first_timestamp, c.first_source_position, c.stable_key))[:budget]


def code_score(codes: str, motif_priority: bool = False) -> float:
    total = 0.0
    for token in sorted(set(filter(None, (item.strip().upper() for item in codes.split(","))))):
        match = re.fullmatch(r"(FANIN|FANOUT)_(\d+)", token)
        if match:
            total += (30.0 if motif_priority else 1.0) + min(math.log2(max(1, int(match.group(2)) - 2)), 8.0)
            continue
        match = re.fullmatch(r"PASSTHRU_(\d+)", token)
        if match:
            ratio = int(match.group(1)) / 100.0
            total += (60.0 if motif_priority else 1.0) + max(0.0, 1.0 - abs(ratio - 1.0) / 0.20)
            continue
        match = re.fullmatch(r"CYCLE_(\d+)", token)
        if match:
            total += (100.0 if motif_priority else 2.0) + int(match.group(1))
            continue
        match = re.fullmatch(r"CHAIN_(\d+)", token)
        if match:
            total += (90.0 if motif_priority else 2.0) + int(match.group(1))
    return total


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_validation_context(mapping_path: Path, start: int, end: int) -> dict[str, np.ndarray]:
    columns: dict[str, list] = {key: [] for key in ("event", "source", "timestamp", "from", "to", "amount")}
    with mapping_path.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream)
        header = next(reader)
        if header != MAPPING_HEADER:
            raise ValueError(f"unexpected mapping header: {header}")
        for event_pos in range(end):
            try:
                row = next(reader)
            except StopIteration as exc:
                raise ValueError("mapping ended before validation end") from exc
            if len(row) != len(MAPPING_HEADER) or int(row[0]) != event_pos:
                raise ValueError(f"mapping position/width mismatch at row {event_pos}")
            if event_pos < start:
                continue
            columns["event"].append(event_pos)
            columns["source"].append(int(row[1]))
            columns["timestamp"].append(int(row[2]))
            columns["from"].append(int(row[3]))
            columns["to"].append(int(row[4]))
            columns["amount"].append(float(row[5]))
    if len(columns["event"]) != end - start:
        raise ValueError("mapping ended before validation end")
    arrays = {
        "event": np.asarray(columns["event"], dtype=np.int64),
        "source": np.asarray(columns["source"], dtype=np.int64),
        "timestamp": np.asarray(columns["timestamp"], dtype=np.int64),
        "from": np.asarray(columns["from"], dtype=np.int64),
        "to": np.asarray(columns["to"], dtype=np.int64),
        "amount": np.asarray(columns["amount"], dtype=np.float64),
    }
    if not np.array_equal(arrays["event"], np.arange(start, end)):
        raise ValueError("validation event positions are not contiguous")
    if np.unique(arrays["source"]).size != end - start:
        raise ValueError("validation source-row positions are not unique")
    if np.any(arrays["timestamp"][1:] < arrays["timestamp"][:-1]):
        raise ValueError("validation rows are not timestamp ordered")
    same = arrays["timestamp"][1:] == arrays["timestamp"][:-1]
    if np.any(arrays["source"][1:][same] < arrays["source"][:-1][same]):
        raise ValueError("equal-timestamp rows are not source-row ordered")
    arrays["day"] = arrays["timestamp"] // 86_400
    arrays["source_to_local"] = {int(source): i for i, source in enumerate(arrays["source"])}
    return arrays


def model_scores(features_path: Path, model_path: Path, columns: list[str], start: int, end: int, timestamps: np.ndarray) -> np.ndarray:
    with features_path.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream)
        header = next(reader)
        indexes = {name: i for i, name in enumerate(header)}
        needed = ["Timestamp", *columns]
        missing = [name for name in needed if name not in indexes]
        if missing:
            raise ValueError(f"{features_path} lacks model fields {missing}")
        values: list[list[float]] = []
        for event in range(end):
            try:
                row = next(reader)
            except StopIteration as exc:
                raise ValueError(f"feature file {features_path} ended at event {event}") from exc
            if event >= start:
                if int(row[indexes["Timestamp"]]) != int(timestamps[event - start]):
                    raise ValueError(f"feature timestamp mismatch at event position {event}")
                values.append([float(row[indexes[name]]) for name in columns])
    if len(values) != end - start:
        raise ValueError(f"feature file {features_path} ended before validation range")
    matrix = np.asarray(values, dtype=np.float64)
    scores = Booster(model_file=str(model_path)).predict(matrix)
    if scores.shape != (end - start,) or not np.isfinite(scores).all():
        raise ValueError(f"invalid model score vector from {model_path}")
    return scores.astype(np.float64, copy=False)


def load_window_signals(path: Path, arrays: dict[str, np.ndarray], start: int, end: int) -> dict[str, np.ndarray]:
    n = end - start
    output = {
        "one_mask": np.zeros(n, dtype=np.bool_), "two_mask": np.zeros(n, dtype=np.bool_),
        "temporal_mask": np.zeros(n, dtype=np.bool_), "motif_mask": np.zeros(n, dtype=np.bool_),
        "one_score": np.zeros(n), "two_score": np.zeros(n), "motif_score": np.zeros(n),
    }
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"EventTimePosition", "SourceRowPosition", "Timestamp", "FromID", "ToID", "Amount", "SenderSignals", "ReceiverSignals", "TemporalSignals", "OneSignal", "TwoSignal", "MotifCandidate"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"unexpected signal header in {path}: {reader.fieldnames}")
        seen_positions: set[int] = set()
        for row in reader:
            event = int(row["EventTimePosition"])
            if not start <= event < end:
                raise ValueError(f"signal row outside validation range: {event}")
            local = event - start
            if local in seen_positions:
                raise ValueError(f"duplicate signal row at event position {event}")
            seen_positions.add(local)
            if (
                int(row["SourceRowPosition"]) != int(arrays["source"][local])
                or int(row["Timestamp"]) != int(arrays["timestamp"][local])
                or int(row["FromID"]) != int(arrays["from"][local])
                or int(row["ToID"]) != int(arrays["to"][local])
                or not math.isclose(float(row["Amount"]), float(arrays["amount"][local]), rel_tol=1e-12, abs_tol=1e-9)
            ):
                raise ValueError(f"signal/mapping alignment mismatch at event position {event}")
            sender, receiver, temporal = row["SenderSignals"], row["ReceiverSignals"], row["TemporalSignals"]
            one = row["OneSignal"] == "true"
            two = row["TwoSignal"] == "true"
            motif = row["MotifCandidate"] == "true"
            output["one_mask"][local] = one
            output["two_mask"][local] = two
            output["temporal_mask"][local] = bool(temporal)
            output["motif_mask"][local] = motif
            output["one_score"][local] = code_score(",".join((sender, receiver)))
            qualified_two_codes = ",".join(
                ([sender] if len(sender.split(",")) >= 2 and sender else [])
                + ([receiver] if len(receiver.split(",")) >= 2 and receiver else [])
            )
            output["two_score"][local] = code_score(qualified_two_codes)
            output["motif_score"][local] = code_score(",".join((sender, receiver, temporal)), motif_priority=True)
            if one != bool(sender or receiver) or two != (len(sender.split(",")) >= 2 or len(receiver.split(",")) >= 2) or motif != (one or bool(temporal)):
                raise ValueError(f"candidate boolean disagrees with reason codes at event position {event}")
    return output


def group_by_day(mask: np.ndarray, scores: np.ndarray, arrays: dict[str, np.ndarray]) -> dict[int, list[ReviewCase]]:
    by_day: dict[int, list[ReviewCase]] = {}
    for day in np.unique(arrays["day"]):
        lo = int(np.searchsorted(arrays["day"], day, side="left"))
        hi = int(np.searchsorted(arrays["day"], day, side="right"))
        positions = np.flatnonzero(mask[lo:hi]).astype(np.int64) + lo
        by_day[int(day)] = build_cases(positions, arrays["timestamp"], arrays["source"], arrays["from"], arrays["to"], scores)
    return by_day


def freeze_selections(mask: np.ndarray, scores: np.ndarray, arrays: dict[str, np.ndarray]) -> FrozenSelections:
    """Freeze top cases by day/budget without receiving any label values."""
    daily = group_by_day(mask, scores, arrays)
    day_order = sorted(daily)
    return FrozenSelections(
        by_budget={budget: [rank_cases(daily[day], budget) for day in day_order] for budget in BUDGETS},
        eligible_cases_by_day=tuple(len(daily[day]) for day in day_order),
    )


def wilson_lower(successes: int, total: int) -> float | None:
    if total == 0:
        return None
    z = 1.959963984540054
    p = successes / total
    denom = 1 + z * z / total
    center = p + z * z / (2 * total)
    radius = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    return (center - radius) / denom


def average_precision(labels: np.ndarray, scores: np.ndarray) -> float | None:
    """Average precision with score ties treated as one threshold group."""
    positives = int(labels.sum())
    if positives == 0:
        return None
    order = np.argsort(-scores, kind="mergesort")
    sorted_scores = scores[order]
    sorted_labels = labels[order]
    true_positives = seen = 0
    area = 0.0
    index = 0
    while index < len(sorted_scores):
        end = index + 1
        while end < len(sorted_scores) and sorted_scores[end] == sorted_scores[index]:
            end += 1
        group_positive = int(sorted_labels[index:end].sum())
        true_positives += group_positive
        seen += end - index
        area += (group_positive / positives) * (true_positives / seen)
        index = end
    return area


def load_validation_labels(mapping_path: Path, start: int, end: int) -> np.ndarray:
    labels: list[int] = []
    with mapping_path.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream)
        if next(reader) != MAPPING_HEADER:
            raise ValueError("unexpected mapping header while reading validation labels")
        for event in range(end):
            try:
                row = next(reader)
            except StopIteration as exc:
                raise ValueError("mapping ended before validation labels were complete") from exc
            if event >= start:
                label = int(row[6])
                if label not in (0, 1):
                    raise ValueError(f"non-binary validation label at event {event}")
                labels.append(label)
    if len(labels) != end - start:
        raise ValueError("could not read complete validation label range")
    return np.asarray(labels, dtype=np.int8)


def _pattern_timestamp(text: str) -> int:
    parsed = datetime.strptime(text.strip(), "%Y/%m/%d %H:%M").replace(tzinfo=timezone.utc)
    return int(parsed.timestamp())


def load_validation_patterns(pattern_path: Path, raw_transactions_path: Path, arrays: dict[str, np.ndarray], start_ts: int, end_ts: int) -> tuple[dict[int, tuple[int, str]], dict[int, set[int]]]:
    """Exact-join supplied pattern rows whose timestamps fall in validation."""
    records: list[dict[str, object]] = []
    current_type: str | None = None
    ring_id = -1
    with pattern_path.open(encoding="utf-8", newline="") as stream:
        for line_no, line in enumerate(stream, 1):
            line = line.strip()
            match = BEGIN.search(line)
            if match:
                current_type = match.group(1)
                ring_id += 1
                continue
            if line.startswith("END LAUNDERING ATTEMPT"):
                current_type = None
                continue
            if current_type is None:
                continue
            fields = next(csv.reader([line]))
            if len(fields) != 11 or not fields[0][:4].isdigit():
                continue
            timestamp = _pattern_timestamp(fields[0])
            if start_ts <= timestamp <= end_ts:
                raw = tuple(value.strip() for value in fields)
                if raw[10] != "1":
                    raise ValueError(f"validation pattern record at line {line_no} is not positive")
                records.append({"raw": raw, "timestamp": timestamp, "ring": ring_id, "type": current_type})
    if not records:
        raise ValueError("no supplied pattern records fall in the validation timestamp interval")

    # Join on the ten non-label transaction attributes. The raw source
    # transaction label column is intentionally never inspected.
    required = Counter(record["raw"][:10] for record in records)
    found: dict[tuple[str, ...], list[int]] = defaultdict(list)
    with raw_transactions_path.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream)
        header = next(reader)
        if len(header) != 11:
            raise ValueError(f"expected 11 raw transaction fields, found {len(header)}")
        for source_pos, row in enumerate(reader):
            if len(row) != 11:
                continue
            key = tuple(value.strip() for value in row[:10])
            if key in required:
                found[key].append(source_pos)
    for raw, count in required.items():
        if len(found[raw]) != count:
            raise ValueError(f"exact pattern join failed: expected {count}, found {len(found[raw])}")

    source_to_local = arrays["source_to_local"]
    by_event: dict[int, tuple[int, str]] = {}
    rings: dict[int, set[int]] = defaultdict(set)
    cursors: dict[tuple[str, ...], deque[int]] = {key: deque(value) for key, value in found.items()}
    for record in records:
        source_pos = cursors[record["raw"][:10]].popleft()
        if source_pos not in source_to_local:
            raise ValueError(f"validation-time pattern source row {source_pos} is absent from validation mapping")
        local = int(source_to_local[source_pos])
        if int(arrays["timestamp"][local]) != int(record["timestamp"]):
            raise ValueError(f"pattern/mapping timestamp mismatch for validation event {local}")
        if local in by_event:
            raise ValueError(f"multiple pattern records map to validation event position {local}")
        by_event[local] = (int(record["ring"]), str(record["type"]))
        rings[int(record["ring"])].add(local)
    if len(by_event) != len(records):
        raise ValueError("validation pattern rows failed one-to-one event-position mapping")
    return by_event, rings


def evaluate_selection(
    chosen_by_day: list[list[ReviewCase]],
    arrays: dict[str, np.ndarray],
    labels: np.ndarray,
    by_event_pattern: dict[int, tuple[int, str]],
    ring_events: dict[int, set[int]],
    days: list[int],
    eligible_cases_by_day: tuple[int, ...],
) -> dict[str, object]:
    selected_cases = surfaced = positive_rows = positive_cases = repeat_cases = 0
    selected_sizes: list[int] = []
    selected_pattern: set[int] = set()
    pattern_type_hits: Counter[str] = Counter()
    seen_senders: set[int] = set()
    seen_receivers: set[int] = set()
    for day_index, cases in enumerate(chosen_by_day):
        for case in cases:
            selected_cases += 1
            members = np.asarray(case.members, dtype=np.int64)
            selected_sizes.append(int(members.size))
            positive = int(labels[members].sum())
            positive_rows += positive
            surfaced += int(members.size)
            positive_cases += int(positive > 0)
            case_senders = set(int(x) for x in arrays["from"][members])
            case_receivers = set(int(x) for x in arrays["to"][members])
            if seen_senders.intersection(case_senders) or seen_receivers.intersection(case_receivers):
                repeat_cases += 1
            seen_senders.update(case_senders)
            seen_receivers.update(case_receivers)
            for local in case.members:
                pattern = by_event_pattern.get(local)
                if pattern:
                    selected_pattern.add(local)
                    pattern_type_hits[pattern[1]] += 1
    positive_total = int(labels.sum())
    pattern_total_by_type: Counter[str] = Counter(kind for _, kind in by_event_pattern.values())
    total_rings = set(ring_events)
    selected_rings = {by_event_pattern[pos][0] for pos in selected_pattern}
    fully_covered_visible_rings = sum(events.issubset(selected_pattern) for events in ring_events.values())
    return {
        "daily_case_budget": None,
        "validation_days": len(days),
        "selected_cases": selected_cases,
        "selected_cases_per_day_max": max((len(items) for items in chosen_by_day), default=0),
        "eligible_cases_by_day": list(eligible_cases_by_day),
        "available_cases_total": int(sum(eligible_cases_by_day)),
        "available_cases_per_day_max": max(eligible_cases_by_day, default=0),
        "selected_candidate_transactions": surfaced,
        "transactions_per_selected_case_mean": surfaced / selected_cases if selected_cases else None,
        "selected_case_size_p50": float(np.percentile(selected_sizes, 50)) if selected_sizes else None,
        "selected_case_size_p90": float(np.percentile(selected_sizes, 90)) if selected_sizes else None,
        "selected_case_size_max": max(selected_sizes, default=0),
        "selected_labeled_positive_transactions": positive_rows,
        "validation_labeled_positive_transactions": positive_total,
        "transaction_precision": positive_rows / surfaced if surfaced else None,
        "transaction_precision_wilson_95_lower": wilson_lower(positive_rows, surfaced),
        "transaction_recall": positive_rows / positive_total if positive_total else None,
        "cases_with_positive": positive_cases,
        "case_hit_rate": positive_cases / selected_cases if selected_cases else None,
        "repeat_cases": repeat_cases,
        "repeat_case_rate": repeat_cases / selected_cases if selected_cases else None,
        "pattern_transactions_selected": len(selected_pattern),
        "pattern_transactions_in_validation": len(by_event_pattern),
        "pattern_transaction_recall": len(selected_pattern) / len(by_event_pattern) if by_event_pattern else None,
        "rings_with_any_selected_pattern_transaction": len(selected_rings),
        "validation_visible_rings": len(total_rings),
        "rings_any_coverage": len(selected_rings) / len(total_rings) if total_rings else None,
        "fully_covered_validation_visible_rings": int(fully_covered_visible_rings),
        "fully_covered_validation_visible_ring_rate": fully_covered_visible_rings / len(ring_events) if ring_events else None,
        "pattern_type": {
            name: {
                "selected_validation_pattern_transactions": int(pattern_type_hits[name]),
                "validation_pattern_transactions": int(count),
                "transaction_recall": pattern_type_hits[name] / count if count else None,
            }
            for name, count in sorted(pattern_total_by_type.items())
        },
        "case_selection_days_utc": days,
    }


def load_manifest(path: Path) -> tuple[dict[str, object], int, int, int, int]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    train = doc["split_ranges"]["train"]
    validation = doc["split_ranges"]["validation"]
    start, end = int(validation["event_time_position_start_inclusive"]), int(validation["event_time_position_end_exclusive"])
    if int(train["event_time_position_end_exclusive"]) != start:
        raise ValueError("train and validation split are not contiguous")
    return doc, start, end, int(validation["timestamp_start_inclusive"]), int(validation["timestamp_end_inclusive"])


def verify_protected_artifacts() -> tuple[dict[str, str], dict[str, str]]:
    ledger_path = ROOT / "event_time_v3/causal_transaction_attribute_ablation/amlsim_cross_generator/results/run_20261106/hash_ledger.json"
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    expected = ledger["protected_artifacts_after_sha256"]
    actual = {relative: sha256(ROOT / relative) for relative in sorted(expected)}
    mismatches = {path: (expected[path], actual[path]) for path in expected if actual[path] != expected[path]}
    if mismatches:
        raise ValueError(f"protected artifact baseline mismatch before analysis: {mismatches}")
    return actual, expected


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--signals-root", type=Path, required=True, help="directory containing window_24h, window_7d, window_30d")
    parser.add_argument("--out-dir", type=Path, required=True, help="new, non-existing result directory")
    args = parser.parse_args()
    if args.out_dir.exists():
        raise SystemExit(f"refusing to overwrite existing output directory: {args.out_dir}")
    args.out_dir.mkdir(parents=True)
    protected_before, protected_expected = verify_protected_artifacts()
    (args.out_dir / "protected_hashes_before.json").write_text(json.dumps(protected_before, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    release_statuses: dict[str, object] = {}
    for relative in ("event_time/release_status.json", "event_time_v2/release_status.json", "event_time_v3/release_status.json", "ml/release_status.json"):
        release = json.loads((ROOT / relative).read_text(encoding="utf-8"))
        if release.get("release_status") != "manual_review_only" or release.get("automated_actions_allowed") is not False:
            raise ValueError(f"unsafe release state found in {relative}")
        release_statuses[relative] = {"release_status": release["release_status"], "automated_actions_allowed": release["automated_actions_allowed"]}
    manifest_path = ROOT / "event_time_v3/split_manifest.json"
    mapping_path = ROOT / "event_time_v3/ordered_transactions.csv"
    arrays = None
    manifest, start, end, validation_ts_start, validation_ts_end = load_manifest(manifest_path)
    arrays = load_validation_context(mapping_path, start, end)

    # Read only validation feature rows; training rows are skipped and records
    # after validation-end-exclusive are not read.
    v1_scores = model_scores(ROOT / "event_time/ml_features.csv", ROOT / "event_time/lgbm_model.txt", V1_FEATURES, start, end, arrays["timestamp"])
    v3_scores = model_scores(ROOT / "event_time_v3/ml_features.csv", ROOT / "event_time_v3/lgbm_model.txt", V3_FEATURES, start, end, arrays["timestamp"])

    window_signals: dict[str, dict[str, np.ndarray]] = {}
    for name in WINDOWS:
        window_signals[name] = load_window_signals(args.signals_root / f"window_{name}" / "signals.csv", arrays, start, end)

    # Candidate masks and scores contain no labels. Freeze all case membership,
    # ordering, and budget selections before opening validation labels/patterns.
    frozen: dict[str, dict[str, FrozenSelections]] = {}
    for window_name, signals in window_signals.items():
        rankers = {
            "two_signal_rules": (signals["two_mask"], signals["two_score"]),
            "one_signal_rules": (signals["one_mask"], signals["one_score"]),
            "motif_focused": (signals["motif_mask"], signals["motif_score"]),
            "ml_v1_score": (np.ones(end - start, dtype=np.bool_), v1_scores),
            "ml_v3_score": (np.ones(end - start, dtype=np.bool_), v3_scores),
        }
        frozen[window_name] = {name: freeze_selections(mask, scores, arrays) for name, (mask, scores) in rankers.items()}

    labels = load_validation_labels(mapping_path, start, end)
    if int(labels.sum()) != int(manifest["split_ranges"]["validation"]["positive_count"]):
        raise ValueError("validation positive count differs from the split manifest")
    by_event_pattern, ring_events = load_validation_patterns(
        ROOT / "HI-Small_Patterns.txt", ROOT / "HI-Small_Trans.csv", arrays,
        validation_ts_start, validation_ts_end,
    )
    for local in by_event_pattern:
        if labels[local] != 1:
            raise ValueError(f"exactly joined validation pattern event {local + start} is not labeled positive")

    model_validation_metrics = {
        "v1_average_precision": average_precision(labels, v1_scores),
        "v3_average_precision": average_precision(labels, v3_scores),
        "positive_prevalence": float(labels.mean()),
        "interpretation": "validation ranking metrics for frozen saved scores; exploratory only and not threshold selection",
    }

    days = [int(day) for day in np.unique(arrays["day"])]
    results: dict[str, object] = {}
    for window_name, rankers in frozen.items():
        window_results: dict[str, object] = {}
        for method, selections in rankers.items():
            method_budgets: dict[str, object] = {}
            for budget, daily in selections.by_budget.items():
                metric = evaluate_selection(daily, arrays, labels, by_event_pattern, ring_events, days, selections.eligible_cases_by_day)
                metric["daily_case_budget"] = budget
                method_budgets[str(budget)] = metric
            window_results[method] = {
                "selection_uses_labels": False,
                "case_score": "maximum member transaction score",
                "tie_break": ["score descending", "earliest timestamp ascending", "source-row position ascending", "stable event position ascending"],
                "budgets": method_budgets,
            }
        results[window_name] = window_results

    def compare_with_baseline(base_budgets: dict[str, object], candidate_budgets: dict[str, object]) -> dict[str, object]:
        details: dict[str, object] = {}
        for budget in BUDGETS:
            key = str(budget)
            base, candidate = base_budgets[key], candidate_budgets[key]
            base_precision, candidate_precision = base["transaction_precision"], candidate["transaction_precision"]
            maintained = base_precision is not None and candidate_precision is not None and candidate_precision >= base_precision
            base_coverages = [base[name] for name in ("pattern_transaction_recall", "rings_any_coverage", "fully_covered_validation_visible_ring_rate")]
            candidate_coverages = [candidate[name] for name in ("pattern_transaction_recall", "rings_any_coverage", "fully_covered_validation_visible_ring_rate")]
            improved = any(c is not None and b is not None and c > b for b, c in zip(base_coverages, candidate_coverages))
            details[key] = {
                "improved_pattern_or_ring_coverage": bool(improved),
                "labeled_precision_maintained": bool(maintained),
                "meets_development_comparison": bool(improved and maintained),
                "precision_delta": candidate_precision - base_precision if candidate_precision is not None and base_precision is not None else None,
                "pattern_transaction_recall_delta": candidate["pattern_transaction_recall"] - base["pattern_transaction_recall"] if candidate["pattern_transaction_recall"] is not None and base["pattern_transaction_recall"] is not None else None,
                "rings_any_coverage_delta": candidate["rings_any_coverage"] - base["rings_any_coverage"] if candidate["rings_any_coverage"] is not None and base["rings_any_coverage"] is not None else None,
            }
        return details

    same_window_comparisons: dict[str, object] = {}
    current_24h_baseline = results["24h"]["two_signal_rules"]["budgets"]
    current_baseline_comparisons: dict[str, object] = {}
    for window_name, methods in results.items():
        same_base = methods["two_signal_rules"]["budgets"]
        same_window_comparisons[window_name] = {
            method: compare_with_baseline(same_base, result["budgets"])
            for method, result in methods.items() if method != "two_signal_rules"
        }
        current_baseline_comparisons[window_name] = {
            method: compare_with_baseline(current_24h_baseline, result["budgets"])
            for method, result in methods.items() if not (window_name == "24h" and method == "two_signal_rules")
        }

    files = [
        mapping_path, manifest_path, ROOT / "HI-Small_Clean.csv", ROOT / "HI-Small_Trans.csv", ROOT / "HI-Small_Patterns.txt",
        ROOT / "event_time/ml_features.csv", ROOT / "event_time/lgbm_model.txt", ROOT / "event_time/lgbm_threshold.txt",
        ROOT / "event_time_v3/ml_features.csv", ROOT / "event_time_v3/lgbm_model.txt", ROOT / "event_time_v3/lgbm_threshold.txt",
        ROOT / "event_time/release_status.json", ROOT / "event_time_v2/release_status.json",
        ROOT / "event_time_v3/release_status.json", ROOT / "ml/release_status.json",
    ]
    hashes = {str(path.relative_to(ROOT)): sha256(path) for path in files}
    protected_after, _ = verify_protected_artifacts()
    if protected_before != protected_after or protected_after != protected_expected:
        raise ValueError("protected artifact hashes changed during the analysis")
    (args.out_dir / "protected_hashes_after.json").write_text(json.dumps(protected_after, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    study_source_files = [
        Path(__file__), Path(__file__).parent / "test_analyze.py", Path(__file__).parent / "README.md",
        Path(__file__).parent / "cmd/windowreplay/main.go", Path(__file__).parent / "cmd/windowreplay/main_test.go",
        ROOT / "internal/detectors/cycles.go", ROOT / "internal/detectors/cycles_test.go",
    ]
    signal_hashes = {
        name: sha256(args.signals_root / f"window_{name}" / "signals.csv")
        for name in WINDOWS
    }
    doc = {
        "analysis": "isolated temporal graph-window sensitivity and connected-review-case ranking; exploratory development analysis",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "windows_seconds": WINDOWS,
        "split": {"name": "validation", "event_time_positions": [start, end], "rows": end - start, "timestamp_bounds_inclusive": [validation_ts_start, validation_ts_end], "positive_transactions": int(labels.sum()), "days_utc": days},
        "daily_case_budgets": list(BUDGETS),
        "selection_policy": "Same-UTC-day connected cases; same-role sender/sender or receiver/receiver links are transitive; each case ranks by maximum label-free member score; tie-break by earliest time, source row, then event position.",
        "signal_policy": {
            "two_signal_rules": "candidate when either endpoint has at least two existing account-rule signals",
            "one_signal_rules": "counterfactual candidate when either endpoint has one or more existing account-rule signals",
            "motif_focused": "union of one-signal rule candidates and bounded temporal cycle/chain candidates; temporal reason codes receive fixed, label-free ranking priority",
            "ml_v1_score": "all validation transactions ranked by the frozen saved v1 LightGBM score; saved threshold is not used or changed",
            "ml_v3_score": "all validation transactions ranked by the frozen saved v3 LightGBM score; saved threshold is not used or changed",
        },
        "label_boundary": {
            "ranking_and_case_selection_use_labels": False,
            "validation_labels_read_after_selections_frozen": True,
            "confirmation_transaction_rows_or_labels_loaded": False,
            "test_split_row_loop_boundary": "mapping/features/replay iteration stops at validation-end-exclusive and does not request the first test row",
            "pattern_file_prefilter": "timestamps and BEGIN markers are scanned to retain validation-interval patterns; outside-interval pattern labels and transaction outcomes are never accessed",
            "raw_source_join": "the 11th source label field is never read; exact source matching uses the ten non-label transaction attributes",
            "input_hashing": "whole-file SHA-256 is integrity metadata only; it is not used in selection or metrics",
            "confirmation_use": "none; validation is development evidence, not independent confirmation",
            "pattern_metrics": "exact raw transaction join restricted to supplied pattern rows whose timestamps lie inside the validation interval; ring completeness means all validation-visible pattern transactions for that ring only",
        },
        "signal_replay": {name: json.loads((args.signals_root / f"window_{name}" / "summary.json").read_text(encoding="utf-8")) for name in WINDOWS},
        "signal_file_sha256": signal_hashes,
        "exact_pattern_join": {"validation_pattern_transactions": len(by_event_pattern), "validation_visible_rings": len(ring_events), "unique_validation_event_positions": len(by_event_pattern), "pattern_types": sorted({kind for _, kind in by_event_pattern.values()})},
        "frozen_model_validation_ranking_metrics": model_validation_metrics,
        "models": {
            "v1": {"model": "event_time/lgbm_model.txt", "model_sha256": hashes["event_time/lgbm_model.txt"], "threshold": float((ROOT / "event_time/lgbm_threshold.txt").read_text().strip()), "threshold_used_for_ranking": False},
            "v3": {"model": "event_time_v3/lgbm_model.txt", "model_sha256": hashes["event_time_v3/lgbm_model.txt"], "threshold": float((ROOT / "event_time_v3/lgbm_threshold.txt").read_text().strip()), "threshold_used_for_ranking": False},
        },
        "protected_input_hashes": hashes,
        "protected_artifact_hashes_before": protected_before,
        "protected_artifact_hashes_after": protected_after,
        "protected_artifacts_unchanged": protected_before == protected_after,
        "release_statuses": release_statuses,
        "study_source_hashes": {str(path.relative_to(ROOT)): sha256(path) for path in study_source_files},
        "comparisons_to_same_window_two_signal_baseline": same_window_comparisons,
        "comparisons_to_current_24h_two_signal_baseline": current_baseline_comparisons,
        "results_by_window": results,
        "release_status": "manual_review_only",
        "automated_actions_allowed": False,
        "interpretation_limits": [
            "All reported label and pattern metrics use the already examined validation period and are exploratory; no independent confirmation is claimed.",
            "The 7-day and 30-day variants use the same path-hop, branching, per-event work, and amount-conservation bounds as the 24-hour detector; increasing a time window does not remove those bounds.",
            "Case budgets measure connected review cases per UTC day, not individual transactions; a case can contain many transactions.",
            "Model rankings are frozen v1/v3 scores from their existing feature pipelines and do not change when detector graph windows change.",
            "Pattern ring any/full metrics describe only exact-joined pattern transactions visible inside validation, not entire rings that may cross the split boundary.",
        ],
    }
    json_path = args.out_dir / "report.json"
    json_path.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown_path = args.out_dir / "report.md"
    csv_path = args.out_dir / "budget_summary.csv"
    write_markdown(doc, markdown_path)
    write_csv(doc, csv_path)
    output_hashes = {
        path.name: sha256(path)
        for path in (json_path, markdown_path, csv_path, args.out_dir / "protected_hashes_before.json", args.out_dir / "protected_hashes_after.json")
    }
    ledger = {
        "protected_artifacts_before_sha256": protected_before,
        "protected_artifacts_after_sha256": protected_after,
        "protected_artifacts_unchanged": protected_before == protected_after,
        "study_source_sha256": doc["study_source_hashes"],
        "signal_csv_sha256": signal_hashes,
        "result_files_sha256": output_hashes,
    }
    (args.out_dir / "hash_ledger.json").write_text(json.dumps(ledger, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return


def write_markdown(doc: dict[str, object], path: Path) -> None:
    lines = [
        "# Temporal graph-window sensitivity study", "",
        "This is a validation-only development analysis. It is not a new independent confirmation and does not change any saved model, threshold, feature, alert, or release artifact.", "",
        f"Validation rows: {doc['split']['rows']:,}; positives: {doc['split']['positive_transactions']:,}; UTC days: {len(doc['split']['days_utc'])}; exact-joined validation pattern transactions: {doc['exact_pattern_join']['validation_pattern_transactions']:,}.", "",
        "## Results at connected review-case budgets", "",
        "Precision/recall are transaction-level within the transactions contained in selected connected cases. Pattern/ring metrics use only exact-joined pattern transactions in the validation interval.", "",
        "| Window | Method | Cases/day | Selected cases | Transactions reviewed | Precision | Recall | Pattern-row recall | Rings any | Rings fully covered (validation-visible) | Case size p90 | Repeat cases |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for window, methods in doc["results_by_window"].items():
        for method, result in methods.items():
            for budget, metric in result["budgets"].items():
                pct = lambda value: "n/a" if value is None else f"{value:.2%}"
                lines.append(
                    f"| {window} | {method} | {budget} | {metric['selected_cases']:,} | {metric['selected_candidate_transactions']:,} | "
                    f"{pct(metric['transaction_precision'])} | {pct(metric['transaction_recall'])} | {pct(metric['pattern_transaction_recall'])} | "
                    f"{metric['rings_with_any_selected_pattern_transaction']}/{metric['validation_visible_rings']} ({pct(metric['rings_any_coverage'])}) | "
                    f"{metric['fully_covered_validation_visible_rings']} ({pct(metric['fully_covered_validation_visible_ring_rate'])}) | "
                    f"{metric['selected_case_size_p90'] if metric['selected_case_size_p90'] is not None else 'n/a'} | {metric['repeat_cases']:,} |"
                )
    lines += [
        "", "## Candidate pools and search bounds", "",
        "| Window | One-signal rows | Two-signal rows | Temporal cycle/chain rows | Motif-union rows | Branching-cap hits | Work-budget exhaustions |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for window, summary in doc["signal_replay"].items():
        counters = summary["validation_temporal_search"]
        lines.append(
            f"| {window} | {summary['one_signal_candidates']:,} | {summary['two_signal_candidates']:,} | {summary['temporal_candidates']:,} | "
            f"{summary['motif_union_candidates']:,} | {counters['branching_limit_hits']:,} | {counters['work_budget_exhaustions']:,} |"
        )
    model_metrics = doc["frozen_model_validation_ranking_metrics"]
    lines += [
        "", "## Frozen ML ranking scores", "",
        f"The frozen v1 score average precision on validation was {model_metrics['v1_average_precision']:.5f}; v3 was {model_metrics['v3_average_precision']:.5f}. Validation positive prevalence was {model_metrics['positive_prevalence']:.3%}. These are exploratory ranking metrics, not confirmation and not threshold selection.",
    ]
    lines += ["", "## Comparison against the current 24-hour baseline", ""]
    qualifying = []
    for window, methods in doc["comparisons_to_current_24h_two_signal_baseline"].items():
        for method, budgets in methods.items():
            for budget, detail in budgets.items():
                if detail["meets_development_comparison"]:
                    qualifying.append(f"{method} at {window}, {budget} cases/day")
    if qualifying:
        lines.append("Methods with higher validation pattern/ring coverage and no lower labeled precision than the current 24-hour two-signal rules at the same case budget: " + "; ".join(qualifying) + ".")
    else:
        lines.append("No method/window/budget combination improved validation pattern or ring coverage while maintaining or improving labeled precision versus the current 24-hour two-signal baseline.")
    lines += ["", "Same-window comparisons are separately available in `report.json` to isolate the effect of ranking method within each graph window."]
    lines += [
        "", "## Guardrails and interpretation", "",
        "- The saved v1/v3 model scores and thresholds are frozen. Thresholds are not used for the capacity ranking, and no threshold was selected from validation.",
        "- The validation labels were opened only after candidate membership, case grouping, ranking, and daily-budget selections had been frozen.",
        "- Mapping and feature readers stop exactly at validation-end-exclusive; they do not request the first confirmation/test row. Validation findings are development evidence only.",
        "- The 7-day and 30-day detector variants keep the original five-hop maximum, branching cap, per-transaction work budget, and amount-conservation tolerances.",
        "- Ring completeness means all pattern transactions for that ring that are visible inside validation; it does not claim full-ring coverage across split boundaries.",
        "- Every release remains `manual_review_only`; automated actions remain disabled.",
        "", "## Reproducibility", "",
        "Machine-readable metrics, exact joins, and input hashes are in `report.json`; the compact budget table is in `budget_summary.csv`. Signal files and their counters are stored next to this report in the separate `signals/` run directory.",
        "", "### Input SHA-256", "",
        "| File | SHA-256 |", "|---|---|",
    ]
    lines.extend(f"| `{path}` | `{digest}` |" for path, digest in sorted(doc["protected_input_hashes"].items()))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_csv(doc: dict[str, object], path: Path) -> None:
    fields = ["window", "method", "cases_per_day", "selected_cases", "reviewed_transactions", "precision", "precision_wilson95_lower", "recall", "pattern_transaction_recall", "rings_any_coverage", "visible_ring_full_coverage", "case_size_p50", "case_size_p90", "repeat_cases"]
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for window, methods in doc["results_by_window"].items():
            for method, result in methods.items():
                for budget, metric in result["budgets"].items():
                    writer.writerow({
                        "window": window, "method": method, "cases_per_day": budget,
                        "selected_cases": metric["selected_cases"], "reviewed_transactions": metric["selected_candidate_transactions"],
                        "precision": metric["transaction_precision"], "precision_wilson95_lower": metric["transaction_precision_wilson_95_lower"],
                        "recall": metric["transaction_recall"], "pattern_transaction_recall": metric["pattern_transaction_recall"],
                        "rings_any_coverage": metric["rings_any_coverage"], "visible_ring_full_coverage": metric["fully_covered_validation_visible_ring_rate"],
                        "case_size_p50": metric["selected_case_size_p50"], "case_size_p90": metric["selected_case_size_p90"], "repeat_cases": metric["repeat_cases"],
                    })


if __name__ == "__main__":
    main()
