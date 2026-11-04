import unittest

import numpy as np

from ml.evaluate_locked_threshold import (
    EXPECTED_LOCKED_THRESHOLD,
    load_locked_threshold,
    passes_promotion_gate,
    score_metrics,
)


def policy_report(threshold=EXPECTED_LOCKED_THRESHOLD):
    return {
        "pipeline": "source_order",
        "model": {"sha256": "model-hash"},
        "features": {"sha256": "feature-hash"},
        "selection": {
            "status": "selected",
            "selection_succeeded": True,
            "selected_threshold": threshold,
            "selected_candidate": {"candidate_count": 73, "point_precision": 71 / 73},
        },
        "test_labels_used_for_selection": False,
    }


class LockedThresholdEvaluationTests(unittest.TestCase):
    def test_rejects_model_or_feature_hash_mismatch(self):
        with self.assertRaisesRegex(ValueError, "model hash"):
            load_locked_threshold(policy_report(), "wrong-model", "feature-hash")
        with self.assertRaisesRegex(ValueError, "feature hash"):
            load_locked_threshold(policy_report(), "model-hash", "wrong-feature")

    def test_reads_locked_threshold_from_policy_report(self):
        threshold, evidence = load_locked_threshold(
            policy_report(), "model-hash", "feature-hash"
        )
        self.assertEqual(threshold, 0.6342798965047625)
        self.assertEqual(threshold, EXPECTED_LOCKED_THRESHOLD)
        self.assertEqual(evidence["candidate_count"], 73)

    def test_test_label_changes_cannot_alter_locked_threshold(self):
        report = policy_report()
        selected_before, _ = load_locked_threshold(report, "model-hash", "feature-hash")
        scores = np.array([0.9, 0.7, 0.2, 0.1])
        first_test_labels = np.array([1, 0, 0, 1])
        changed_test_labels = np.array([0, 1, 1, 0])
        score_metrics(first_test_labels, scores, selected_before)
        score_metrics(changed_test_labels, scores, selected_before)
        selected_after, _ = load_locked_threshold(report, "model-hash", "feature-hash")
        self.assertEqual(selected_before, selected_after)

    def test_promotion_gate_uses_all_three_exact_conditions(self):
        self.assertTrue(passes_promotion_gate(25, 0.90, 0.90))
        self.assertFalse(passes_promotion_gate(24, 1.0, 1.0))
        self.assertFalse(passes_promotion_gate(25, 0.899999, 0.95))
        self.assertFalse(passes_promotion_gate(25, 0.95, 0.899999))


if __name__ == "__main__":
    unittest.main()
