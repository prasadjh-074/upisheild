"""Focused regression tests for the case review queue and chronological split."""

import unittest

import numpy as np

from compare import EDGE_DTYPE, case_metrics, review_cases
from transfer_protocol import causal_admissions


class ReviewCasesTest(unittest.TestCase):
    def test_connections_order_pattern_union_and_day_isolation(self):
        timestamps = np.array([1, 2, 2, 86400])
        edges = np.array([(1, 2, 4), (3, 5, 8), (2, 3, 16), (1, 3, 0)], dtype=EDGE_DTYPE)
        scores = np.array([0.9, 0.5, 0.8, 0.8])
        queue = review_cases(timestamps, edges, scores, np.ones(4, dtype=bool), edges["motif"], 1)
        self.assertEqual(queue[0]["cases"], [{"members": [0, 1, 2], "pattern_mask": 28}])
        self.assertEqual(queue[0]["individual_transactions"], [0])
        self.assertEqual(queue[1]["cases"][0]["members"], [3])
        results = case_metrics(queue, np.array([False, True, True, False]), timestamps)
        self.assertEqual(results["cases"]["positive_transactions"], 2)
        self.assertEqual(results["cases"]["positive_review_items"], 1)
        self.assertEqual(results["individual_transactions"]["positive_transactions"], 0)

    def test_future_tie_cannot_take_an_already_reserved_transaction_slot(self):
        timestamps = np.array([1, 1, 1, 86400])
        scores = np.array([0.5, 0.9, 0.99, 0.8])
        np.testing.assert_array_equal(causal_admissions(scores, timestamps, 0.5, 1),
                                      [True, False, False, True])

    def test_case_priority_uses_peak_then_source_position(self):
        timestamps = np.ones(4, dtype=np.int64)
        edges = np.array([(1, 3, 0), (4, 5, 0), (1, 2, 0), (6, 7, 0)], dtype=EDGE_DTYPE)
        scores = np.array([0.1, 0.8, 0.8, 0.8])
        queue = review_cases(timestamps, edges, scores, np.ones(4, dtype=bool), edges["motif"], 2)
        self.assertEqual([case["members"] for case in queue[0]["cases"]], [[0, 2], [1]])
        self.assertEqual(queue[0]["individual_transactions"], [1, 2])


if __name__ == "__main__":
    unittest.main()
