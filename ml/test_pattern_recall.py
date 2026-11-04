from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

import evaluate_pattern_recall as pattern_recall


class PatternRecallTest(unittest.TestCase):
    def write_fixture(self, root: Path, duplicate_source: bool = False) -> None:
        source_rows = [
            ["2022/09/01 00:00", "001", "A1", "002", "B1", "10.00", "USD", "10.00", "USD", "ACH", "1"],
            ["2022/09/01 00:05", "002", "B1", "003", "C1", "9.00", "USD", "9.00", "USD", "ACH", "1"],
        ]
        if duplicate_source:
            source_rows.append(source_rows[0])
        with (root / "HI-Small_Trans.csv").open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow([f"col{i}" for i in range(11)])
            writer.writerows(source_rows)
        (root / "HI-Small_Patterns.txt").write_text(
            "BEGIN LAUNDERING ATTEMPT - FAN-OUT\n"
            + ",".join(source_rows[0])
            + "\nEND LAUNDERING ATTEMPT - FAN-OUT\n"
            + "BEGIN LAUNDERING ATTEMPT - CYCLE\n"
            + ",".join(source_rows[1])
            + "\nEND LAUNDERING ATTEMPT - CYCLE\n",
            encoding="utf-8",
        )
        mapping_dir = root / "event_time"
        mapping_dir.mkdir()
        with (mapping_dir / "ordered_transactions.csv").open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["SourceRowPosition", "Is_Laundering"])
            writer.writerows([[i, 1] for i in range(len(source_rows))])
        flags = mapping_dir / "m6_final_20261103"
        flags.mkdir()
        for mode in ("streaming", "daily_batch", "weekly_batch"):
            with (flags / f"{mode}_flags.csv").open("w", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(["SourceRowPosition"])
                writer.writerow([0])

    def test_exact_join_and_mode_recall(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.write_fixture(root)
            report = pattern_recall.evaluate(root, root / "results")
            self.assertEqual(report["join"]["exact_source_matches"], 2)
            self.assertEqual(report["join"]["ambiguous_matches"], 0)
            self.assertEqual(report["modes"]["streaming"]["pattern_transaction_hits"], 1)
            self.assertEqual(report["modes"]["streaming"]["pattern_transaction_recall"], 0.5)
            self.assertEqual(report["modes"]["streaming"]["rings_with_any_candidate"], 1)

    def test_duplicate_raw_tuple_is_rejected_as_ambiguous(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.write_fixture(root, duplicate_source=True)
            records = pattern_recall.load_patterns(root / "HI-Small_Patterns.txt")
            with self.assertRaisesRegex(ValueError, "multiplicity"):
                pattern_recall.join_exactly(root / "HI-Small_Trans.csv", records)


if __name__ == "__main__":
    unittest.main()
