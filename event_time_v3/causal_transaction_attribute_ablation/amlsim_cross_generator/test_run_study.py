import unittest

import numpy as np

from run_study import ReviewCase, build_cases, code_score, freeze_selections, order_cases, posthoc_metrics, write_svg


class CrossGeneratorStudyTests(unittest.TestCase):
    def test_candidate_score_uses_reason_codes_only(self):
        self.assertGreater(code_score("FANIN_4,PASSTHRU_100"), 0)
        self.assertGreater(code_score("CYCLE_3", motif_priority=True), code_score("CYCLE_3"))
        self.assertEqual(code_score(""), 0)

    def test_case_grouping_is_transitive_within_one_day(self):
        arrays = {
            "day": np.array([10, 10, 10]),
            "timestamp": np.array([864001, 864002, 864003]),
            "source": np.array([0, 1, 2]),
            "from": np.array([1, 1, 3]),
            "to": np.array([2, 4, 4]),
        }
        scores = np.array([0.1, 0.2, 0.3])
        cases = build_cases(np.array([0, 1, 2]), arrays, scores)
        self.assertEqual(len(cases), 1)
        self.assertEqual(cases[0].members, (0, 1, 2))
        self.assertEqual(cases[0].score, 0.3)

    def test_case_order_ties_use_time_then_source_then_stable_key(self):
        cases = [
            ReviewCase((0,), 1.0, 20, 3, 0),
            ReviewCase((1,), 1.0, 10, 9, 1),
            ReviewCase((2,), 1.0, 10, 2, 2),
        ]
        self.assertEqual([c.stable_key for c in order_cases(cases)], [2, 1, 0])

    def test_daily_budget_limits_selected_cases_and_takes_no_labels(self):
        n = 60
        arrays = {
            "event": np.arange(n),
            "source": np.arange(n),
            "timestamp": np.arange(n, dtype=np.int64) + 100,
            "from": np.arange(n, dtype=np.int64),
            "to": np.arange(n, dtype=np.int64) + n,
            "day": np.zeros(n, dtype=np.int64),
        }
        mask = np.ones(n, dtype=bool)
        scores = np.arange(n, dtype=np.float64)
        selections, daily = freeze_selections(arrays, {"frozen_ranker": (mask, scores)})
        self.assertEqual(len(selections[("frozen_ranker", 50)]), 50)
        self.assertEqual(len(selections[("frozen_ranker", 100)]), 60)
        self.assertEqual(len(selections[("frozen_ranker", 5000)]), 60)
        self.assertTrue(all(row["selected_cases"] <= row["budget_cases_per_utc_day"] for row in daily))

    def test_empty_baseline_precision_is_undefined(self):
        result = posthoc_metrics(
            np.empty(0, dtype=np.int64),
            np.array([0, 1], dtype=np.int8),
            np.array([-1, 7], dtype=np.int64),
            np.array(["", "cycle"], dtype=object),
            np.array([0, 0], dtype=np.int64),
            {7: "cycle"},
        )
        self.assertIsNone(result["precision"])
        self.assertIsNone(result["precision_95_wilson"]["lower"])

    def test_svg_skips_undefined_precision_points(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path

        rows = [
            {"method": "empty_baseline", "budget_cases_per_utc_day": 50, "precision": None},
            {"method": "empty_baseline", "budget_cases_per_utc_day": 100, "precision": None},
            {"method": "model", "budget_cases_per_utc_day": 50, "precision": 0.01},
            {"method": "model", "budget_cases_per_utc_day": 100, "precision": 0.02},
        ]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "chart.svg"
            write_svg(rows, path, "precision", "test", "precision")
            content = path.read_text()
            self.assertIn("<svg", content)
            self.assertNotIn("None", content)


if __name__ == "__main__":
    unittest.main()
