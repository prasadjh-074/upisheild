import unittest

import numpy as np

from ml.train_event_time_lgbm import nearest_timestamp_boundary, select_validation_threshold


class EventTimeTrainingPolicyTests(unittest.TestCase):
    def test_split_boundary_never_splits_equal_timestamp_group(self):
        timestamps = np.asarray([1, 1, 1, 2, 3, 3, 4, 5, 5], dtype=np.int64)
        boundary = nearest_timestamp_boundary(timestamps, target=4, lower=1, upper=8)
        self.assertNotEqual(timestamps[boundary - 1], timestamps[boundary])

    def test_nonqualifying_validation_uses_explicit_nonpassing_fallback(self):
        labels = np.asarray([0, 1, 0], dtype=np.int8)
        scores = np.asarray([0.1, 0.2, 0.3], dtype=np.float64)
        threshold, target_met = select_validation_threshold(labels, scores, target_precision=0.90)
        self.assertFalse(target_met)
        self.assertEqual(threshold, 1.0)
        self.assertFalse(bool((scores >= threshold).any()))


if __name__ == "__main__":
    unittest.main()
