import csv
import json
from pathlib import Path
import tempfile
import unittest

from compare import DAY, LABEL_FIELDS, SCORE_FIELDS, admit, assess, evaluate
from freeze import sha256


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.lock = self.root / 'protocol.json'
        self.policy = {
            'target_formats': ['Cheque', 'Credit Card'],
            'minimum_positive_transactions_per_target_format': 50,
            'minimum_ensemble_alerts': 50,
            'minimum_non_ach_recall_gain_percentage_points': 5,
        }
        self.lock.write_text(json.dumps({
            'methods': {'rules': {'threshold': 1}, 'phase4': {'threshold': .2}, 'ensemble': {'threshold': .4}},
            'daily_queue': {'daily_max_transaction_alerts': 100},
            'advance_for_manual_review': self.policy,
        }))

    def write(self, name, fields, rows):
        path = self.root / name
        with path.open('x', newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(fields)
            writer.writerows(rows)
        return path

    def test_causal_cutoff_tie_order_and_daily_reset(self):
        rows = [(5, i, 'Cheque', 1, .2, .4) for i in range(100)]
        rows += [(5, 100, 'Cheque', 1, .9, .95), (DAY, 101, 'Credit Card', 1, .19, .4)]
        scores = self.write('scores.csv', SCORE_FIELDS, rows)
        first, replay = self.root / 'first', self.root / 'replay'
        admit(self.lock, scores, first, 'fixture')
        admit(self.lock, scores, replay, 'fixture')
        self.assertEqual((first / 'queue_seal.json').read_bytes(), (replay / 'queue_seal.json').read_bytes())
        self.assertEqual((first / 'decisions.csv').read_bytes(), (replay / 'decisions.csv').read_bytes())

        labels = self.write('labels.csv', LABEL_FIELDS, [(i, int(i in (0, 100, 101))) for i in range(len(rows))])
        out = self.root / 'metrics.json'
        evaluate(self.lock, first, labels, out)
        metrics = json.loads(out.read_bytes())
        selected = metrics['by_method']
        self.assertEqual((selected['ensemble']['all']['alerts'], selected['ensemble']['all']['tp']), (101, 2))
        self.assertEqual((selected['phase4']['all']['alerts'], selected['phase4']['all']['tp']), (100, 1))
        self.assertEqual(metrics['advance_for_manual_review']['status'], 'NOT_ASSESSED')

    def test_rejects_labels_in_scores_and_duplicate_source_rows(self):
        rows = [(0, 0, 'ACH', 0, .2, .4, 1)]
        scores = self.write('label_leak.csv', SCORE_FIELDS + ('is_laundering',), rows)
        with self.assertRaisesRegex(ValueError, 'Expected exactly'):
            admit(self.lock, scores, self.root / 'reject', 'fixture')
        duplicates = [row[:-1] for row in rows] + [(1, 0, 'ACH', 1, .2, .4)]
        scores = self.write('duplicate.csv', SCORE_FIELDS, duplicates)
        with self.assertRaisesRegex(ValueError, 'duplicate source row'):
            admit(self.lock, scores, self.root / 'duplicates', 'fixture')

    def test_rejects_unknown_independence_and_label_misalignment(self):
        scores = self.write('scores.csv', SCORE_FIELDS, [(60, 3, 'ACH', 1, .25, .45)])
        run = self.root / 'queue'
        with self.assertRaisesRegex(ValueError, 'qualification'):
            admit(self.lock, scores, run, 'independent')
        admit(self.lock, scores, run, 'fixture')
        labels = self.write('labels.csv', LABEL_FIELDS, [(4, 0)])
        with self.assertRaisesRegex(ValueError, 'do not match'):
            evaluate(self.lock, run, labels, self.root / 'invalid.json')
        with (run / 'decisions.csv').open('a') as stream:
            stream.write('\n')
        with self.assertRaisesRegex(ValueError, 'changed after sealing'):
            evaluate(self.lock, run, labels, self.root / 'invalid.json')

    def test_precision_loss_blocks_advancement_even_with_recall_gain(self):
        def values(precision, recall):
            return {
                'all': {'precision': precision, 'alerts': 100}, 'non-ACH': {'recall': recall},
                'format:Cheque': {'recall': recall, 'positives': 60},
                'format:Credit Card': {'recall': recall, 'positives': 60},
            }

        methods = {'rules': values(.3, .2), 'phase4': values(.5, .3), 'ensemble': values(.49, .5)}
        self.assertEqual(assess('independent', methods, self.policy)['status'], 'NO_ADVANCE')
        methods['ensemble'] = values(.5, .5)
        self.assertEqual(assess('independent', methods, self.policy)['status'], 'CHECK_SCENARIO_CONCENTRATION')

    def test_independent_source_must_match_score_hash_and_history(self):
        scores = self.write('scores.csv', SCORE_FIELDS, [(DAY, 3, 'Cheque', 1, .25, .45)])
        qualification = self.root / 'qualification.json'
        data = {
            'data_admission_passed': True, 'source_sha256': 'fixture',
            'protocol_sha256': sha256(self.lock), 'scores_sha256': 'wrong',
            'observation_start_utc': 0, 'evaluation_start_utc': DAY, 'evaluation_end_utc': 2 * DAY,
        }
        qualification.write_text(json.dumps(data))
        run = self.root / 'queue'
        with self.assertRaisesRegex(ValueError, 'locked score file'):
            admit(self.lock, scores, run, 'independent', qualification)
        data.update(scores_sha256=sha256(scores), observation_start_utc=1)
        qualification.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, 'preceding history'):
            admit(self.lock, scores, run, 'independent', qualification)
        data['observation_start_utc'] = 0
        qualification.write_text(json.dumps(data))
        admit(self.lock, scores, run, 'independent', qualification)
        labels = self.write('labels.csv', LABEL_FIELDS, [(3, 1)])
        out = self.root / 'metrics.json'
        evaluate(self.lock, run, labels, out)
        self.assertEqual(json.loads(out.read_bytes())['advance_for_manual_review']['status'], 'INSUFFICIENT_EVIDENCE')


if __name__ == '__main__':
    unittest.main()
