from __future__ import annotations

import importlib.util
import inspect
import sys
import unittest
from pathlib import Path

import numpy as np

MODULE_PATH = Path(__file__).with_name("analyze_case_segmentation.py")
SPEC = importlib.util.spec_from_file_location("case_segmentation_study", MODULE_PATH)
assert SPEC and SPEC.loader
study = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = study
SPEC.loader.exec_module(study)


class CaseSegmentationTests(unittest.TestCase):
    def test_daily_grouping_matches_existing_transitive_case_policy(self) -> None:
        positions = np.arange(4, dtype=np.int64)
        timestamps = np.asarray([100, 200, 3_600, 3_610], dtype=np.int64)
        source = np.arange(4, dtype=np.int64)
        senders = np.asarray([1, 1, 1, 1], dtype=np.int64)
        receivers = np.asarray([10, 11, 12, 11], dtype=np.int64)
        scores = np.asarray([0.1, 0.2, 0.3, 0.4])
        current = study.build_bucket_cases(positions, timestamps, source, senders, receivers, scores, 86_400)
        expected = study.core.build_cases(positions, timestamps, source, senders, receivers, scores)
        self.assertEqual(
            sorted(sorted(case.members) for case in current),
            sorted(sorted(case.members) for case in expected),
        )
        self.assertEqual([case.members for case in current], [(0, 1, 2, 3)])

    def test_time_bucket_boundary_splits_linked_transactions(self) -> None:
        positions = np.arange(4, dtype=np.int64)
        timestamps = np.asarray([100, 200, 3_600, 3_610], dtype=np.int64)
        source = np.arange(4, dtype=np.int64)
        senders = np.asarray([1, 1, 1, 1], dtype=np.int64)
        receivers = np.asarray([10, 11, 12, 11], dtype=np.int64)
        scores = np.asarray([0.1, 0.2, 0.3, 0.4])
        hourly = study.build_bucket_cases(positions, timestamps, source, senders, receivers, scores, 3_600)
        self.assertEqual(sorted(sorted(case.members) for case in hourly), [[0, 1], [2, 3]])

    def test_cases_partition_candidates_without_label_input(self) -> None:
        positions = np.arange(5, dtype=np.int64)
        timestamps = np.asarray([100, 200, 300, 86_500, 86_600], dtype=np.int64)
        source = np.arange(5, dtype=np.int64)
        senders = np.arange(5, dtype=np.int64)
        receivers = senders + 10
        scores = np.linspace(0.0, 1.0, 5)
        cases = study.build_bucket_cases(positions, timestamps, source, senders, receivers, scores, 900)
        members = [position for case in cases for position in case.members]
        self.assertEqual(sorted(members), list(positions))
        self.assertNotIn("labels", inspect.signature(study.build_bucket_cases).parameters)
        self.assertNotIn("labels", inspect.signature(study.freeze_policy).parameters)

    def test_daily_case_budget_applies_after_bucketing(self) -> None:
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
        policy = study.freeze_policy(mask, scores, arrays, 900)
        self.assertEqual(len(policy.selections[50]), 2)
        self.assertTrue(all(len(cases) == 50 for cases in policy.selections[50]))
        self.assertEqual(sum(policy.eligible_cases_by_day), count)

    def test_invalid_bucket_length_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            study.build_bucket_cases(
                np.asarray([0]), np.asarray([1]), np.asarray([0]), np.asarray([1]), np.asarray([2]), np.asarray([0.5]), 1_000,
            )


if __name__ == "__main__":
    unittest.main()
