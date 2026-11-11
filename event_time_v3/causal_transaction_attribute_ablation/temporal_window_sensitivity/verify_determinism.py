#!/usr/bin/env python3
"""Compare two temporal-window runs and write deterministic evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--first-signals", type=Path, required=True)
    parser.add_argument("--second-signals", type=Path, required=True)
    parser.add_argument("--first-results", type=Path, required=True)
    parser.add_argument("--second-results", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise SystemExit(f"refusing to overwrite determinism record: {args.out}")

    signal_evidence = {}
    for window in ("24h", "7d", "30d"):
        first_csv = args.first_signals / f"window_{window}/signals.csv"
        second_csv = args.second_signals / f"window_{window}/signals.csv"
        first_summary = json.loads((args.first_signals / f"window_{window}/summary.json").read_text(encoding="utf-8"))
        second_summary = json.loads((args.second_signals / f"window_{window}/summary.json").read_text(encoding="utf-8"))
        signal_evidence[window] = {
            "first_signals_sha256": sha256(first_csv),
            "second_signals_sha256": sha256(second_csv),
            "signals_identical": sha256(first_csv) == sha256(second_csv),
            "summary_identical": first_summary == second_summary,
        }

    first_json = json.loads((args.first_results / "report.json").read_text(encoding="utf-8"))
    second_json = json.loads((args.second_results / "report.json").read_text(encoding="utf-8"))
    first_json.pop("generated_utc", None)
    second_json.pop("generated_utc", None)
    evidence = {
        "analysis_reports_semantically_identical": first_json == second_json,
        "report_markdown_identical": (args.first_results / "report.md").read_bytes() == (args.second_results / "report.md").read_bytes(),
        "budget_csv_identical": (args.first_results / "budget_summary.csv").read_bytes() == (args.second_results / "budget_summary.csv").read_bytes(),
        "protected_hashes_before_identical": (args.first_results / "protected_hashes_before.json").read_bytes() == (args.second_results / "protected_hashes_before.json").read_bytes(),
        "protected_hashes_after_identical": (args.first_results / "protected_hashes_after.json").read_bytes() == (args.second_results / "protected_hashes_after.json").read_bytes(),
        "signals": signal_evidence,
    }
    evidence["passed"] = bool(
        evidence["analysis_reports_semantically_identical"]
        and evidence["report_markdown_identical"]
        and evidence["budget_csv_identical"]
        and evidence["protected_hashes_before_identical"]
        and evidence["protected_hashes_after_identical"]
        and all(item["signals_identical"] and item["summary_identical"] for item in signal_evidence.values())
    )
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(evidence, stream, indent=2, sort_keys=True)
        stream.write("\n")
    if not evidence["passed"]:
        raise SystemExit("determinism check failed; see output file")


if __name__ == "__main__":
    main()
