#!/usr/bin/env python3
"""Join supplied laundering-pattern transactions to the final event-time flags."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BEGIN = re.compile(r"BEGIN LAUNDERING ATTEMPT - ([A-Z-]+)")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_patterns(path: Path) -> list[dict[str, object]]:
    result: list[dict[str, object]] = []
    current: str | None = None
    ring_id = -1
    with path.open(encoding="utf-8", newline="") as stream:
        for line_no, line in enumerate(stream, 1):
            line = line.strip()
            match = BEGIN.search(line)
            if match:
                current = match.group(1)
                ring_id += 1
                continue
            if line.startswith("END LAUNDERING ATTEMPT"):
                current = None
                continue
            if current is None:
                continue
            fields = next(csv.reader([line]))
            if len(fields) != 11 or not fields[0][:4].isdigit():
                continue
            raw = tuple(value.strip() for value in fields)
            if raw[10] != "1":
                raise ValueError(f"pattern row at line {line_no} is not labelled positive")
            result.append({"ring_id": ring_id, "pattern": current, "raw": raw, "line_no": line_no})
    if not result:
        raise ValueError(f"no pattern transaction records found in {path}")
    return result


def join_exactly(source_path: Path, records: list[dict[str, object]]) -> dict[tuple[str, ...], list[int]]:
    required = Counter(record["raw"] for record in records)
    positions: dict[tuple[str, ...], list[int]] = defaultdict(list)
    with source_path.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream)
        header = next(reader)
        if len(header) != 11:
            raise ValueError(f"expected 11 source columns, found {len(header)}")
        for source_pos, fields in enumerate(reader):
            if len(fields) != 11:
                continue
            key = tuple(value.strip() for value in fields)
            if key in required:
                positions[key].append(source_pos)
    missing = [key for key, count in required.items() if len(positions[key]) < count]
    mismatched = [key for key, count in required.items() if len(positions[key]) != count]
    if missing:
        raise ValueError(f"{sum(required[k] - len(positions[k]) for k in missing)} pattern records lack an exact source match")
    if mismatched:
        raise ValueError(f"{len(mismatched)} exact keys have ambiguous source/pattern multiplicity")
    return positions


def verify_mapping(path: Path, source_positions: set[int]) -> int:
    seen: Counter[int] = Counter()
    rows = 0
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or not {"SourceRowPosition", "Is_Laundering"}.issubset(reader.fieldnames):
            raise ValueError("ordered mapping lacks SourceRowPosition or Is_Laundering")
        for row in reader:
            rows += 1
            pos = int(row["SourceRowPosition"])
            if pos in source_positions:
                if row["Is_Laundering"] != "1":
                    raise ValueError(f"source row {pos} is not positive in the ordered mapping")
                seen[pos] += 1
    if source_positions != set(seen) or any(count != 1 for count in seen.values()):
        raise ValueError("pattern source rows do not map one-to-one into the ordered event-time mapping")
    return rows


def flag_positions(path: Path) -> tuple[set[int], int]:
    positions: set[int] = set()
    count = 0
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or "SourceRowPosition" not in reader.fieldnames:
            raise ValueError(f"{path} lacks SourceRowPosition")
        for row in reader:
            positions.add(int(row["SourceRowPosition"]))
            count += 1
    return positions, count


def evaluate(root: Path, output_dir: Path) -> dict[str, object]:
    source = root / "HI-Small_Trans.csv"
    pattern_file = root / "HI-Small_Patterns.txt"
    mapping = root / "event_time/ordered_transactions.csv"
    flag_dir = root / "event_time/m6_final_20261103"
    records = load_patterns(pattern_file)
    source_map = join_exactly(source, records)
    for record in records:
        record["source_position"] = source_map[record["raw"]].pop(0)
    source_positions = {int(record["source_position"]) for record in records}
    if len(source_positions) != len(records):
        raise ValueError("pattern transactions did not map to unique source rows")
    mapping_rows = verify_mapping(mapping, source_positions)

    by_ring: dict[int, list[dict[str, object]]] = defaultdict(list)
    by_type: dict[str, list[dict[str, object]]] = defaultdict(list)
    for record in records:
        by_ring[int(record["ring_id"])].append(record)
        by_type[str(record["pattern"])].append(record)

    modes: dict[str, object] = {}
    detected_reference: set[int] | None = None
    for mode in ("streaming", "daily_batch", "weekly_batch"):
        path = flag_dir / f"{mode}_flags.csv"
        candidates, candidate_records = flag_positions(path)
        detected_positions = source_positions & candidates
        if detected_reference is None:
            detected_reference = detected_positions
        elif detected_positions != detected_reference:
            raise ValueError("three M6 modes differ in which pattern source rows were detected")
        any_rings = {ring for ring, rows in by_ring.items()
                     if any(int(row["source_position"]) in candidates for row in rows)}
        full_rings = {ring for ring, rows in by_ring.items()
                      if all(int(row["source_position"]) in candidates for row in rows)}
        per_type: dict[str, object] = {}
        for name, rows in sorted(by_type.items()):
            ring_ids = {int(row["ring_id"]) for row in rows}
            hits = sum(int(row["source_position"]) in candidates for row in rows)
            any_count = sum(any(int(row["source_position"]) in candidates for row in by_ring[r]) for r in ring_ids)
            full_count = sum(all(int(row["source_position"]) in candidates for row in by_ring[r]) for r in ring_ids)
            per_type[name] = {
                "transactions": len(rows), "detected_transactions": hits,
                "transaction_recall": hits / len(rows), "rings": len(ring_ids),
                "rings_with_any_candidate": any_count,
                "rings_with_all_transactions_candidate": full_count,
            }
        modes[mode] = {
            "candidate_records": candidate_records,
            "distinct_flagged_source_rows": len(candidates),
            "pattern_transaction_hits": len(detected_positions),
            "pattern_transactions": len(records),
            "pattern_transaction_recall": len(detected_positions) / len(records),
            "rings_with_any_candidate": len(any_rings),
            "rings_with_any_candidate_fraction": len(any_rings) / len(by_ring),
            "rings_with_all_transactions_candidate": len(full_rings),
            "rings_with_all_transactions_candidate_fraction": len(full_rings) / len(by_ring),
            "by_pattern": per_type,
        }

    report: dict[str, object] = {
        "analysis": "retrospective descriptive overlap; no detector rules or thresholds were tuned",
        "join": {
            "method": "exact equality of all 11 original transaction columns",
            "pattern_transaction_records": len(records),
            "distinct_exact_transactions": len({record["raw"] for record in records}),
            "exact_source_matches": len(records), "ambiguous_matches": 0, "unmatched_records": 0,
            "unique_source_rows": len(source_positions), "event_mapping_rows": mapping_rows,
        },
        "pattern_ring_count": len(by_ring),
        "pattern_types": sorted(by_type),
        "modes": modes,
        "hashes": {
            "source_transactions_sha256": sha256(source),
            "pattern_file_sha256": sha256(pattern_file),
            "ordered_mapping_sha256": sha256(mapping),
            "streaming_flags_sha256": sha256(flag_dir / "streaming_flags.csv"),
            "daily_flags_sha256": sha256(flag_dir / "daily_batch_flags.csv"),
            "weekly_flags_sha256": sha256(flag_dir / "weekly_batch_flags.csv"),
        },
        "limitations": [
            "Recall is conditional on the 3,209 transaction rows explicitly listed in HI-Small_Patterns.txt, not all 5,177 labelled transactions.",
            "This descriptive retrospective overlap does not establish precision, prospective performance, or a real-world accuracy guarantee.",
            "Daily and weekly modes preserve the same source-row candidates as streaming; availability delay is measured separately by M6.",
        ],
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "pattern_recall.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_markdown(report, output_dir / "pattern_recall.md")
    return report


def write_markdown(report: dict[str, object], path: Path) -> None:
    join, modes = report["join"], report["modes"]
    lines = [
        "# Event-time detector overlap with supplied laundering patterns", "",
        "This is a descriptive retrospective match. No detector threshold or rule was changed.", "",
        "## Exact join validation", "",
        f"- Pattern transactions: {join['pattern_transaction_records']:,} across {report['pattern_ring_count']:,} rings.",
        f"- Exact matches: {join['exact_source_matches']:,}; ambiguous: {join['ambiguous_matches']}; unmatched: {join['unmatched_records']}.",
        f"- Every pattern transaction maps to one unique source row and one positive event-time mapping row ({join['event_mapping_rows']:,} total mapping rows).",
        "- Join key is exact equality on all 11 raw columns, including timestamp, both bank/account endpoints, both amount/currency pairs, payment format, and positive label.", "",
        "## Results", "",
        "| Mode | Pattern transactions detected | Transaction recall | Rings with any candidate | Rings fully covered |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, result in modes.items():
        lines.append(f"| {name.replace('_', ' ').title()} | {result['pattern_transaction_hits']:,}/{result['pattern_transactions']:,} | {result['pattern_transaction_recall']:.2%} | {result['rings_with_any_candidate']:,}/{report['pattern_ring_count']:,} ({result['rings_with_any_candidate_fraction']:.2%}) | {result['rings_with_all_transactions_candidate']:,}/{report['pattern_ring_count']:,} ({result['rings_with_all_transactions_candidate_fraction']:.2%}) |")
    lines += ["", "## By pattern type (streaming source-row candidate presence)", "",
              "| Pattern | Transactions detected | Transaction recall | Rings with any candidate | Rings fully covered |",
              "|---|---:|---:|---:|---:|"]
    stream = modes["streaming"]
    for name, result in stream["by_pattern"].items():
        lines.append(f"| {name} | {result['detected_transactions']:,}/{result['transactions']:,} | {result['transaction_recall']:.2%} | {result['rings_with_any_candidate']:,}/{result['rings']:,} | {result['rings_with_all_transactions_candidate']:,}/{result['rings']:,} |")
    lines += ["", "## Interpretation and limits", "",
              f"The detector candidate stream covered {stream['pattern_transaction_hits']:,} of the {join['pattern_transaction_records']:,} explicitly enumerated pattern transactions ({stream['pattern_transaction_recall']:.2%}). A ring counts as covered when at least one listed transaction has a candidate; full coverage requires a candidate on every listed transaction.", ""]
    lines.extend(f"- {item}" for item in report["limitations"])
    lines += ["", "Source, pattern, mapping, and M6 output hashes are recorded in `pattern_recall.json`."]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "event_time/pattern_evaluation")
    args = parser.parse_args()
    report = evaluate(args.root, args.output_dir)
    stream = report["modes"]["streaming"]
    print(f"pattern recall complete: exact join {report['join']['exact_source_matches']:,}/{report['join']['pattern_transaction_records']:,}; "
          f"transaction recall {stream['pattern_transaction_recall']:.2%}; rings with any candidate "
          f"{stream['rings_with_any_candidate']:,}/{report['pattern_ring_count']:,}")


if __name__ == "__main__":
    main()
