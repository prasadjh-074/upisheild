"""Release-gate regression tests for source-order feedback evaluation."""

from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

import feedback_workflow as workflow


ROOT = Path(__file__).resolve().parents[1]


class FeedbackWorkflowReleaseGateTests(unittest.TestCase):
    def test_current_held_out_model_fails_promotion_at_67_31_percent(self) -> None:
        report = json.loads((ROOT / "ml/source_order_drift_report.json").read_text(encoding="utf-8"))
        held_out = report["validation_test_metrics"]["test"]

        self.assertEqual(held_out["alert_count"], 208)
        self.assertEqual(held_out["true_positives"], 140)
        self.assertEqual(held_out["false_positives"], 68)
        self.assertAlmostEqual(held_out["precision_at_threshold"], 0.6730769230769231)
        self.assertAlmostEqual(held_out["precision_95_ci_wilson"]["lower"], 0.6066923951856412)

        gate = workflow.promotion_gate(held_out)
        self.assertFalse(gate["passed"])
        self.assertEqual(gate["alert_count"], 208)  # The volume condition passes.
        self.assertLess(gate["precision"], 0.90)
        self.assertLess(gate["wilson_95_lower"], 0.90)

        release = json.loads((ROOT / "ml/release_status.json").read_text(encoding="utf-8"))
        self.assertEqual(release["release_status"], "manual_review_only")
        self.assertFalse(release["automated_actions_allowed"])
        self.assertEqual(release["historical_full_file_replay"]["review_candidates"], 741)
        self.assertEqual(release["historical_full_file_replay"]["status"], "manual_review_only")

    def test_threshold_selection_cannot_use_evaluation_window_labels(self) -> None:
        labels = np.asarray([0, 1, 0, 1], dtype=np.int8)
        scores = np.asarray([0.1, 0.9, 0.2, 0.8], dtype=np.float64)

        # A bad provenance range is rejected before any evaluation-label metric
        # function is called, so those labels cannot influence threshold choice.
        with mock.patch.object(workflow.drift, "metrics_for_window") as metrics:
            with self.assertRaisesRegex(ValueError, "evaluation labels cannot be used"):
                workflow.evaluate_labeled_window(
                    labels,
                    scores,
                    threshold=0.5,
                    selection_start=100,
                    selection_end=205,
                    evaluation_start=200,
                )
            metrics.assert_not_called()

        # End-exclusive adjacency is valid: selection uses only rows before the
        # evaluation begins.
        with mock.patch.object(workflow.drift, "metrics_for_window", return_value={"ok": True}) as metrics:
            result = workflow.evaluate_labeled_window(
                labels,
                scores,
                threshold=0.5,
                selection_start=100,
                selection_end=200,
                evaluation_start=200,
            )
        self.assertEqual(result, {"ok": True})
        metrics.assert_called_once_with(labels, scores, 0.5)

    def test_manual_release_only_emits_review_decisions(self) -> None:
        self.assertEqual(workflow.decision_for_score(0.9, 0.5, "manual_review_only"), "manual_review_candidate")
        self.assertEqual(workflow.decision_for_score(0.4, 0.5, "manual_review_only"), "below_threshold")

    def test_history_drift_analysis_reads_only_rows_before_evaluation(self) -> None:
        class FixedModel:
            def predict(self, features: np.ndarray) -> np.ndarray:
                return np.full(features.shape[0], 0.25, dtype=np.float64)

        with tempfile.TemporaryDirectory() as temp_dir:
            history_path = Path(temp_dir) / "history.csv"
            with history_path.open("w", encoding="utf-8", newline="") as target:
                writer = csv.writer(target)
                writer.writerow([*workflow.FEATURE_COLUMNS, "Is_Laundering"])
                # The rows after the evaluation start are deliberately positive;
                # they must not be ingested into the prior-history drift metrics.
                writer.writerows([[str(row + 1) for _ in workflow.FEATURE_COLUMNS] + [str(int(row >= 4))] for row in range(8)])

            with mock.patch.object(workflow.pl, "read_csv", wraps=workflow.pl.read_csv) as read_csv:
                _file_hash, blocks = workflow.prior_history_block_metrics(
                    history_path,
                    history_end=4,
                    model=FixedModel(),
                    threshold=0.2,
                )

        self.assertEqual(read_csv.call_args.kwargs["n_rows"], 4)

        self.assertEqual(sum(block["rows"] for block in blocks), 4)
        self.assertTrue(
            all(block["row_range"]["row_position_end_exclusive"] <= 4 for block in blocks)
        )


if __name__ == "__main__":
    unittest.main()
