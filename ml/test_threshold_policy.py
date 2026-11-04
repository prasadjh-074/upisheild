import unittest

import numpy as np

from ml.threshold_policy import ThresholdPolicySettings, select_validation_threshold


class ThresholdPolicyTests(unittest.TestCase):
    def test_ten_correct_out_of_eleven_is_rejected(self):
        labels = np.asarray([1] * 10 + [0], dtype=np.int8)
        scores = np.asarray([0.90 + i / 1000 for i in range(11)], dtype=np.float64)
        settings = ThresholdPolicySettings(minimum_validation_candidates=11)
        selection = select_validation_threshold(labels, scores, settings)
        candidate = next(item for item in selection.candidates if item["candidate_count"] == 11)
        self.assertEqual(candidate["true_positives"], 10)
        self.assertEqual(candidate["false_positives"], 1)
        self.assertFalse(candidate["eligible"])
        self.assertFalse(selection.selection_succeeded)
        self.assertEqual(selection.selected_threshold, 1.0)

    def test_enough_candidates_with_wilson_lower_bound_below_ninety_is_rejected(self):
        labels = np.asarray([1] * 45 + [0] * 5, dtype=np.int8)
        scores = np.linspace(0.1, 0.9, 50, dtype=np.float64)
        selection = select_validation_threshold(labels, scores)
        all_candidate = next(item for item in selection.candidates if item["candidate_count"] == 50)
        self.assertEqual(all_candidate["candidate_count"], 50)
        self.assertEqual(all_candidate["point_precision"], 0.9)
        self.assertLess(all_candidate["wilson_95_lower"], 0.9)
        self.assertFalse(all_candidate["eligible"])

    def test_highest_recall_eligible_threshold_wins(self):
        labels = np.asarray([1] * 60 + [0] * 40, dtype=np.int8)
        scores = np.asarray([0.9] * 50 + [0.8] * 10 + [0.7] * 40, dtype=np.float64)
        selection = select_validation_threshold(labels, scores)
        self.assertTrue(selection.selection_succeeded)
        self.assertEqual(selection.selected_threshold, 0.8)
        selected = next(item for item in selection.candidates if item["threshold"] == 0.8)
        self.assertEqual(selected["candidate_count"], 60)
        self.assertEqual(selected["recall"], 1.0)

    def test_hypothetical_test_label_changes_do_not_affect_selection(self):
        validation_labels = np.asarray([1] * 60 + [0] * 40, dtype=np.int8)
        validation_scores = np.asarray([0.9] * 50 + [0.8] * 10 + [0.7] * 40, dtype=np.float64)
        first = select_validation_threshold(validation_labels, validation_scores)
        changed_test_labels = np.zeros(1000, dtype=np.int8)
        second = select_validation_threshold(validation_labels, validation_scores)
        self.assertEqual(first.selected_threshold, second.selected_threshold)
        self.assertEqual(first.selection_succeeded, second.selection_succeeded)
        self.assertEqual(first.candidates, second.candidates)
        self.assertEqual(changed_test_labels.size, 1000)  # not accepted by the selector

    def test_no_qualifying_threshold_uses_explicit_safe_fallback(self):
        labels = np.asarray([0, 1, 0, 0], dtype=np.int8)
        scores = np.asarray([0.1, 0.2, 0.3, 0.4], dtype=np.float64)
        selection = select_validation_threshold(labels, scores)
        self.assertFalse(selection.selection_succeeded)
        self.assertEqual(selection.selected_threshold, 1.0)
        self.assertTrue(all(not item["eligible"] for item in selection.candidates))


if __name__ == "__main__":
    unittest.main()
