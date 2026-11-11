#!/usr/bin/env python3
"""Report exact pattern coverage for the isolated one/two-signal replay."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml"))
from evaluate_pattern_recall import join_exactly, load_patterns  # noqa: E402


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_positions(path: Path) -> set[int]:
    result: set[int] = set()
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or "SourceRowPosition" not in reader.fieldnames:
            raise ValueError(f"{path} lacks SourceRowPosition")
        for row in reader:
            result.add(int(row["SourceRowPosition"]))
    return result


def evaluate(root: Path, out_dir: Path) -> dict[str, object]:
    source = root / "HI-Small_Trans.csv"
    patterns_path = root / "HI-Small_Patterns.txt"
    mapping_path = root / "event_time_v3/ordered_transactions.csv"
    records = load_patterns(patterns_path)
    source_map = join_exactly(source, records)
    for record in records:
        record["source_position"] = source_map[record["raw"]].pop(0)
    if len({int(row["source_position"]) for row in records}) != len(records):
        raise ValueError("pattern rows did not map one-to-one to unique source rows")

    pattern_positions = {int(item["source_position"]) for item in records}
    mapped: set[int] = set()
    mapping_rows = 0
    with mapping_path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            mapping_rows += 1
            source_position = int(row["SourceRowPosition"])
            if source_position in pattern_positions:
                if row["Is_Laundering"] != "1":
                    raise ValueError(f"pattern source row {source_position} is not labeled positive")
                mapped.add(source_position)
    if mapped != pattern_positions:
        raise ValueError("not all exact pattern source positions map into event-time v3")

    by_ring: dict[int, list[dict[str, object]]] = defaultdict(list)
    by_type: dict[str, list[dict[str, object]]] = defaultdict(list)
    for record in records:
        by_ring[int(record["ring_id"])].append(record)
        by_type[str(record["pattern"])].append(record)

    variants: dict[str, object] = {}
    for name in ("two_signal", "one_signal"):
        path = out_dir / f"{name}_candidates.csv"
        candidates = load_positions(path)
        any_rings = [ring for ring, rows in by_ring.items() if any(int(row["source_position"]) in candidates for row in rows)]
        full_rings = [ring for ring, rows in by_ring.items() if all(int(row["source_position"]) in candidates for row in rows)]
        per_type: dict[str, object] = {}
        for pattern_name, rows in sorted(by_type.items()):
            ring_ids = {int(row["ring_id"]) for row in rows}
            hits = sum(int(row["source_position"]) in candidates for row in rows)
            ring_any = sum(any(int(row["source_position"]) in candidates for row in by_ring[ring]) for ring in ring_ids)
            ring_full = sum(all(int(row["source_position"]) in candidates for row in by_ring[ring]) for ring in ring_ids)
            per_type[pattern_name] = {
                "transactions": len(rows), "hits": hits, "transaction_recall": hits / len(rows),
                "rings": len(ring_ids), "rings_with_any_candidate": ring_any,
                "rings_fully_covered": ring_full,
            }
        hits = sum(int(row["source_position"]) in candidates for row in records)
        variants[name] = {
            "candidate_rows": len(candidates),
            "pattern_transactions": len(records),
            "pattern_transaction_hits": hits,
            "pattern_transaction_recall": hits / len(records),
            "rings": len(by_ring),
            "rings_with_any_candidate": len(any_rings),
            "rings_fully_covered": len(full_rings),
            "by_pattern": per_type,
        }

    doc: dict[str, object] = {
        "analysis": "retrospective exact-row pattern coverage for an offline one-signal vs two-signal account-rule ablation",
        "pattern_join": {
            "method": "exact equality of all 11 original transaction columns",
            "pattern_rows": len(records), "rings": len(by_ring),
            "mapping_rows": mapping_rows, "unmatched": 0, "ambiguous": 0,
        },
        "candidate_metrics": json.loads((out_dir / "metrics.json").read_text(encoding="utf-8")),
        "variants": variants,
        "limitations": [
            "The one-signal candidate volume is a counterfactual and is not a recommended production policy.",
            "This ablation contains account rules only; it excludes temporal cycle/chain detector candidates.",
            "Pattern coverage is conditional on the 3,209 rows listed in HI-Small_Patterns.txt.",
            "Results are retrospective and do not establish prospective precision or performance.",
        ],
        "hashes": {
            "source_transactions_sha256": sha256(source),
            "patterns_sha256": sha256(patterns_path),
            "mapping_sha256": sha256(mapping_path),
            "one_signal_candidates_sha256": sha256(out_dir / "one_signal_candidates.csv"),
            "two_signal_candidates_sha256": sha256(out_dir / "two_signal_candidates.csv"),
        },
    }
    json_path = out_dir / "pattern_coverage.json"
    md_path = out_dir / "pattern_coverage.md"
    for path in (json_path, md_path):
        if path.exists():
            raise FileExistsError(f"refusing to overwrite {path}")
    json_path.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_markdown(doc, md_path)
    return doc


def write_markdown(doc: dict[str, object], path: Path) -> None:
    variants = doc["variants"]
    lines = [
        "# Account-rule one-signal ablation: supplied-pattern coverage", "",
        "This is a retrospective offline counterfactual. Production rules and release artifacts were not changed.", "",
        "## Candidate volume and labeled transaction metrics", "",
        "| Variant | Candidate rows | Positive rows | Precision | Recall | Pattern transactions hit | Pattern recall | Rings with any | Fully covered rings |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name in ("two_signal", "one_signal"):
        m = doc["candidate_metrics"][name]
        p = variants[name]
        lines.append(
            f"| {name.replace('_', ' ')} | {m['candidate_rows']:,} | {m['candidate_positive_rows']:,} | {m['precision']:.3%} | {m['recall']:.2%} | "
            f"{p['pattern_transaction_hits']:,}/{p['pattern_transactions']:,} | {p['pattern_transaction_recall']:.2%} | "
            f"{p['rings_with_any_candidate']:,}/{p['rings']:,} ({p['rings_with_any_candidate']/p['rings']:.2%}) | "
            f"{p['rings_fully_covered']:,}/{p['rings']:,} ({p['rings_fully_covered']/p['rings']:.2%}) |"
        )
    lines += ["", "## By pattern type", "", "| Pattern | Two-signal transaction recall | One-signal transaction recall | One-signal rings with any | One-signal fully covered |", "|---|---:|---:|---:|---:|"]
    for name in sorted(variants["one_signal"]["by_pattern"]):
        two = variants["two_signal"]["by_pattern"][name]
        one = variants["one_signal"]["by_pattern"][name]
        lines.append(f"| {name} | {two['hits']}/{two['transactions']} ({two['transaction_recall']:.2%}) | {one['hits']}/{one['transactions']} ({one['transaction_recall']:.2%}) | {one['rings_with_any_candidate']}/{one['rings']} | {one['rings_fully_covered']}/{one['rings']} |")
    lines += ["", "## Interpretation", "", "The relaxed one-signal variant raises pattern transaction recall substantially but flags more than half of all transactions and has very low labeled precision. It is not a viable alert policy as-is. The two-signal comparator counts account-rule candidates only, so its row totals differ from the production M6 stream, which also includes temporal detector candidates and can record separate endpoint candidates.", ""]
    lines.extend(f"- {item}" for item in doc["limitations"])
    lines += ["", "Exact joins and input/output hashes are recorded in `pattern_coverage.json`."]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--out-dir", type=Path, default=ROOT / "event_time_v3/pattern_ablation")
    args = parser.parse_args()
    doc = evaluate(args.root, args.out_dir)
    print(f"pattern ablation coverage saved: {len(doc['variants']['one_signal']['by_pattern'])} types; exact rows={doc['pattern_join']['pattern_rows']}")


if __name__ == "__main__":
    main()
