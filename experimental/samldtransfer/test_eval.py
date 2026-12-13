"""Tests use fixture outcomes only."""

from collections import Counter
import csv
import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

import numpy as np

from eval import (
    HEADER, LABEL_RECORD, METHODS, average_precision, daily_results, gate_assessment,
    load_sealed_scores, operating_metrics, read_verified_labels,
)
from transfer_protocol import CAP, causal_admissions


class TestEvaluation(unittest.TestCase):
    def test_ap_groups_all_equal_scores(self):
        scores = np.array([0.2, 0.7, 0.7, 0.7, 0.1])
        labels = np.array([True, True, False, False, False])
        self.assertAlmostEqual(average_precision(scores, labels), (1 / 3 + 2 / 4) / 2)
        self.assertAlmostEqual(average_precision(np.ones(5), labels), 0.4)
        self.assertIsNone(average_precision(scores, np.zeros(5, dtype=bool)))
        self.assertAlmostEqual(average_precision(scores[::-1], labels[::-1]), (1 / 3 + 2 / 4) / 2)

    def test_metrics_and_days(self):
        when = np.array([0, 0, 86_400, 86_401], dtype=np.int64)
        scores = np.array([1.0, 1.0, 0.2, 0.9])
        labels = np.array([False, True, False, True])
        eligible = scores >= 0.5
        admitted = causal_admissions(scores, when, 0.5, 1)
        self.assertEqual(admitted.tolist(), [True, False, False, True])
        metrics = operating_metrics(labels, admitted)
        self.assertEqual(metrics['precision'], 0.5)
        self.assertEqual(metrics['recall'], 0.5)
        self.assertEqual(metrics['false_positives_per_1000_transactions'], 250)
        low, high = metrics['precision_wilson_95']
        self.assertLess(low, 0.5)
        self.assertGreater(high, 0.5)
        self.assertIsNone(operating_metrics(labels, ~np.ones_like(labels))['precision'])
        summary, days = daily_results(when, labels, {'rules': (eligible, admitted)}, 1)
        self.assertEqual(summary['rules']['days_at_cap'], 2)
        self.assertEqual(summary['rules']['days_with_true_positive'], 1)
        self.assertEqual(days[1]['utc_day'], '1970-01-02')

    def test_seal_preserves_float64_cutoff_and_detects_tampering(self):
        times = np.array([0, 1], dtype=np.int64)
        threshold = float(np.nextafter(np.float64(0.5), np.float64(1.0)))
        seal = {'methods': {}}
        lock = {'methods': {}}
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)
            for method in METHODS:
                score = np.array([0.5, threshold], dtype=np.float64)
                admit = causal_admissions(score, times, threshold, CAP)
                self.assertEqual(admit.tolist(), [False, True])
                lock['methods'][method] = {'threshold': threshold}
                seal['methods'][method] = {}
                for kind, data in [('scores', score), ('admitted', admit)]:
                    file = path / f'{method}_{kind}.npy'
                    np.save(file, data)
                    seal['methods'][method][kind] = {
                        'file': file.name, 'sha256': hashlib.sha256(file.read_bytes()).hexdigest(),
                    }
            arrays = load_sealed_scores(path, seal, lock, times)
            self.assertEqual(arrays['lightgbm'][1].tolist(), [False, True])
            # Re-hash a semantically wrong admission file to exercise the causal validator.
            file = path / 'lightgbm_admitted.npy'
            np.save(file, np.array([True, True]))
            seal['methods']['lightgbm']['admitted']['sha256'] = hashlib.sha256(file.read_bytes()).hexdigest()
            with self.assertRaisesRegex(ValueError, 'causal cap'):
                load_sealed_scores(path, seal, lock, times)
            np.save(file, np.array([True, False]))
            with self.assertRaisesRegex(ValueError, 'Sealed hash'):
                load_sealed_scores(path, seal, lock, times)

    def test_outcome_join_checks_source_identity(self):
        raw = io.StringIO(newline='')
        writer = csv.writer(raw)
        writer.writerow(HEADER)
        writer.writerow(['00:00:00', '1970-01-01', '001', '002', '1', 'USD', 'USD',
                         'A', 'B', 'Debit card', '1', 'Chain'])
        writer.writerow(['00:00:02', '1970-01-01', '003', '004', '1', 'USD', 'USD',
                         'A', 'B', 'Credit card', '1', 'Fan_In'])
        writer.writerow(['00:00:03', '1970-01-01', '004', '003', '2', 'USD', 'USD',
                         'B', 'A', 'Debit card', '0', 'Normal'])
        csv_bytes = raw.getvalue().encode('utf-8')
        rows = np.array([(0, 0, 0, False), (2, 1, 1, False), (3, 2, 0, False)], dtype=LABEL_RECORD)
        with tempfile.TemporaryDirectory() as work:
            archive = Path(work) / 'fixture.zip'
            with ZipFile(archive, 'w') as output:
                output.writestr('SAML-D.csv', csv_bytes)
            source = {'source_csv_sha256': hashlib.sha256(csv_bytes).hexdigest(),
                      'source_archive_sha256': hashlib.sha256(archive.read_bytes()).hexdigest()}
            formats = ['Debit Card', 'Credit Card']
            labels, metadata, warmup = read_verified_labels(archive, rows, formats, source, 1)
            self.assertEqual(labels.tolist(), [True, False])
            self.assertEqual(Counter(typology for _, typology in metadata.values()), {'Fan_In': 1})
            self.assertEqual(warmup, 1)
            rows['source_row'][1] = 0
            with self.assertRaisesRegex(ValueError, 'source_row differs'):
                read_verified_labels(archive, rows, formats, source, 1)

    def test_gate_requires_preserving_each_target_recall(self):
        def stratum(precision, recall):
            return {'causal_daily_cap': {'precision': precision, 'recall': recall,
                                         'positives': 100, 'alerts': 100}}
        paired = {'non-ACH': {'lightgbm_only': {'distinct_senders': 3, 'detected_days': 3}}}
        rules = {name: stratum(0.1, 0.1) for name in ('all', 'non-ACH', 'Cheque', 'Credit Card')}
        model = {name: stratum(0.2, 0.2) for name in rules}
        self.assertTrue(gate_assessment({'rules': rules, 'lightgbm': model}, paired)['passed'])
        model['Credit Card'] = stratum(0.2, 0.09)
        result = gate_assessment({'rules': rules, 'lightgbm': model}, paired)
        self.assertFalse(result['passed'])
        self.assertFalse(result['checks']['target_format_recall_preserved'])


if __name__ == '__main__':
    unittest.main()
