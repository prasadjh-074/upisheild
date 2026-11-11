from __future__ import annotations

import importlib.util
import inspect
import csv
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

MODULE_PATH = Path(__file__).with_name("analyze.py")
SPEC = importlib.util.spec_from_file_location("temporal_window_analyze", MODULE_PATH)
assert SPEC and SPEC.loader
analyze = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = analyze
SPEC.loader.exec_module(analyze)


class TemporalWindowAnalysisTests(unittest.TestCase):
    def test_case_grouping_is_transitive_and_preserves_endpoint_roles(self) -> None:
        # 0 joins 1 by sender; 1 joins 2 by receiver. Row 3 has a matching
        # sender/receiver only across roles and must remain separate.
        positions = np.arange(4, dtype=np.int64)
        arrays = {
            "timestamp": np.asarray([100, 110, 120, 130]),
            "source": np.asarray([9, 8, 7, 6]),
            "from": np.asarray([1, 1, 3, 4]),
            "to": np.asarray([5, 6, 6, 1]),
        }
        cases = analyze.build_cases(positions, arrays["timestamp"], arrays["source"], arrays["from"], arrays["to"], np.asarray([1.0, 2.0, 3.0, 10.0]))
        self.assertEqual(sorted(sorted(case.members) for case in cases), [[0, 1, 2], [3]])

    def test_tie_breaking_is_deterministic(self) -> None:
        cases = [
            analyze.ReviewCase((3,), 0.5, 200, 9, 3),
            analyze.ReviewCase((2,), 0.5, 100, 8, 2),
            analyze.ReviewCase((1,), 0.5, 100, 7, 1),
        ]
        self.assertEqual([case.stable_key for case in analyze.rank_cases(cases, 3)], [1, 2, 3])

    def test_daily_budget_is_enforced_and_selection_has_no_label_input(self) -> None:
        count = 120
        arrays = {
            "timestamp": np.concatenate((np.arange(100, 160), np.arange(86_500, 86_560))),
            "source": np.arange(count),
            "from": np.arange(count) * 2,
            "to": np.arange(count) * 2 + 1,
            "day": np.concatenate((np.zeros(60, dtype=np.int64), np.ones(60, dtype=np.int64))),
        }
        mask = np.ones(count, dtype=np.bool_)
        scores = np.linspace(0.0, 1.0, count)
        selections = analyze.freeze_selections(mask, scores, arrays)
        self.assertEqual(len(selections.by_budget[50]), 2)
        self.assertTrue(all(len(day_cases) == 50 for day_cases in selections.by_budget[50]))
        self.assertEqual(sum(selections.eligible_cases_by_day), count)
        self.assertNotIn("labels", inspect.signature(analyze.build_cases).parameters)
        self.assertNotIn("labels", inspect.signature(analyze.freeze_selections).parameters)

    def test_wilson_lower_bound_is_null_without_observations(self) -> None:
        self.assertIsNone(analyze.wilson_lower(0, 0))
        self.assertGreater(analyze.wilson_lower(90, 100), 0.8)

    def test_average_precision_groups_tied_scores(self) -> None:
        labels = np.asarray([1, 0, 1, 0], dtype=np.int8)
        scores = np.asarray([0.9, 0.8, 0.7, 0.6])
        self.assertAlmostEqual(analyze.average_precision(labels, scores), (1.0 + 2.0 / 3.0) / 2.0)
        tied = analyze.average_precision(np.asarray([1, 0], dtype=np.int8), np.asarray([0.5, 0.5]))
        self.assertEqual(tied, 0.5)

    def test_pattern_join_filters_outside_validation_and_ignores_raw_source_labels(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            patterns = root / "patterns.txt"
            source = root / "source.csv"
            outside = ["2022/09/01 00:00", "001", "acct1", "001", "acct2", "10.00", "USD", "10.00", "USD", "ACH", "invalid-outside-label"]
            inside = ["2022/09/01 00:20", "001", "acct3", "001", "acct4", "20.00", "USD", "20.00", "USD", "ACH", "1"]
            patterns.write_text(
                "BEGIN LAUNDERING ATTEMPT - CYCLE\n"
                + ",".join(outside) + "\n"
                + ",".join(inside) + "\nEND LAUNDERING ATTEMPT\n",
                encoding="utf-8",
            )
            with source.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow([f"c{i}" for i in range(11)])
                writer.writerow(outside)
                writer.writerow(inside)
            arrays = {"source_to_local": {1: 0}, "timestamp": np.asarray([1661991600])}
            by_event, rings = analyze.load_validation_patterns(patterns, source, arrays, 1661991600, 1661991600)
            self.assertEqual(by_event, {0: (0, "CYCLE")})
            self.assertEqual(rings, {0: {0}})


if __name__ == "__main__":
    unittest.main()
