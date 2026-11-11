#!/usr/bin/env python3
"""Verify two independently generated case-segmentation reports match."""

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
    parser.add_argument("--first", type=Path, required=True)
    parser.add_argument("--second", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise SystemExit(f"refusing to overwrite determinism record: {args.out}")
    first = json.loads((args.first / "report.json").read_text(encoding="utf-8"))
    second = json.loads((args.second / "report.json").read_text(encoding="utf-8"))
    first.pop("generated_utc", None)
    second.pop("generated_utc", None)
    result = {
        "reports_semantically_identical": first == second,
        "markdown_identical": (args.first / "report.md").read_bytes() == (args.second / "report.md").read_bytes(),
        "budget_csv_identical": (args.first / "budget_summary.csv").read_bytes() == (args.second / "budget_summary.csv").read_bytes(),
        "protected_hashes_before_identical": (args.first / "protected_hashes_before.json").read_bytes() == (args.second / "protected_hashes_before.json").read_bytes(),
        "protected_hashes_after_identical": (args.first / "protected_hashes_after.json").read_bytes() == (args.second / "protected_hashes_after.json").read_bytes(),
        "first_report_sha256": sha256(args.first / "report.json"),
        "second_report_sha256": sha256(args.second / "report.json"),
        "first_budget_csv_sha256": sha256(args.first / "budget_summary.csv"),
        "second_budget_csv_sha256": sha256(args.second / "budget_summary.csv"),
    }
    result["passed"] = all(result[key] for key in (
        "reports_semantically_identical", "markdown_identical", "budget_csv_identical",
        "protected_hashes_before_identical", "protected_hashes_after_identical",
    ))
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write("\n")
    if not result["passed"]:
        raise SystemExit("case-segmentation deterministic comparison failed")


if __name__ == "__main__":
    main()
