"""Join a sealed, label-free SAML-D replay to outcomes and export aggregate metrics."""

import argparse
from collections import Counter
import csv
from datetime import date, datetime, timedelta
import hashlib
import io
from itertools import islice
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from transfer_protocol import (
    CAP, SAML_START, assert_lock, causal_admissions, load_bundle, sha256, write_json_new,
)


METHODS = ('rules', 'lightgbm')
TARGETS = ('Cheque', 'Credit Card')
HEADER = ('Time', 'Date', 'Sender_account', 'Receiver_account', 'Amount', 'Payment_currency',
          'Received_currency', 'Sender_bank_location', 'Receiver_bank_location', 'Payment_type',
          'Is_laundering', 'Laundering_type')
LABEL_RECORD = np.dtype([('timestamp', '<i8'), ('source_row', '<u4'), ('payment_format', 'u1'),
                         ('positive', '?')])
EPOCH = datetime(1970, 1, 1)
SECOND = timedelta(seconds=1)


def require(condition, message):
    if not condition:
        raise ValueError(message)


class HashingReader(io.RawIOBase):
    """Hash each decompressed byte exactly once as the CSV parser consumes it."""

    def __init__(self, member):
        self.member = member
        self.digest = hashlib.sha256()

    def readable(self):
        return True

    def readinto(self, target):
        data = self.member.read(len(target))
        target[:len(data)] = data
        self.digest.update(data)
        return len(data)


def read_verified_labels(archive, rows, formats, source, start):
    require(sha256(archive) == source['source_archive_sha256'], 'SAML-D archive hash differs')
    codes = {name.casefold(): i for i, name in enumerate(formats)}
    labels = np.empty(len(rows) - start, dtype=bool)
    positives = {}
    warmup_positives = 0
    with ZipFile(archive) as zipped:
        require(zipped.namelist() == ['SAML-D.csv'], 'Unexpected SAML-D archive member')
        with zipped.open('SAML-D.csv') as member:
            hashing_reader = HashingReader(member)
            with io.TextIOWrapper(io.BufferedReader(hashing_reader), encoding='utf-8-sig', newline='') as stream:
                reader = csv.reader(stream)
                require(tuple(next(reader, ())) == HEADER, 'SAML-D header differs')

                def records():
                    for position, row in enumerate(reader):
                        require(len(row) == len(HEADER), f'Column count differs at source row {position}')
                        stamp = datetime.fromisoformat(row[1] + 'T' + row[0])
                        require(stamp.tzinfo is None, f'Unexpected timezone at source row {position}')
                        seconds = (stamp - EPOCH) // SECOND
                        code = codes.get(row[9].casefold())
                        require(code is not None, f'Unknown payment format at source row {position}')
                        label = row[10]
                        require(label in ('0', '1'), f'Nonbinary label at source row {position}')
                        if label == '1' and position >= start:
                            positives[position - start] = (row[2], row[11])
                        yield seconds, position, code, label == '1'

                source_rows = records()
                for left in range(0, len(rows), 100_000):
                    right = min(left + 100_000, len(rows))
                    block = np.fromiter(islice(source_rows, right - left), dtype=LABEL_RECORD)
                    require(len(block) == right - left, 'SAML-D archive ended before the row index')
                    for field in ('timestamp', 'source_row', 'payment_format'):
                        require(np.array_equal(block[field], rows[field][left:right]),
                                f'SAML-D {field} differs near row {left}')
                    boundary = min(max(start - left, 0), len(block))
                    warmup_positives += int(block['positive'][:boundary].sum())
                    if right > start:
                        labels[max(left, start) - start:right - start] = block['positive'][boundary:]
                require(next(source_rows, None) is None, 'SAML-D archive has extra rows')
            require(hashing_reader.digest.hexdigest() == source['source_csv_sha256'], 'SAML-D CSV hash differs')
    require(np.count_nonzero(labels) == len(positives), 'Positive detail alignment differs')
    return labels, positives, warmup_positives


def average_precision(scores, labels):
    """Step-wise average precision with one precision update per distinct score."""
    positives = int(np.count_nonzero(labels))
    if positives == 0:
        return None
    order = np.argsort(scores, kind='stable')
    sorted_scores = scores[order]
    positive_scores = sorted_scores[np.flatnonzero(labels[order])[::-1]]
    alerts = len(scores) - np.searchsorted(sorted_scores, positive_scores, side='left')
    group_tail = np.flatnonzero(np.r_[alerts[:-1] != alerts[1:], True])
    cumulative_tp = group_tail + 1
    weights = np.diff(cumulative_tp, prepend=0) / positives
    return float(np.dot(weights, cumulative_tp / alerts[group_tail]))


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def wilson(successes, trials):
    if trials == 0:
        return None
    z = 1.959963984540054
    p = successes / trials
    adjustment = 1 + z**2 / trials
    center = (p + z**2 / (2 * trials)) / adjustment
    radius = z * (p * (1 - p) / trials + z**2 / (4 * trials**2))**0.5 / adjustment
    return [0.0 if successes == 0 else center - radius,
            1.0 if successes == trials else center + radius]


def operating_metrics(labels, decisions):
    rows = len(labels)
    positives = int(np.count_nonzero(labels))
    alerts = int(np.count_nonzero(decisions))
    tp = int(np.count_nonzero(labels & decisions))
    fp = alerts - tp
    fn = positives - tp
    return {
        'transactions': rows,
        'positives': positives,
        'prevalence': ratio(positives, rows),
        'alerts': alerts,
        'true_positives': tp,
        'false_positives': fp,
        'false_negatives': fn,
        'precision': ratio(tp, alerts),
        'precision_wilson_95': wilson(tp, alerts),
        'recall': ratio(tp, positives),
        'recall_wilson_95': wilson(tp, positives),
        'f1': ratio(2 * tp, 2 * tp + fp + fn),
        'alerts_per_1000_transactions': ratio(1000 * alerts, rows),
        'false_positives_per_1000_transactions': ratio(1000 * fp, rows),
    }


def strata_metrics(scores, labels, eligible, admitted, format_codes, formats):
    masks = {'non-ACH': format_codes != formats.index('ACH')}
    for code in np.unique(format_codes):
        masks[formats[int(code)]] = format_codes == code
    results = {'all': {
        'average_precision': average_precision(scores, labels),
        'threshold_only': operating_metrics(labels, eligible),
        'causal_daily_cap': operating_metrics(labels, admitted),
    }}
    for name, mask in masks.items():
        target = labels[mask]
        results[name] = {
            'average_precision': average_precision(scores[mask], target),
            'threshold_only': operating_metrics(target, eligible[mask]),
            'causal_daily_cap': operating_metrics(target, admitted[mask]),
        }
    return results


def date_string(day):
    return (date(1970, 1, 1) + timedelta(days=int(day))).isoformat()


def daily_results(timestamps, labels, decisions, cap):
    days = timestamps // 86_400
    breaks = np.r_[0, np.flatnonzero(days[1:] != days[:-1]) + 1, len(days)]
    boundaries = list(zip(breaks[:-1], breaks[1:]))
    rows = []
    for start, stop in boundaries:
        part = slice(start, stop)
        individual = {
            'utc_day': date_string(days[start]),
            'transactions': int(stop - start),
            'positives': int(labels[part].sum()),
        }
        for method, (eligible, admitted) in decisions.items():
            selected = admitted[part]
            tp = int(np.count_nonzero(selected & labels[part]))
            alerts = int(selected.sum())
            individual[method] = {
                'eligible': int(eligible[part].sum()),
                'alerts': alerts,
                'true_positives': tp,
                'false_positives': alerts - tp,
            }
        rows.append(individual)
    summary = {}
    for method in decisions:
        alerts = np.array([row[method]['alerts'] for row in rows])
        true_positives = np.array([row[method]['true_positives'] for row in rows])
        summary[method] = {
            'days_with_transactions': len(rows),
            'days_with_alerts': int(np.count_nonzero(alerts)),
            'days_at_cap': int(np.count_nonzero(alerts == cap)),
            'days_with_true_positive': int(np.count_nonzero(true_positives)),
            'mean_alerts': float(np.mean(alerts)),
            'median_alerts': float(np.median(alerts)),
            'p90_alerts': float(np.quantile(alerts, 0.9, method='higher')),
            'max_alerts': int(np.max(alerts)),
            'mean_true_positives': float(np.mean(true_positives)),
            'mean_false_positives': float(np.mean(alerts - true_positives)),
        }
    return summary, rows


def concentration(positions, positive_details, timestamps):
    sender_counts, type_counts, day_counts = Counter(), Counter(), Counter()
    for pos in positions:
        sender, typology = positive_details[int(pos)]
        sender_counts[sender] += 1
        type_counts[typology] += 1
        day_counts[date_string(timestamps[pos] // 86_400)] += 1
    largest_sender = max(sender_counts.values(), default=0)
    largest_day = max(day_counts.values(), default=0)
    return {
        'transactions': len(positions),
        'distinct_senders': len(sender_counts),
        'largest_sender_count': largest_sender,
        'largest_sender_share': ratio(largest_sender, len(positions)),
        'detected_days': len(day_counts),
        'largest_day_count': largest_day,
        'largest_day_share': ratio(largest_day, len(positions)),
        'count_by_typology': dict(sorted(type_counts.items())),
        'count_by_date': dict(sorted(day_counts.items())),
    }


def gate_assessment(results, paired):
    rules = results['rules']
    model = results['lightgbm']

    def measure(method, stratum):
        return method[stratum]['causal_daily_cap']

    def difference(a, b):
        return a - b if a is not None and b is not None else None

    recall_lift = difference(measure(model, 'non-ACH')['recall'], measure(rules, 'non-ACH')['recall'])
    precision_lift = difference(measure(model, 'all')['precision'], measure(rules, 'all')['precision'])
    target_lift = {title: difference(measure(model, title)['recall'], measure(rules, title)['recall'])
                   for title in TARGETS}
    gains = paired['non-ACH']['lightgbm_only']
    checks = {
        'overall_precision_preserved': precision_lift is not None and precision_lift >= -1e-12,
        'non_ach_recall_gain_at_least_5_percentage_points': recall_lift is not None and recall_lift >= 0.05 - 1e-12,
        'target_format_recall_preserved': all(value is not None and value >= -1e-12 for value in target_lift.values()),
        'target_formats_have_at_least_50_positives_each': all(measure(model, title)['positives'] >= 50 for title in TARGETS),
        'lightgbm_has_at_least_50_alerts': measure(model, 'all')['alerts'] >= 50,
        'non_ach_gains_span_multiple_senders_and_days': gains['distinct_senders'] > 1 and gains['detected_days'] > 1,
    }
    return {
        'passed': all(checks.values()),
        'comparison': 'Shared-feature LightGBM versus shared-graph rules under the same causal daily cap',
        'checks': checks,
        'overall_precision_difference_percentage_points': None if precision_lift is None else 100 * precision_lift,
        'non_ach_recall_difference_percentage_points': None if recall_lift is None else 100 * recall_lift,
        'target_recall_difference_percentage_points': {key: None if value is None else 100 * value
                                                       for key, value in target_lift.items()},
        'scope': 'Synthetic transfer evidence for a potential future manual-review study',
    }


def load_sealed_scores(scores_dir, seal, lock, timestamps):
    require(set(seal['methods']) == set(METHODS), 'Sealed method set differs')
    require(set(lock['methods']) == set(METHODS), 'Locked method set differs')
    arrays = {}
    for method in METHODS:
        artifacts = seal['methods'][method]
        require(set(artifacts) == {'scores', 'admitted'}, f'Sealed artifact set differs for {method}')
        loaded = {}
        score_dtypes = (np.dtype('<f8'),) if method == 'lightgbm' else (np.dtype('<f4'), np.dtype('<f8'))
        for kind, dtypes in [('scores', score_dtypes), ('admitted', (np.dtype('?'),))]:
            artifact = artifacts[kind]
            filename = f'{method}_{kind}.npy'
            require(artifact['file'] == filename, f'Sealed file name differs for {filename}')
            path = scores_dir / filename
            require(sha256(path) == artifact['sha256'], f'Sealed hash differs for {filename}')
            value = np.load(path, mmap_mode='r', allow_pickle=False)
            require(value.shape == timestamps.shape and value.dtype in dtypes, f'Bad shape or dtype for {filename}')
            loaded[kind] = value
        scores, admitted = loaded['scores'], loaded['admitted']
        require(np.all(np.isfinite(scores)), f'Nonfinite score for {method}')
        threshold = lock['methods'][method]['threshold']
        eligible = np.zeros(len(scores), dtype=bool) if threshold is None else scores.astype(np.float64) >= threshold
        rederived = causal_admissions(scores, timestamps, threshold, CAP)
        require(np.array_equal(admitted, rederived) and np.all(~admitted | eligible),
                f'Sealed admissions disagree with causal cap for {method}')
        arrays[method] = (scores, eligible, admitted)
    return arrays


def evaluate(args):
    require(not args.out.exists(), 'Evaluation output already exists')
    manifest, schema, _, full_rows = load_bundle(args.bundle)
    source = manifest['source']
    require(source['dataset'] == 'saml-d-v2', 'Phase 4 requires the pinned SAML-D bundle')
    schema_digest = sha256(args.bundle / 'schema.json')
    lock = assert_lock(args.lock, args.model, schema_digest)
    seal = json.loads(args.seal.read_bytes())
    protocol_digest = sha256(args.protocol)
    lock_digest = sha256(args.lock)
    bundle_digest = sha256(args.bundle / 'manifest.json')
    require(protocol_digest == lock['protocol_sha256'] == seal['protocol_sha256'], 'Protocol hash differs')
    require(lock_digest == seal['lock_sha256'], 'Model lock hash differs')
    require(bundle_digest == seal['bundle_manifest_sha256'], 'Scoring bundle hash differs')
    require((seal['eval_start'], seal['eval_stop'], seal['cap']) == (SAML_START, len(full_rows), CAP),
            'Sealed evaluation window or cap differs')
    rows = full_rows[SAML_START:]
    timestamps = rows['timestamp']
    formats = schema['payment_format_codes']

    arrays = load_sealed_scores(args.scores_dir, seal, lock, timestamps)
    print(f'Verified sealed scores and causal admissions for {len(rows):,} SAML-D rows', flush=True)
    labels, positive_details, warmup_positives = read_verified_labels(
        args.archive, full_rows, formats, source, SAML_START,
    )
    require(len(labels) == 9_454_937 and len(positive_details) == 9_817 and warmup_positives == 56,
            'Outcome totals differ from the pinned Phase 1 audit')
    codes = rows['payment_format']
    results = {method: strata_metrics(scores, labels, eligible, admitted, codes, formats)
               for method, (scores, eligible, admitted) in arrays.items()}
    daily_summary, daily = daily_results(timestamps, labels, {method: data[1:] for method, data in arrays.items()}, CAP)
    require(len(daily) == 319 and all(item['max_alerts'] <= CAP for item in daily_summary.values()), 'Daily audit disagrees')

    positive_positions = np.flatnonzero(labels)
    rule_hits = arrays['rules'][2][positive_positions]
    model_hits = arrays['lightgbm'][2][positive_positions]
    paired = {}
    for name, selected in [('all', np.ones(len(positive_positions), dtype=bool)),
                           ('non-ACH', codes[positive_positions] != formats.index('ACH'))]:
        paired[name] = {
            'both_detected': int(np.count_nonzero(selected & rule_hits & model_hits)),
            'rules_only': concentration(positive_positions[selected & rule_hits & ~model_hits],
                                        positive_details, timestamps),
            'lightgbm_only': concentration(positive_positions[selected & model_hits & ~rule_hits],
                                           positive_details, timestamps),
            'neither_detected': int(np.count_nonzero(selected & ~rule_hits & ~model_hits)),
        }
    typology_counts = Counter(typology for _, typology in positive_details.values())
    typologies = {}
    for method, (_, eligible, admitted) in arrays.items():
        eligible_counts = Counter(positive_details[int(pos)][1] for pos in np.flatnonzero(labels & eligible))
        admitted_counts = Counter(positive_details[int(pos)][1] for pos in np.flatnonzero(labels & admitted))
        typologies[method] = {
            name: {'positives': count, 'eligible_true_positives': eligible_counts[name],
                   'capped_true_positives': admitted_counts[name], 'capped_recall': admitted_counts[name] / count}
            for name, count in sorted(typology_counts.items())
        }
    return {
        'phase': 4,
        'scope': 'Cross-generator synthetic evaluation after Phase 3 model and threshold freeze',
        'dataset': 'SAML-D v2',
        'evaluation_rows_start_inclusive_stop_exclusive': [SAML_START, len(full_rows)],
        'warmup_rows': SAML_START,
        'warmup_positives_excluded': warmup_positives,
        'protocol_sha256': protocol_digest,
        'model_lock_sha256': lock_digest,
        'scores_and_admissions_seal_sha256': sha256(args.seal),
        'bundle_manifest_sha256': bundle_digest,
        'archive_sha256': source['source_archive_sha256'],
        'csv_sha256': source['source_csv_sha256'],
        'verified_row_join': ['original source row', 'UTC-convention timestamp', 'normalized payment format'],
        'daily_transaction_cap': CAP,
        'cap_policy': 'First eligible events in chronological timestamp/source-row order per UTC day',
        'precision_intervals': 'Descriptive Wilson 95% intervals. Transactions can cluster by day and sender.',
        'average_precision': 'Uses all scores with ties grouped at their shared threshold',
        'methods': results,
        'daily_summary': daily_summary,
        'days': daily,
        'paired_positive_detections': paired,
        'published_typology_recall': typologies,
        'manual_review_study_gate': gate_assessment(results, paired),
        'release_status': 'manual_review_only',
        'automated_actions_allowed': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('bundle', 'archive', 'protocol', 'lock', 'model', 'scores-dir', 'seal', 'out'):
        parser.add_argument(f'--{name}', type=Path, required=True)
    args = parser.parse_args()
    result = evaluate(args)
    write_json_new(args.out, result)
    for method, metrics in result['methods'].items():
        all_rows = metrics['all']['causal_daily_cap']
        print(f'{method}: {all_rows["alerts"]:,} alerts, {all_rows["true_positives"]:,} true positives')
    print(f'Wrote aggregate SAML-D evidence to {args.out}')


if __name__ == '__main__':
    main()
