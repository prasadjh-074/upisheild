import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from train import (
    IBM_HEADER, IBM_ORDERED_HEADER, average_precision, load_development_labels,
    load_ordered_development_labels, select_threshold,
)
from transfer_protocol import ROW_DTYPE, sha256


class ThresholdSelectionTest(unittest.TestCase):
    def test_heap_search_matches_chronological_brute_force_with_ties(self):
        rng = np.random.default_rng(97)
        timestamps = np.repeat([100, 200, 86400, 86500, 2 * 86400], 14)
        cap, minimum_alerts, precision_floor = 5, 8, 0.50
        for case in range(20):
            with self.subTest(case=case):
                labels = rng.integers(0, 2, size=len(timestamps))
                scores = rng.integers(0, 8, size=len(timestamps)).astype(np.float64)
                positives = int(labels.sum())
                supported, qualified = [], []
                for cutoff in np.unique(scores[scores >= 1]):
                    picked = {}
                    hits = 0
                    for t, score, label in zip(timestamps, scores, labels):
                        day = t // 86400
                        if score >= cutoff and picked.get(day, 0) < cap:
                            picked[day] = picked.get(day, 0) + 1
                            hits += label
                    alerts = sum(picked.values())
                    if alerts >= minimum_alerts:
                        precision = hits / alerts
                        supported.append((2 * hits / (alerts + positives), precision, hits, cutoff))
                        if precision >= precision_floor:
                            qualified.append((hits, precision, cutoff))
                selected = select_threshold(scores, labels, timestamps, cap, minimum_alerts, precision_floor, 1)
                expected = max(qualified)[-1] if qualified else max(supported)[-1] if supported else None
                self.assertEqual(selected['threshold'], expected)
                self.assertEqual(selected['thresholds_with_minimum_alerts'], len(supported))
                self.assertEqual(selected['thresholds_passing_validation_gate'], len(qualified))

    def test_tie_group_has_one_outcome_and_uses_source_order(self):
        decision = select_threshold(
            np.array([0.9, 0.9]),
            np.array([0, 1]),
            np.array([100, 100]),
            cap=1,
            minimum_alerts=1,
            precision_floor=0.5,
            score_floor=0,
        )
        self.assertEqual(decision['thresholds_considered'], 1)
        self.assertEqual(decision['status'], 'benchmark_only_below_validation_precision')
        self.assertEqual(decision['selected_validation_point']['true_positives'], 0)

    def test_zero_signal_is_ineligible_even_if_insufficient_support(self):
        result = select_threshold(
            np.array([0.0, 0.0, 1.0]),
            np.array([1, 0, 0]),
            np.array([100, 120, 130]),
            cap=3,
            minimum_alerts=2,
            precision_floor=0.5,
            score_floor=1,
        )
        self.assertIsNone(result['threshold'])
        self.assertEqual(result['status'], 'disabled_insufficient_validation_support')

    def test_average_precision_integrates_whole_tie_groups(self):
        self.assertAlmostEqual(average_precision(np.array([0.9, 0.9, 0.4]), np.array([1, 0, 1])), 7 / 12)


class LabelJoinTest(unittest.TestCase):
    def test_join_uses_only_selected_source_rows_and_checks_alignment(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / 'ibm.csv'
            with source.open('w', encoding='utf-8', newline='') as stream:
                writer = csv.writer(stream)
                writer.writerow(IBM_HEADER)
                writer.writerow(['1970/01/01 00:01', '1', 'A', '2', 'B', '1', 'USD', '1', 'USD', 'Cheque', '1'])
                writer.writerow(['excluded', '1', 'A', '2', 'B', '1', 'USD', '1', 'USD', 'ACH', 'never read'])
                writer.writerow(['1970/01/01 00:00', '2', 'B', '1', 'A', '1', 'USD', '1', 'USD', 'ACH', '0'])
            row_dtype = [('timestamp', '<i8'), ('source_row', '<u4'), ('payment_format', 'u1')]
            rows = np.array([(0, 2, 0), (60, 0, 1)], dtype=row_dtype)
            labels = load_development_labels(source, rows, ['ACH', 'Cheque'], 2, 3)
            np.testing.assert_array_equal(labels, [0, 1])
            rows['payment_format'][1] = 0
            with self.assertRaisesRegex(ValueError, 'misaligned'):
                load_development_labels(source, rows, ['ACH', 'Cheque'], 2, 3)

    def test_ordered_mapping_stops_at_development_boundary(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'ordered.csv'
            with path.open('w', encoding='utf-8', newline='') as stream:
                writer = csv.writer(stream)
                writer.writerow(IBM_ORDERED_HEADER)
                writer.writerows([(0, 2, 0, 4, 5, 100, 0), (1, 1, 60, 5, 7, 200, 1), ('excluded',)])
            rows = np.array([(0, 2, 0), (60, 1, 1)], dtype=ROW_DTYPE)
            with patch('train.IBM_ORDERED_SHA256', sha256(path)):
                np.testing.assert_array_equal(load_ordered_development_labels(path, rows), [0, 1])
                rows['source_row'][1] = 3
                with self.assertRaisesRegex(ValueError, 'differs at event position'):
                    load_ordered_development_labels(path, rows)


if __name__ == '__main__':
    unittest.main()
