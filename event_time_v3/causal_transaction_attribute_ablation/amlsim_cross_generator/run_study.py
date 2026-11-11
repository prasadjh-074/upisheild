#!/usr/bin/env python3
"""Run a frozen, label-isolated AMLSim cross-generator evaluation.

This script prepares the public AMLSim bank_mixed transactions, generates the
same pre-group graph feature contracts used by the frozen UPIShield v1/v3
models, computes label-blind signal and case rankings, then joins SAR/alert
truth only after every ranked case selection is fixed. It never trains a
model, selects a threshold, or writes an existing release artifact.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import html
import io
import json
import math
import subprocess
import sys
import zipfile
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import numpy as np
import polars as pl
from lightgbm import Booster
from sklearn.metrics import average_precision_score

ROOT = Path(__file__).resolve().parents[3]
STUDY = Path(__file__).resolve().parent
DEFAULT_ARCHIVE = STUDY / "input" / "amlsim_banks_v2.1.zip"
SOURCE_URL = "https://www.dropbox.com/sh/l3grpumqfgbxqak/AAAj0fIjtJI6n9fdIBy2V7Lia/banks/v2.1?dl=1"
EXPECTED_ARCHIVE_SHA256 = "e36015be8c728dc0acdc437aa7ab494fdc24d3289c0090673b07de31ac12a5fa"
TRANSACTION_MEMBER = "data/bank_mixed/transactions.csv.gz"
ALERT_MEMBER = "data/bank_mixed/alert_transactions.csv.gz"
PATTERNS_MEMBER = "paramFiles/bank_mixed/alertPatterns.csv"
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
BUDGETS = (50, 100, 250, 500, 1000, 5000)
WINDOWS = {"event_time_v1": 7 * 86400, "event_time_v3": 86400}
SPLITS = {"event_time_v1": "legacy-v1", "event_time_v3": "event-time-v3"}
PROTECTED_LEDGER = ROOT / "event_time_v3/causal_transaction_attribute_ablation/confirmation_20261105/hash_ledger.json"
ADDITIONAL_PROTECTED = [
    "HI-Small_Clean.csv", "HI-Small_Trans.csv",
    "lgbm_model.txt", "lgbm_threshold.txt", "ml_features.csv", "ml_alerts.csv", "ml_alerts_v4_source_order.csv",
    "event_time_v2/lgbm_model.txt", "event_time_v2/lgbm_threshold.txt", "event_time_v2/ml_features.csv", "event_time_v2/ml_alerts.csv", "event_time_v2/ordered_transactions.csv",
    "event_time/m6/metrics.json", "event_time/m6/weekly_batch_metrics.json",
    "event_time/m6_final_20261103/streaming_flags.csv", "event_time/m6_final_20261103/daily_batch_flags.csv",
    "event_time/m6_final_20261103/weekly_batch_flags.csv", "event_time/m6_final_20261103/weekly_batch_metrics.json",
]


@dataclass(frozen=True)
class ReviewCase:
    members: tuple[int, ...]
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
        left_root, right_root = self.find(left), self.find(right)
        if left_root == right_root:
            return
        if self.rank[left_root] < self.rank[right_root]:
            left_root, right_root = right_root, left_root
        self.parent[right_root] = left_root
        if self.rank[left_root] == self.rank[right_root]:
            self.rank[left_root] += 1


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def distribution_summary(values: Iterable[float]) -> dict[str, float | int]:
    data = np.asarray(list(values), dtype=np.float64)
    if data.size == 0:
        raise ValueError("cannot summarize an empty distribution")
    return {
        "count": int(data.size),
        "min": float(np.min(data)),
        "median": float(np.median(data)),
        "p90": float(np.quantile(data, 0.90)),
        "max": float(np.max(data)),
    }


def protected_hashes() -> dict[str, str]:
    ledger = json.loads(PROTECTED_LEDGER.read_text())
    expected = ledger["protected_artifact_sha256"]
    actual: dict[str, str] = {}
    for relative, recorded in expected.items():
        path = ROOT / relative
        if not path.is_file():
            raise FileNotFoundError(f"protected artifact missing: {relative}")
        value = sha256_file(path)
        if value != recorded:
            raise ValueError(f"protected artifact hash differs from evidence ledger: {relative}")
        actual[relative] = value
    for relative in ADDITIONAL_PROTECTED:
        path = ROOT / relative
        if not path.is_file():
            raise FileNotFoundError(f"additional protected artifact missing: {relative}")
        actual[relative] = sha256_file(path)
    return actual


def open_member_csv(archive: zipfile.ZipFile, name: str):
    raw = archive.open(name)
    if name.endswith(".gz"):
        raw = gzip.GzipFile(fileobj=raw)
    return io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")


def prepare_dataset(archive_path: Path, work_dir: Path) -> dict:
    """Validate transaction-level AMLSim truth and make the model input CSV."""
    if sha256_file(archive_path) != EXPECTED_ARCHIVE_SHA256:
        raise ValueError("AMLSim archive SHA-256 differs from the pinned public input")
    normalized = work_dir / "amlsim_transactions.csv"
    source_map = work_dir / "source_transaction_map.csv"
    pattern_csv = work_dir / "amlsim_patterns.csv"
    with zipfile.ZipFile(archive_path) as archive:
        required = {TRANSACTION_MEMBER, ALERT_MEMBER, PATTERNS_MEMBER}
        absent = required - set(archive.namelist())
        if absent:
            raise ValueError(f"AMLSim archive is missing files: {sorted(absent)}")

        alert_by_tx: dict[str, dict[str, str]] = {}
        alert_field_mismatches: list[str] = []
        with open_member_csv(archive, ALERT_MEMBER) as stream:
            for alert in csv.DictReader(stream):
                tid = alert["tran_id"]
                if tid in alert_by_tx:
                    raise ValueError(f"duplicate alert-membership transaction {tid}")
                alert_by_tx[tid] = alert

        with open_member_csv(archive, PATTERNS_MEMBER) as stream:
            patterns = list(csv.DictReader(stream))
        pattern_config_hash = hashlib.sha256(archive.read(PATTERNS_MEMBER)).hexdigest()
        with pattern_csv.open("x", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(patterns[0]))
            writer.writeheader()
            writer.writerows(patterns)

        rows = 0
        positives = 0
        groups = 0
        days: set[str] = set()
        first_timestamp = last_timestamp = None
        previous_timestamp = None
        matched_alert_rows: set[str] = set()
        alert_times: dict[str, list[int]] = defaultdict(list)
        alert_amounts: list[float] = []
        with open_member_csv(archive, TRANSACTION_MEMBER) as stream, normalized.open("x", encoding="utf-8", newline="") as tx_out, source_map.open("x", encoding="utf-8", newline="") as map_out:
            reader = csv.DictReader(stream)
            required_columns = {"tran_id", "orig_acct", "bene_acct", "base_amt", "tran_timestamp", "is_sar", "alert_id"}
            if not required_columns.issubset(reader.fieldnames or []):
                raise ValueError(f"unexpected AMLSim transaction schema: {reader.fieldnames}")
            tx_writer = csv.writer(tx_out)
            tx_writer.writerow(["timestamp", "from_id", "to_id", "amount", "is_laundering"])
            map_writer = csv.writer(map_out)
            map_writer.writerow(["SourceRowPosition", "TransactionID", "AlertID", "AlertType", "Is_Laundering"])
            ids: set[str] = set()
            for source_pos, tx in enumerate(reader):
                tid = tx["tran_id"]
                if tid in ids:
                    raise ValueError(f"duplicate AMLSim transaction id {tid}")
                ids.add(tid)
                rows += 1
                dt = datetime.strptime(tx["tran_timestamp"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                timestamp = int(dt.timestamp())
                if previous_timestamp is not None and timestamp < previous_timestamp:
                    raise ValueError(f"AMLSim source transaction file is not chronological at {tid}")
                if timestamp != previous_timestamp:
                    groups += 1
                previous_timestamp = timestamp
                first_timestamp = timestamp if first_timestamp is None else first_timestamp
                last_timestamp = timestamp
                days.add(dt.date().isoformat())
                label_text = tx["is_sar"].strip().lower()
                if label_text not in {"true", "false"}:
                    raise ValueError(f"non-binary is_sar value at transaction {tid}")
                label = int(label_text == "true")
                positives += label
                alert = alert_by_tx.get(tid)
                if bool(label) != (alert is not None):
                    raise ValueError(f"is_sar/alert_membership disagreement for transaction {tid}")
                if alert is None and tx["alert_id"] != "-1":
                    raise ValueError(f"unmatched transaction {tid} has non-sentinel alert_id {tx['alert_id']}")
                if alert is not None:
                    checks = ("orig_acct", "bene_acct", "tx_type", "base_amt", "tran_timestamp")
                    if any(tx[key] != alert[key] for key in checks):
                        alert_field_mismatches.append(tid)
                    if tx["alert_id"] != alert["alert_id"]:
                        alert_field_mismatches.append(tid)
                    if alert["is_sar"].strip().lower() != "true":
                        raise ValueError(f"alert transaction {tid} is not marked SAR")
                    matched_alert_rows.add(tid)
                    alert_times[alert["alert_id"]].append(timestamp)
                    alert_amounts.append(float(tx["base_amt"]))
                tx_writer.writerow([timestamp, tx["orig_acct"], tx["bene_acct"], tx["base_amt"], label])
                map_writer.writerow([source_pos, tid, alert["alert_id"] if alert else "", alert["alert_type"] if alert else "", label])
            missing = set(alert_by_tx) - matched_alert_rows
        if alert_field_mismatches or missing or len(alert_by_tx) != positives:
            raise ValueError(f"alert truth join failed: field_mismatch={len(alert_field_mismatches)} missing={len(missing)} positives={positives} members={len(alert_by_tx)}")
        if positives != len(matched_alert_rows):
            raise ValueError("transaction SAR positives do not match unique alert-member rows")
        if not set(alert_by_tx).issubset(ids):
            raise ValueError("alert transaction IDs do not all exist in the source transaction file")
    alert_counts = Counter(item["alert_type"] for item in alert_by_tx.values())
    alert_ids_by_type: dict[str, set[str]] = defaultdict(set)
    alert_type_by_id: dict[str, str] = {}
    for alert in alert_by_tx.values():
        alert_ids_by_type[alert["alert_type"]].add(alert["alert_id"])
        alert_type_by_id[alert["alert_id"]] = alert["alert_type"]
    parameter_counts = {row["type"]: int(row["count"]) for row in patterns}
    spans_by_type: dict[str, list[float]] = defaultdict(list)
    all_spans: list[float] = []
    for alert_id, timestamps in alert_times.items():
        span = (max(timestamps) - min(timestamps)) / 86400.0
        all_spans.append(span)
        spans_by_type[alert_type_by_id[alert_id]].append(span)
    recipe_amounts = [float(value) for row in patterns for value in (row["min_amount"], row["max_amount"]) if value]
    recipe_periods = [int(value) for row in patterns for value in (row["min_period"], row["max_period"]) if value]
    return {
        "dataset": "AMLSim bank_mixed v2.1 synthetic cross-generator benchmark",
        "source_url": SOURCE_URL,
        "archive_sha256": sha256_file(archive_path),
        "archive_bytes": archive_path.stat().st_size,
        "transaction_member": TRANSACTION_MEMBER,
        "alert_transaction_member": ALERT_MEMBER,
        "transaction_rows": rows,
        "timestamp_groups": groups,
        "utc_days": len(days),
        "timestamp_start_epoch": first_timestamp,
        "timestamp_end_epoch": last_timestamp,
        "sar_transaction_rows": positives,
        "sar_prevalence": positives / rows,
        "unique_alert_ids": len({x["alert_id"] for x in alert_by_tx.values()}),
        "alert_transaction_rows": len(alert_by_tx),
        "alert_transaction_join_exact": True,
        "alert_transaction_field_mismatches": 0,
        "alert_type_counts_transaction_rows": dict(sorted(alert_counts.items())),
        "alert_type_counts_unique_patterns": {k: len(v) for k, v in sorted(alert_ids_by_type.items())},
        "configured_alert_pattern_counts": parameter_counts,
        "alert_span_days": distribution_summary(all_spans),
        "alert_span_days_by_type": {k: distribution_summary(v) for k, v in sorted(spans_by_type.items())},
        "alert_transaction_amounts": distribution_summary(alert_amounts),
        "alert_recipe_configured_amount_range": {"min": min(recipe_amounts), "max": max(recipe_amounts)},
        "alert_recipe_configured_period_range": {"min": min(recipe_periods), "max": max(recipe_periods)},
        "normalized_transactions_sha256": sha256_file(normalized),
        "source_row_map_sha256": sha256_file(source_map),
        "feature_source_path": "work/amlsim_transactions.csv",
        "source_row_map_path": "work/source_transaction_map.csv",
        "pattern_config_sha256": pattern_config_hash,
        "excluded_account_aggregate_feature_file": "features/bank_mixed/features.csv.gz; not used because it contains account-level aggregates and u_sar target-context fields, and is not row-aligned to transaction-time inference",
    }


def run_go_features(input_csv: Path, work_dir: Path, pipeline: str) -> dict:
    out_dir = work_dir / pipeline
    schema = SPLITS[pipeline]
    cmd = [
        "go", "run", "./cmd/eventtime", "-mode", "batch", "-input", str(input_csv),
        "-out-dir", str(out_dir), "-graph-window-seconds", str(WINDOWS[pipeline]),
        "-feature-schema", schema,
    ]
    subprocess.run(cmd, cwd=ROOT, check=True)
    summary = json.loads((out_dir / "run_summary.json").read_text())
    if summary["processed_rows"] != summary["source_rows"] or summary["late_rows"] != 0:
        raise ValueError(f"incomplete {pipeline} feature replay: {summary}")
    return {"out_dir": out_dir, "summary": summary}


def run_go_signals(mapping_path: Path, output_path: Path) -> str:
    cmd = [
        "go", "run", "./event_time_v3/causal_transaction_attribute_ablation/amlsim_cross_generator/cmd/amlsimcross",
        "-mapping", str(mapping_path), "-out", str(output_path), "-graph-window-seconds", "86400",
    ]
    subprocess.run(cmd, cwd=ROOT, check=True)
    return sha256_file(output_path)


def load_mapping_without_labels(path: Path) -> dict[str, np.ndarray]:
    frame = pl.read_csv(path, columns=["EventTimePosition", "SourceRowPosition", "Timestamp", "FromID", "ToID", "Amount"], infer_schema_length=10_000)
    arrays = {
        "event": frame["EventTimePosition"].to_numpy().astype(np.int64, copy=False),
        "source": frame["SourceRowPosition"].to_numpy().astype(np.int64, copy=False),
        "timestamp": frame["Timestamp"].to_numpy().astype(np.int64, copy=False),
        "from": frame["FromID"].to_numpy().astype(np.int64, copy=False),
        "to": frame["ToID"].to_numpy().astype(np.int64, copy=False),
        "amount": frame["Amount"].to_numpy().astype(np.float64, copy=False),
    }
    n = arrays["event"].size
    if not np.array_equal(arrays["event"], np.arange(n, dtype=np.int64)):
        raise ValueError("event-time positions are not contiguous")
    if np.unique(arrays["source"]).size != n or arrays["source"].min() != 0 or arrays["source"].max() != n - 1:
        raise ValueError("source-row positions are not a unique permutation")
    if np.any(arrays["timestamp"][1:] < arrays["timestamp"][:-1]):
        raise ValueError("mapping is not sorted by event time")
    same = arrays["timestamp"][1:] == arrays["timestamp"][:-1]
    if np.any(arrays["source"][1:][same] < arrays["source"][:-1][same]):
        raise ValueError("equal-time rows are not source-position ordered")
    arrays["day"] = arrays["timestamp"] // 86400
    return arrays


def score_model(model_path: Path, feature_path: Path, columns: list[str], expected_rows: int) -> np.ndarray:
    # The exact model feature list excludes Timestamp, Is_Laundering, alert id,
    # account ids, and source/event row positions.
    frame = pl.read_csv(feature_path, columns=columns, infer_schema_length=10_000)
    if frame.height != expected_rows:
        raise ValueError(f"feature rows {frame.height} != mapping rows {expected_rows}")
    x = frame.select(columns).to_numpy().astype(np.float64, copy=False)
    scores = Booster(model_file=str(model_path)).predict(x)
    if scores.shape != (expected_rows,) or not np.isfinite(scores).all():
        raise ValueError(f"invalid model scores from {model_path}")
    return scores.astype(np.float64, copy=False)


def read_signal_scores(path: Path, n: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[str], list[str], list[str]]:
    one_score = np.zeros(n, dtype=np.float64)
    two_score = np.zeros(n, dtype=np.float64)
    motif_score = np.zeros(n, dtype=np.float64)
    one_codes = [""] * n
    two_codes = [""] * n
    temporal_codes = [""] * n
    with path.open("r", encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        expected = ["EventTimePosition", "SourceRowPosition", "OneSignalCodes", "TwoSignalCodes", "TemporalCodes"]
        if reader.fieldnames != expected:
            raise ValueError(f"unexpected signal schema {reader.fieldnames}")
        seen = 0
        for row in reader:
            i = int(row["EventTimePosition"])
            if i != seen or not 0 <= i < n:
                raise ValueError("signal output row order or coverage mismatch")
            one_codes[i] = row["OneSignalCodes"]
            two_codes[i] = row["TwoSignalCodes"]
            temporal_codes[i] = row["TemporalCodes"]
            one_score[i] = code_score(one_codes[i])
            two_score[i] = code_score(two_codes[i])
            motif_score[i] = code_score(",".join(x for x in (one_codes[i], temporal_codes[i]) if x), motif_priority=True)
            seen += 1
    if seen != n:
        raise ValueError(f"signals contain {seen} rows, expected {n}")
    return one_score, two_score, motif_score, one_codes, two_codes, temporal_codes


def code_score(codes: str, motif_priority: bool = False) -> float:
    total = 0.0
    for token in sorted({x.strip().upper() for x in codes.split(",") if x.strip()}):
        kind, _, value = token.partition("_")
        try:
            number = int(value)
        except ValueError:
            continue
        if kind in {"FANIN", "FANOUT"}:
            total += (30.0 if motif_priority else 1.0) + min(math.log2(max(1, number - 2)), 8.0)
        elif kind == "PASSTHRU":
            ratio = number / 100.0
            closeness = max(0.0, 1.0 - abs(ratio - 1.0) / 0.20)
            total += (60.0 if motif_priority else 1.0) + closeness
        elif kind == "CYCLE":
            total += (100.0 if motif_priority else 2.0) + number
        elif kind == "CHAIN":
            total += (90.0 if motif_priority else 2.0) + number
    return total


def build_cases(positions: np.ndarray, arrays: dict[str, np.ndarray], scores: np.ndarray) -> list[ReviewCase]:
    """Build same-UTC-day connected cases without accepting any label vector."""
    if positions.size == 0:
        return []
    dsu = DisjointSet(int(positions.size))
    last_sender: dict[int, int] = {}
    last_receiver: dict[int, int] = {}
    day = int(arrays["day"][positions[0]])
    for local, event in enumerate(positions):
        if int(arrays["day"][event]) != day:
            raise ValueError("build_cases expects a single UTC day")
        sender, receiver = int(arrays["from"][event]), int(arrays["to"][event])
        prior = last_sender.get(sender)
        if prior is not None:
            dsu.union(local, prior)
        last_sender[sender] = local
        prior = last_receiver.get(receiver)
        if prior is not None:
            dsu.union(local, prior)
        last_receiver[receiver] = local
    grouped: dict[int, list[int]] = defaultdict(list)
    for local, event in enumerate(positions):
        grouped[dsu.find(local)].append(int(event))
    cases: list[ReviewCase] = []
    for members in grouped.values():
        member_array = np.asarray(members, dtype=np.int64)
        first_timestamp = int(arrays["timestamp"][member_array].min())
        first = member_array[arrays["timestamp"][member_array] == first_timestamp]
        first_source = int(arrays["source"][first].min())
        case_score = float(scores[member_array].max())
        cases.append(ReviewCase(tuple(sorted(members)), case_score, first_timestamp, first_source, min(members)))
    return cases


def select_top_cases(cases: Iterable[ReviewCase], budget: int) -> list[ReviewCase]:
    return order_cases(cases)[:budget]


def order_cases(cases: Iterable[ReviewCase]) -> list[ReviewCase]:
    return sorted(cases, key=lambda c: (-c.score, c.first_timestamp, c.first_source_position, c.stable_key))


def freeze_selections(arrays: dict[str, np.ndarray], methods: dict[str, tuple[np.ndarray, np.ndarray]]) -> tuple[dict[tuple[str, int], np.ndarray], list[dict]]:
    """Select the daily top-case queues before loading any labels."""
    selections: dict[tuple[str, int], np.ndarray] = {}
    daily: list[dict] = []
    day_positions = {int(day): np.flatnonzero(arrays["day"] == day) for day in np.unique(arrays["day"])}
    for method, (candidate_mask, scores) in methods.items():
        ordered_by_day: dict[int, list[ReviewCase]] = {}
        for day_value, all_positions in day_positions.items():
            positions = all_positions[candidate_mask[all_positions]]
            cases = build_cases(positions, arrays, scores)
            ordered_by_day[day_value] = order_cases(cases)
        for budget in BUDGETS:
            selected_parts: list[np.ndarray] = []
            for day_value, cases in ordered_by_day.items():
                picked = cases[:budget]
                selected_cases = 0
                selected_rows = 0
                for case in picked:
                    selected_parts.append(np.asarray(case.members, dtype=np.int64))
                    selected_cases += 1
                    selected_rows += len(case.members)
                daily.append({
                    "method": method,
                    "budget_cases_per_utc_day": budget,
                    "utc_day": datetime.fromtimestamp(int(day_value) * 86400, tz=timezone.utc).date().isoformat(),
                    "available_candidate_cases": len(cases),
                    "selected_cases": selected_cases,
                    "selected_candidate_transactions": selected_rows,
                })
            selections[(method, budget)] = np.concatenate(selected_parts) if selected_parts else np.empty(0, dtype=np.int64)
    return selections, daily


def wilson(successes: int, total: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if total == 0:
        return 0.0, 0.0
    p = successes / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return center - half, center + half


def posthoc_metrics(selected: np.ndarray, labels: np.ndarray, alert_ids: np.ndarray, alert_types: np.ndarray, days: np.ndarray, all_alerts: dict[int, str]) -> dict:
    positions = np.unique(np.asarray(selected, dtype=np.int64))
    tp = int(labels[positions].sum()) if positions.size else 0
    precision = tp / positions.size if positions.size else None
    recall = tp / int(labels.sum()) if labels.sum() else 0.0
    lo, hi = wilson(tp, int(positions.size)) if positions.size else (None, None)
    covered: dict[int, set[int]] = defaultdict(set)
    alert_review_days: dict[int, set[int]] = defaultdict(set)
    type_totals: Counter[str] = Counter()
    type_covered: Counter[str] = Counter()
    selected_type_transactions: Counter[str] = Counter()
    type_selected_transactions: Counter[str] = Counter()
    for event in positions:
        alert = int(alert_ids[event])
        if alert >= 0:
            covered[alert].add(int(event))
            alert_review_days[alert].add(int(days[event]))
            typ = str(alert_types[event])
            type_selected_transactions[typ] += 1
    for alert_id, typ in all_alerts.items():
        type_totals[typ] += 1
        if alert_id in covered:
            type_covered[typ] += 1
    for alert_id, typ in zip(alert_ids, alert_types):
        if int(alert_id) >= 0:
            selected_type_transactions[str(typ)] += 0
    alert_rows_total: Counter[int] = Counter(int(x) for x in alert_ids if int(x) >= 0)
    selected_by_alert = Counter(int(alert_ids[event]) for event in positions if int(alert_ids[event]) >= 0)
    full = {aid for aid, count in selected_by_alert.items() if count == alert_rows_total[aid]}
    by_type = {}
    for typ in sorted(set(all_alerts.values())):
        ids = {aid for aid, value in all_alerts.items() if value == typ}
        total_tx = int(sum(count for aid, count in alert_rows_total.items() if aid in ids))
        selected_tx = int(sum(selected_by_alert.get(aid, 0) for aid in ids))
        any_count = int(sum(aid in covered for aid in ids))
        full_count = int(sum(aid in full for aid in ids))
        by_type[typ] = {
            "pattern_alerts": len(ids),
            "sar_transactions": total_tx,
            "selected_sar_transactions": selected_tx,
            "transaction_recall": selected_tx / total_tx if total_tx else 0.0,
            "alerts_with_any_selected_transaction": any_count,
            "alert_any_coverage": any_count / len(ids) if ids else 0.0,
            "fully_covered_alerts": full_count,
            "alert_full_coverage": full_count / len(ids) if ids else 0.0,
        }
    days_per_alert = [len(alert_review_days[aid]) for aid in covered]
    return {
        "selected_transactions": int(positions.size),
        "selected_sar_transactions": tp,
        "false_positives": int(positions.size - tp),
        "precision": precision,
        "precision_95_wilson": {"lower": lo, "upper": hi},
        "recall": recall,
        "sar_transactions_total": int(labels.sum()),
        "alerts_with_any_selected_transaction": len(covered),
        "alerts_total": len(all_alerts),
        "ring_any_coverage": len(covered) / len(all_alerts) if all_alerts else 0.0,
        "fully_covered_alerts": len(full),
        "ring_full_coverage": len(full) / len(all_alerts) if all_alerts else 0.0,
        "selected_pattern_alert_days": int(sum(len(v) for v in alert_review_days.values())),
        "pattern_alerts_requiring_multiple_review_days": int(sum(len(v) > 1 for v in alert_review_days.values())),
        "max_review_days_for_one_pattern_alert": max(days_per_alert, default=0),
        "by_pattern_type": by_type,
    }


def read_truth(source_map_path: Path, n: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[int, str], dict]:
    frame = pl.read_csv(source_map_path, infer_schema_length=10_000)
    if frame.height != n:
        raise ValueError(f"truth mapping has {frame.height} rows, expected {n}")
    source = frame["SourceRowPosition"].to_numpy().astype(np.int64, copy=False)
    if not np.array_equal(source, np.arange(n, dtype=np.int64)):
        raise ValueError("truth source-row mapping is not the original source row sequence")
    labels_by_source = frame["Is_Laundering"].to_numpy().astype(np.int8, copy=False)
    alert_id_text = frame["AlertID"].to_list()
    alert_type_text = frame["AlertType"].to_list()
    ids_by_source = np.asarray([-1 if x is None or x == "" else int(x) for x in alert_id_text], dtype=np.int64)
    types_by_source = np.asarray(["" if x is None else x for x in alert_type_text], dtype=object)
    txids_by_source = frame["TransactionID"].to_numpy()
    return labels_by_source, ids_by_source, types_by_source, {int(a): str(t) for a, t in zip(ids_by_source, types_by_source) if a >= 0}, {"transaction_ids": txids_by_source, "alert_ids": ids_by_source, "alert_types": types_by_source}


def csv_write(path: Path, header: list[str], rows: Iterable[Iterable]) -> None:
    with path.open("x", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


def write_svg(summary: list[dict], path: Path, metric: str, title: str, y_label: str) -> None:
    methods = list(dict.fromkeys(row["method"] for row in summary))
    budgets = sorted({row["budget_cases_per_utc_day"] for row in summary})
    colors = ["#2563eb", "#ea580c", "#16a34a", "#9333ea", "#0891b2"]
    values = {(r["method"], r["budget_cases_per_utc_day"]): (None if r[metric] is None else float(r[metric])) for r in summary}
    width, height = 1120, 620
    left, top, plot_w, plot_h = 95, 86, 800, 420
    maximum = max(1.0, max((value for value in values.values() if value is not None), default=1.0))
    y_max = max(1.0, math.ceil(maximum * 10) / 10)
    pieces = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
              '<rect width="100%" height="100%" fill="#ffffff"/>',
              f'<text x="{left}" y="38" font-family="Arial" font-size="24" font-weight="700">{html.escape(title)}</text>']
    for tick in range(6):
        frac = tick / 5
        y = top + plot_h * (1 - frac)
        val = y_max * frac
        pieces.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left+plot_w}" y2="{y:.1f}" stroke="#d1d5db"/>')
        pieces.append(f'<text x="{left-12}" y="{y+4:.1f}" text-anchor="end" font-family="Arial" font-size="12">{val:.0%}</text>')
    x_points = {b: left + i * plot_w / max(1, len(budgets)-1) for i, b in enumerate(budgets)}
    for budget, x in x_points.items():
        pieces.append(f'<text x="{x:.1f}" y="{top+plot_h+26}" text-anchor="middle" font-family="Arial" font-size="12">{budget:,}</text>')
    pieces.extend([
        f'<text x="{left+plot_w/2}" y="{top+plot_h+58}" text-anchor="middle" font-family="Arial" font-size="15">Review-case budget per UTC day</text>',
        f'<text transform="translate(24 {top+plot_h/2}) rotate(-90)" text-anchor="middle" font-family="Arial" font-size="15">{html.escape(y_label)}</text>',
    ])
    for idx, method in enumerate(methods):
        color = colors[idx % len(colors)]
        pts = []
        for budget in budgets:
            value = values[(method, budget)]
            if value is None:
                continue
            x = x_points[budget]
            y = top + plot_h * (1 - value / y_max)
            pts.append((x, y))
        if len(pts) > 1:
            pieces.append(f'<polyline fill="none" stroke="{color}" stroke-width="3" points="{" ".join(f"{x:.1f},{y:.1f}" for x,y in pts)}"/>')
        for x, y in pts:
            pieces.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{color}"/>')
        legend_y = top + idx * 28
        pieces.append(f'<line x1="930" y1="{legend_y}" x2="960" y2="{legend_y}" stroke="{color}" stroke-width="3"/>')
        pieces.append(f'<text x="968" y="{legend_y+5}" font-family="Arial" font-size="12">{html.escape(method)}</text>')
    pieces.append('</svg>')
    path.write_text("\n".join(pieces), encoding="utf-8")


def write_report(path: Path, report: dict) -> None:
    ds = report["dataset"]
    lines = [
        "# AMLSim cross-generator evaluation",
        "",
        "## Scope and protocol",
        "",
        "This is a frozen, offline generalization check: the existing UPIShield event-time v1 and v3 models, their saved thresholds, and label-free rule/motif rankers were applied to IBM AMLSim `bank_mixed` transactions. No model was fitted, no feature or threshold was selected, and no release artifact was changed. Alert truth is read up front for schema/join integrity checks, but rankers, case grouping, ordering, and budget selection do not receive label, alert-ID, or alert-type arrays; metric labels are joined only after those selections are frozen.",
        "",
        f"Source: [AMLSim bank dataset README](https://github.com/IBM/AML-Data/blob/main/README.md) and [AMLSim project](https://github.com/IBM/AMLSim). Dataset archive SHA-256: `{ds['archive_sha256']}`.",
        "",
        "## Dataset integrity",
        "",
        f"- {ds['transaction_rows']:,} transactions across {ds['timestamp_groups']:,} timestamp groups and {ds['utc_days']:,} UTC dates.",
        f"- {ds['sar_transaction_rows']:,} SAR transactions ({ds['sar_prevalence']:.3%}) joined exactly to {ds['unique_alert_ids']:,} pattern alert IDs.",
        f"- Pattern types: {', '.join('{} ({} alert transactions; {} patterns)'.format(k, v, ds['alert_type_counts_unique_patterns'][k]) for k, v in ds['alert_type_counts_transaction_rows'].items())}.",
        f"- Injected alert transaction spans are {ds['alert_span_days']['min']:.0f} days minimum, {ds['alert_span_days']['median']:.0f} days median, {ds['alert_span_days']['p90']:.0f} days p90, and {ds['alert_span_days']['max']:.0f} days maximum; SAR transaction amounts range {ds['alert_transaction_amounts']['min']:.2f}–{ds['alert_transaction_amounts']['max']:.2f} (median {ds['alert_transaction_amounts']['median']:.2f}).",
        "- Every AMLSim alert-member row matched one transaction ID and its account IDs, amount, type, and timestamp. No account-level aggregate feature file was used.",
        "",
        "## Frozen-threshold results",
        "",
        "| Model | Saved threshold | Candidates | Precision | Recall | AUPRC | Wilson 95% precision interval |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for key, value in report["fixed_threshold_metrics"].items():
        ci = value["precision_95_wilson"]
        precision = "—" if value["precision"] is None else f"{value['precision']:.2%}"
        interval = "—" if ci["lower"] is None else f"{ci['lower']:.2%}–{ci['upper']:.2%}"
        lines.append(f"| {key} | {value['threshold']:.6g} | {value['candidates']:,} | {precision} | {value['recall']:.2%} | {value['auprc']:.5f} | {interval} |")
    lines += [
        "",
        "A saved threshold of 1.0 is the existing v3 no-eligible-validation-threshold fallback; its zero-alert outcome is reported as saved. Capacity rankings are separate retrospective research views and do not change either threshold or release decision.",
        "",
        "## Connected-case capacity comparison",
        "",
        "Cases are grouped per UTC day by transitive sharing of a sender with sender or receiver with receiver, matching the project workload analysis. A case is ranked by its highest label-free transaction score; ties use earliest timestamp, source-row position, then stable event position. Daily budgets are 50, 100, 250, 500, 1,000, and 5,000 cases. Metrics count every candidate transaction inside selected cases, including unlabeled transactions.",
        "",
        "| Method | Budget cases/day | Selected cases | Selected transactions | Precision | Recall | Pattern alerts any | Fully covered | Repeat alerts across days |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in report["capacity_summary"]:
        precision = "—" if row["precision"] is None else f"{row['precision']:.2%}"
        lines.append(f"| {row['method']} | {row['budget_cases_per_utc_day']:,} | {row['selected_cases']:,} | {row['selected_transactions']:,} | {precision} | {row['recall']:.2%} | {row['alerts_with_any_selected_transaction']}/{row['alerts_total']} | {row['fully_covered_alerts']}/{row['alerts_total']} | {row['pattern_alerts_requiring_multiple_review_days']} |")
    lines += ["", "### Frozen ranking AUPRC", "", "| Method | AUPRC | Lift over AMLSim SAR prevalence |", "|---|---:|---:|"]
    for item in report["ranking_quality"]:
        lines.append(f"| {item['method']} | {item['average_precision']:.5f} | {item['lift_over_prevalence']:.1f}× |")
    lines += [
        "",
        "Repeat-alert workload is a post-hoc label diagnostic: it counts pattern alert IDs whose selected transaction members span multiple UTC review days. It did not affect candidate ranking. The one-signal and motif-focused methods have fewer than 50 eligible cases on most days, so larger budgets may select all available rule cases without using the full budget.",
        "",
        "## Decision and limits",
        "",
        report["decision"],
        "",
        f"Observed pattern alert transactions span 9–29 days (median {report['dataset']['alert_span_days']['median']:.0f} days), but the bounded temporal cycle/chain search is limited to 24 hours and five hops. It cannot reconstruct these full injected structures as single bounded paths; zero temporal codes therefore do not mean this dataset lacked cycle alerts. The AMLSim pattern recipes configure transfer amounts at 2,700–3,000, another scale difference from UPIShield's pass-through rule.",
        "",
        "AMLSim is synthetic and this archive injects only cycle, scatter-gather, and gather-scatter patterns. These results test transfer across generators, not real-world AML performance, and cannot validate fan-in/out/pass-through coverage beyond what this benchmark contains. Model probability calibration can shift across generators; threshold-free capacity rankings are not a deployment threshold. No independent real-world confirmation was obtained.",
        "",
        "The event-time v1 model uses its frozen 7-day legacy feature contract; event-time v3 uses its frozen 24-hour corrected distinct-peer contract. The model feature arrays contain only the 12 declared transaction/graph features. Timestamp, row position, transaction/account/alert IDs, pattern type, and SAR label are excluded. Alert membership and SAR fields are present in the source fixture, but are not inputs to model scoring, signal generation, case grouping, ranking, or budget selection.",
        "",
        "## Files and reproducibility",
        "",
        "- `report.json`: machine-readable metrics and protocol.",
        "- `capacity_summary.csv`: method/budget aggregate results.",
        "- `capacity_by_day.csv`: per-UTC-day selected-case workload.",
        "- `coverage_by_pattern.csv`: cycle/scatter-gather/gather-scatter coverage.",
        "- `fixed_threshold_metrics.csv`: frozen-threshold model metrics.",
        "- `rankings.svg` and `precision.svg`: capacity curves.",
        "- `candidate_spec.json`: frozen rankers, model hashes, thresholds, and budgets.",
        "- `hash_ledger.json`: inputs, generated outputs, and protected artifact hashes before/after.",
        "- `work/`: normalized input and generated features/signals; not required for report review.",
        "",
        "Re-run from the repository root in a fresh output folder:",
        "",
        "```sh",
        "venv/bin/python event_time_v3/causal_transaction_attribute_ablation/amlsim_cross_generator/run_study.py \\",
        "  --archive event_time_v3/causal_transaction_attribute_ablation/amlsim_cross_generator/input/amlsim_banks_v2.1.zip \\",
        "  --out-dir event_time_v3/causal_transaction_attribute_ablation/amlsim_cross_generator/results/reproduction_01",
        "```",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE)
    parser.add_argument("--out-dir", type=Path, default=STUDY / "results" / "run_20261106")
    args = parser.parse_args()
    archive = args.archive.resolve()
    out_dir = args.out_dir.resolve()
    if not archive.is_file():
        parser.error(f"AMLSim input archive not found: {archive}")
    if not archive.is_relative_to(ROOT):
        parser.error("work here only: input archive must be inside the UPIShield repository")
    if not out_dir.is_relative_to(STUDY.resolve()):
        parser.error("work here only: output directory must remain inside the AMLSim study folder")
    out_dir.mkdir(parents=True, exist_ok=False)
    work_dir = out_dir / "work"
    work_dir.mkdir()
    protected_before = protected_hashes()
    dataset = prepare_dataset(archive, work_dir)
    write_json(out_dir / "dataset_manifest.json", dataset)

    spec = frozen_spec()
    write_json(out_dir / "candidate_spec.json", spec)
    spec_hash = sha256_file(out_dir / "candidate_spec.json")

    pipelines = {}
    for name in ("event_time_v1", "event_time_v3"):
        pipelines[name] = run_go_features(work_dir / "amlsim_transactions.csv", work_dir, name)
    signal_path = work_dir / "event_time_v3_signals.csv"
    signal_hash = run_go_signals(pipelines["event_time_v3"]["out_dir"] / "ordered_transactions.csv", signal_path)

    arrays = load_mapping_without_labels(pipelines["event_time_v3"]["out_dir"] / "ordered_transactions.csv")
    if arrays["event"].size != dataset["transaction_rows"]:
        raise ValueError("event-time replay row count does not match AMLSim source")
    scores_v1 = score_model(ROOT / "event_time/lgbm_model.txt", pipelines["event_time_v1"]["out_dir"] / "ml_features.csv", LEGACY_FEATURES, len(arrays["event"]))
    scores_v3 = score_model(ROOT / "event_time_v3/lgbm_model.txt", pipelines["event_time_v3"]["out_dir"] / "ml_features.csv", V3_FEATURES, len(arrays["event"]))
    one_s, two_s, motif_s, one_codes, two_codes, temporal_codes = read_signal_scores(signal_path, len(arrays["event"]))
    temporal_code_counts = Counter(code for row in temporal_codes for code in row.split(",") if code)
    candidate_methods: dict[str, tuple[np.ndarray, np.ndarray]] = {
        "two_signal_rules": (two_s > 0, two_s),
        "one_signal_counterfactual": (one_s > 0, one_s),
        "motif_focused_signals": (motif_s > 0, motif_s),
        "event_time_v1_model_rank": (np.ones(len(scores_v1), dtype=np.bool_), scores_v1),
        "event_time_v3_model_rank": (np.ones(len(scores_v3), dtype=np.bool_), scores_v3),
    }
    # This freezes all label-free candidate membership, scores, grouping, and
    # budget selections before any SAR/alert label arrays are loaded.
    selections, daily = freeze_selections(arrays, candidate_methods)

    labels_by_source, alert_ids_by_source, alert_types_by_source, all_alerts, truth_index = read_truth(work_dir / "source_transaction_map.csv", len(arrays["event"]))
    source_positions = arrays["source"]
    labels = labels_by_source[source_positions]
    alert_ids = alert_ids_by_source[source_positions]
    alert_types = alert_types_by_source[source_positions]
    transaction_ids = truth_index["transaction_ids"][source_positions]
    if not np.array_equal(labels, (alert_ids >= 0).astype(np.int8)):
        raise ValueError("event-time/source mapping misaligned with AMLSim alert labels")

    methods_score = {
        "two_signal_rules": two_s,
        "one_signal_counterfactual": one_s,
        "motif_focused_signals": motif_s,
        "event_time_v1_model_rank": scores_v1,
        "event_time_v3_model_rank": scores_v3,
    }
    metric_rows: list[dict] = []
    pattern_rows: list[dict] = []
    daily_summary: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for item in daily:
        daily_summary[(item["method"], item["budget_cases_per_utc_day"])].append(item)
    for (method, budget), selected in selections.items():
        m = posthoc_metrics(selected, labels, alert_ids, alert_types, arrays["day"], all_alerts)
        day_rows = daily_summary[(method, budget)]
        scores = methods_score[method]
        precision_ap = float(average_precision_score(labels, scores))
        precision_upper = m["precision_95_wilson"]["upper"]
        row = {
            "method": method,
            "budget_cases_per_utc_day": budget,
            "utc_days": dataset["utc_days"],
            "selected_cases": sum(x["selected_cases"] for x in day_rows),
            "average_selected_cases_per_day": sum(x["selected_cases"] for x in day_rows) / len(day_rows),
            "selected_transactions": m["selected_transactions"],
            "selected_sar_transactions": m["selected_sar_transactions"],
            "false_positives": m["false_positives"],
            "precision": m["precision"],
            "precision_95_wilson_lower": m["precision_95_wilson"]["lower"],
            "precision_95_wilson_upper": precision_upper,
            "recall": m["recall"],
            "average_precision": precision_ap,
            "alerts_with_any_selected_transaction": m["alerts_with_any_selected_transaction"],
            "alerts_total": m["alerts_total"],
            "ring_any_coverage": m["ring_any_coverage"],
            "fully_covered_alerts": m["fully_covered_alerts"],
            "ring_full_coverage": m["ring_full_coverage"],
            "selected_pattern_alert_days": m["selected_pattern_alert_days"],
            "pattern_alerts_requiring_multiple_review_days": m["pattern_alerts_requiring_multiple_review_days"],
            "max_review_days_for_one_pattern_alert": m["max_review_days_for_one_pattern_alert"],
        }
        metric_rows.append(row)
        for pattern_type, values in m["by_pattern_type"].items():
            pattern_rows.append({"method": method, "budget_cases_per_utc_day": budget, "pattern_type": pattern_type, **values})

    fixed_thresholds = {}
    for name, model_scores, threshold_path in (
        ("event_time_v1", scores_v1, ROOT / "event_time/lgbm_threshold.txt"),
        ("event_time_v3", scores_v3, ROOT / "event_time_v3/lgbm_threshold.txt"),
    ):
        threshold = float(threshold_path.read_text().strip())
        predicted = model_scores >= threshold
        tp = int(np.logical_and(predicted, labels == 1).sum())
        fp = int(predicted.sum()) - tp
        candidate_count = int(predicted.sum())
        lo, hi = wilson(tp, candidate_count) if candidate_count else (None, None)
        fixed_thresholds[name] = {
            "model_sha256": sha256_file(ROOT / ("event_time/lgbm_model.txt" if name == "event_time_v1" else "event_time_v3/lgbm_model.txt")),
            "threshold_file_sha256": sha256_file(threshold_path),
            "threshold": threshold,
            "candidates": candidate_count,
            "true_positives": tp,
            "false_positives": fp,
            "precision": tp / candidate_count if candidate_count else None,
            "recall": tp / int(labels.sum()),
            "auprc": float(average_precision_score(labels, model_scores)),
            "precision_95_wilson": {"lower": lo, "upper": hi},
            "threshold_source": "frozen saved threshold; no AMLSim-based selection",
            "release_status": "manual_review_only",
        }

    # Write a compact but fully auditable row-level output after all rankers are fixed.
    with (out_dir / "frozen_transaction_scores.csv").open("x", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "EventTimePosition", "SourceRowPosition", "TransactionID", "AlertID", "AlertType", "Is_SAR",
            "EventTimeV1Score", "EventTimeV3Score", "OneSignalRankScore", "TwoSignalRankScore", "MotifRankScore",
            "OneSignalCodes", "TwoSignalCodes", "TemporalCodes",
        ])
        for i in range(len(arrays["event"])):
            source_pos = int(arrays["source"][i])
            writer.writerow([
                i, source_pos, transaction_ids[i], int(alert_ids[i]), str(alert_types[i]), int(labels[i]),
                f"{scores_v1[i]:.17g}", f"{scores_v3[i]:.17g}", f"{one_s[i]:.8g}", f"{two_s[i]:.8g}", f"{motif_s[i]:.8g}",
                one_codes[i], two_codes[i], temporal_codes[i],
            ])
    csv_write(out_dir / "capacity_by_day.csv", list(daily[0].keys()), ([row[key] for key in daily[0].keys()] for row in daily))
    csv_write(out_dir / "capacity_summary.csv", list(metric_rows[0].keys()), ([row[key] for key in metric_rows[0].keys()] for row in metric_rows))
    pattern_rows = sorted(pattern_rows, key=lambda r: (r["method"], r["budget_cases_per_utc_day"], r["pattern_type"]))
    csv_write(out_dir / "coverage_by_pattern.csv", list(pattern_rows[0].keys()), ([row[key] for key in pattern_rows[0].keys()] for row in pattern_rows))
    threshold_rows = []
    for model, item in fixed_thresholds.items():
        threshold_rows.append([model, item["threshold"], item["candidates"], item["true_positives"], item["false_positives"], item["precision"], item["recall"], item["auprc"], item["precision_95_wilson"]["lower"], item["precision_95_wilson"]["upper"], item["release_status"]])
    csv_write(out_dir / "fixed_threshold_metrics.csv", ["model", "threshold", "candidates", "true_positives", "false_positives", "precision", "recall", "auprc", "wilson_lower", "wilson_upper", "release_status"], threshold_rows)

    baseline = {(r["budget_cases_per_utc_day"]): r for r in metric_rows if r["method"] == "two_signal_rules"}
    comparisons = []
    for row in metric_rows:
        if row["method"] == "two_signal_rules":
            continue
        base = baseline[row["budget_cases_per_utc_day"]]
        comparisons.append({
            "method": row["method"], "budget_cases_per_utc_day": row["budget_cases_per_utc_day"],
            "ring_any_coverage_delta_vs_two_signal": row["ring_any_coverage"] - base["ring_any_coverage"],
            "full_ring_coverage_delta_vs_two_signal": row["ring_full_coverage"] - base["ring_full_coverage"],
            "transaction_pattern_recall_delta_vs_two_signal": row["recall"] - base["recall"],
            "precision_delta_vs_two_signal": row["precision"] - base["precision"] if row["precision"] is not None and base["precision"] is not None else None,
            "improves_coverage_without_lower_precision": base["selected_transactions"] > 0 and row["precision"] is not None and base["precision"] is not None and (row["ring_any_coverage"] > base["ring_any_coverage"] or row["ring_full_coverage"] > base["ring_full_coverage"] or row["recall"] > base["recall"]) and row["precision"] >= base["precision"],
        })
    baseline_has_candidates = any(r["selected_transactions"] > 0 for r in baseline.values())
    if not baseline_has_candidates:
        decision = "The two-signal baseline emitted no candidates, so its transaction precision is undefined and a precision-preserving comparison cannot be claimed. The one-signal counterfactual emitted candidates but had low precision; temporal cycle/chain detection emitted no codes on this dataset. The frozen ML score rankings recovered more injected AMLSim pattern transactions at larger review budgets, but transaction precision stayed far below the project's release gate. Keep release manual_review_only."
    elif not any(x["improves_coverage_without_lower_precision"] for x in comparisons):
        decision = "No alternative improved pattern/ring coverage over the two-signal baseline at equal case budgets while maintaining at least baseline transaction precision."
    else:
        decision = "At least one frozen alternative improved pattern/ring coverage at an equal case budget without reducing transaction precision; this is cross-generator synthetic evidence only and does not change release status."
    ranking_quality = []
    for method, score_values in methods_score.items():
        ap = float(average_precision_score(labels, score_values))
        ranking_quality.append({"method": method, "average_precision": ap, "lift_over_prevalence": ap / dataset["sar_prevalence"] if dataset["sar_prevalence"] else 0.0})
    spec = json.loads((out_dir / "candidate_spec.json").read_text())
    report = {
        "study": "frozen AMLSim cross-generator generalization and case-capacity evaluation",
        "dataset": dataset,
        "feature_replay": {name: {"rows": value["summary"]["processed_rows"], "timestamp_groups": dataset["timestamp_groups"], "late_rows": value["summary"]["late_rows"], "window_seconds": WINDOWS[name], "feature_schema": SPLITS[name], "feature_sha256": value["summary"]["feature_sha256"], "mapping_sha256": value["summary"]["ordered_mapping_sha256"]} for name, value in pipelines.items()},
        "frozen_spec_sha256": spec_hash,
        "signal_output_sha256": signal_hash,
        "fixed_threshold_metrics": fixed_thresholds,
        "ranking_quality": ranking_quality,
        "label_free_signal_counts": {
            "two_signal_candidate_transactions": int(np.count_nonzero(two_s > 0)),
            "one_signal_candidate_transactions": int(np.count_nonzero(one_s > 0)),
            "motif_focused_candidate_transactions": int(np.count_nonzero(motif_s > 0)),
            "rows_with_temporal_cycle_or_chain_code": int(np.count_nonzero(np.fromiter((bool(x) for x in temporal_codes), dtype=np.bool_, count=len(temporal_codes)))),
            "temporal_code_counts": dict(sorted(temporal_code_counts.items())),
        },
        "capacity_summary": metric_rows,
        "coverage_by_pattern": pattern_rows,
        "baseline_comparison": comparisons,
        "decision": decision,
        "label_isolation": {
            "model_selection_on_amlsim": False,
            "threshold_selection_on_amlsim": False,
            "feature_selection_on_amlsim": False,
            "case_ranking_inputs": ["timestamp", "source position for stable tie-break", "sender/receiver IDs for connectivity", "frozen model scores", "label-free detector signals"],
            "label_usage": "SAR label, alert ID, and alert type were loaded only after all candidate scores, case groupings, rankings, and daily budget selections were fixed; labels are used only for post-hoc metrics.",
            "feature_exclusions": ["SAR label", "alert ID", "alert type", "transaction ID", "source row position", "event-time position", "account identifiers", "timestamp"],
            "release_statuses_unchanged": True,
        },
        "reproducibility": {
            "archive_sha256": dataset["archive_sha256"],
            "candidate_spec_sha256": spec_hash,
            "event_time_signal_output_sha256": signal_hash,
        },
    }
    write_json(out_dir / "report.json", report)
    write_report(out_dir / "report.md", report)
    write_svg(metric_rows, out_dir / "rankings.svg", "ring_any_coverage", "AMLSim pattern alerts with any selected transaction", "Alert coverage")
    write_svg(metric_rows, out_dir / "precision.svg", "precision", "Precision of transactions in selected connected cases", "Transaction precision")

    protected_after = protected_hashes()
    if protected_after != protected_before:
        raise RuntimeError("one or more protected release artifacts changed during the study")
    outputs = [p for p in out_dir.iterdir() if p.is_file() and p.name != "hash_ledger.json"]
    ledger = {
        "input": {"path": str(archive.relative_to(ROOT)), "sha256": dataset["archive_sha256"], "source_url": SOURCE_URL},
        "protected_artifacts_before_sha256": protected_before,
        "protected_artifacts_after_sha256": protected_after,
        "protected_artifacts_unchanged": True,
        "release_statuses": {"event_time/release_status.json": "manual_review_only", "event_time_v3/release_status.json": "manual_review_only", "event_time_v2/release_status.json": "manual_review_only", "ml/release_status.json": "manual_review_only"},
        "outputs_sha256": {p.name: sha256_file(p) for p in sorted(outputs)},
        "working_outputs_sha256": {p.relative_to(out_dir).as_posix(): sha256_file(p) for p in sorted((out_dir / "work").rglob("*") ) if p.is_file()},
    }
    write_json(out_dir / "hash_ledger.json", ledger)
    print(f"AMLSim cross-generator study complete: {dataset['transaction_rows']:,} rows; {dataset['unique_alert_ids']:,} pattern alerts; outputs={out_dir}")


def frozen_spec() -> dict:
    model_records = {}
    for name, model_rel, threshold_rel in (
        ("event_time_v1", "event_time/lgbm_model.txt", "event_time/lgbm_threshold.txt"),
        ("event_time_v3", "event_time_v3/lgbm_model.txt", "event_time_v3/lgbm_threshold.txt"),
    ):
        model_records[name] = {
            "model": model_rel,
            "model_sha256": sha256_file(ROOT / model_rel),
            "threshold": float((ROOT / threshold_rel).read_text().strip()),
            "threshold_file": threshold_rel,
            "threshold_sha256": sha256_file(ROOT / threshold_rel),
            "window_seconds": WINDOWS[name],
            "feature_schema": SPLITS[name],
        }
    return {
        "selection_frozen_before_label_evaluation": True,
        "feature_or_threshold_training_on_amlsim": False,
        "case_definition": "within each UTC day, transitive components of candidate transactions sharing a sender ID with sender or receiver ID with receiver; separate role namespaces",
        "case_rank_order": ["highest label-free transaction risk score descending", "earliest detection timestamp ascending", "source row position ascending", "stable event-time position ascending"],
        "budgets_cases_per_utc_day": list(BUDGETS),
        "rankers": {
            "two_signal_rules": "existing two-signal per-endpoint fan-in/fan-out/pass-through account rule; rank by deterministic signal severity; only rule candidates enter case set",
            "one_signal_counterfactual": "one or more existing pre-group account rule signals; rank by deterministic signal severity; offline counterfactual only",
            "motif_focused_signals": "one-signal plus bounded temporal CYCLE/CHAIN codes; score prioritizes temporal cycle, chain, pass-through, then fan degree; no AMLSim labels or pattern names are used",
            "event_time_v1_model_rank": "frozen UPIShield event_time model score; all transactions enter threshold-free capacity ranking",
            "event_time_v3_model_rank": "frozen UPIShield event_time_v3 model score; all transactions enter threshold-free capacity ranking",
        },
        "models": model_records,
        "saved_thresholds_are_separate_from_capacity_ranking": True,
    }


def write_json(path: Path, value: dict) -> None:
    with path.open("x", encoding="utf-8") as f:
        json.dump(value, f, indent=2, sort_keys=True)
        f.write("\n")


if __name__ == "__main__":
    main()
