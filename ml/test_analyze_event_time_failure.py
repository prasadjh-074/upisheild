import unittest

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score

from ml.analyze_event_time_failure import metrics, univariate_strength


class UnivariateStrengthTests(unittest.TestCase):
    def test_grouped_statistics_match_sklearn_with_ties(self):
        labels = np.array([0, 1, 0, 1, 0, 1, 1, 0], dtype=np.int8)
        values = np.array([1.0, 2.0, 1.0, 3.0, 0.0, 2.0, 2.0, 0.0])
        actual = univariate_strength(labels, values)
        self.assertAlmostEqual(actual["ap_raw"], average_precision_score(labels, values), places=14)
        self.assertAlmostEqual(actual["ap_reversed"], average_precision_score(labels, -values), places=14)
        self.assertAlmostEqual(actual["roc_auc"], roc_auc_score(labels, values), places=14)

    def test_split_metrics_include_explicit_positive_negative_score_overlap(self):
        labels = np.array([0, 1, 0, 1], dtype=np.int8)
        scores = np.array([0.1, 0.2, 0.8, 0.9])
        overlap = metrics(labels, scores, 0.5)["scores"]["overlap"]
        self.assertIn("histogram_overlap_coefficient_100_equal_width_bins", overlap)
        self.assertIn("positive_fraction_below_negative_median", overlap)
        self.assertEqual(overlap["common_score_range"], [0.2, 0.8])


if __name__ == "__main__":
    unittest.main()
