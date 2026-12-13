"""Admit transactions from frozen scores, then measure the sealed decisions."""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
from itertools import zip_longest
import json
import math
from pathlib import Path

from freeze import sha256


METHODS = ('rules', 'phase4', 'ensemble')
KEY = ('timestamp', 'source_row_position', 'payment_format')
SCORE_FIELDS = KEY + tuple(f'{name}_score' for name in METHODS)
DECISION_FIELDS = KEY + tuple(f'{name}_{field}' for name in METHODS for field in ('eligible', 'admitted'))
LABEL_FIELDS = ('source_row_position', 'is_laundering')
DAY = 86400


def reader(stream, fields):
    rows = csv.DictReader(stream)
    if tuple(rows.fieldnames or []) != fields:
        raise ValueError(f'Expected exactly the columns {fields}')
    for row in rows:
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f'Wrong number of columns on CSV line {rows.line_num}')
        yield row


def write_json(path, result):
    with path.open('x', encoding='utf-8') as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write('\n')


def admit(lock_path, score_path, out, scope, qualification=None):
    lock_bytes = lock_path.read_bytes()
    lock_hash = hashlib.sha256(lock_bytes).hexdigest()
    lock = json.loads(lock_bytes)
    thresholds = {name: lock['methods'][name]['threshold'] for name in METHODS}
    cap = lock['daily_queue']['daily_max_transaction_alerts']
    before = sha256(score_path)
    window = None
    qualification_hash = None
    if scope == 'independent':
        if qualification is None:
            raise ValueError('Independent evaluation requires approved source qualification evidence')
        qualification_bytes = qualification.read_bytes()
        qualification_hash = hashlib.sha256(qualification_bytes).hexdigest()
        evidence = json.loads(qualification_bytes)
        if evidence['data_admission_passed'] is not True or not evidence['source_sha256']:
            raise ValueError('Independent source did not pass the admission checks')
        if evidence['protocol_sha256'] != lock_hash or evidence['scores_sha256'] != before:
            raise ValueError('Source qualification does not identify this locked score file')
        observed_start, start, end = (evidence[k] for k in ('observation_start_utc', 'evaluation_start_utc', 'evaluation_end_utc'))
        if not (observed_start <= start - DAY and start < end):
            raise ValueError('Evaluation interval lacks its required preceding history')
        window = (start, end)

    out.mkdir(parents=True, exist_ok=False)
    decisions = out / 'decisions.csv'
    previous, day, count = None, None, 0
    seen = set()
    used = Counter()
    with score_path.open(newline='', encoding='utf-8') as source, decisions.open('x', newline='', encoding='utf-8') as target:
        writer = csv.DictWriter(target, DECISION_FIELDS)
        writer.writeheader()
        for row in reader(source, SCORE_FIELDS):
            timestamp, position = int(row['timestamp']), int(row['source_row_position'])
            key = (timestamp, position)
            if (previous is not None and key <= previous) or position < 0 or position in seen:
                raise ValueError(f'Out of order or duplicate source row {position}')
            if window is not None and not (window[0] <= timestamp < window[1]):
                raise ValueError(f'Score for row {position} is outside the qualified interval')
            if not row['payment_format'].strip():
                raise ValueError(f'Missing payment format at row {position}')
            previous = key
            seen.add(position)
            if timestamp // DAY != day:
                day = timestamp // DAY
                used.clear()
            result = {k: row[k] for k in KEY}
            for name in METHODS:
                score = float(row[f'{name}_score'])
                if not (math.isfinite(score) and 0 <= score <= 1) or (name == 'rules' and score not in (0, 1)):
                    raise ValueError(f'Invalid {name} score at row {position}')
                eligible = score >= thresholds[name]
                allowed = eligible and used[name] < cap
                used[name] += allowed
                result[f'{name}_eligible'] = int(eligible)
                result[f'{name}_admitted'] = int(allowed)
            writer.writerow(result)
            count += 1
    if not count or before != sha256(score_path) or lock_hash != sha256(lock_path):
        raise ValueError('Score input is empty, or scores or protocol changed during admission')
    write_json(out / 'queue_seal.json', {
        'scope': scope, 'rows': count, 'protocol_sha256': lock_hash, 'scores_sha256': before,
        'decisions_sha256': sha256(decisions), 'qualification_sha256': qualification_hash,
        'daily_cap': cap, 'labels_seen_by_admission': False,
    })


def wilson(k, n):
    if not n:
        return None
    q = k / n
    z = 1.95996398454
    center = (q + z * z / (2 * n)) / (1 + z * z / n)
    radius = z * math.sqrt(q * (1 - q) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [max(0.0, center - radius), min(1.0, center + radius)]


def counts_to_metrics(counts):
    rows, positives, eligible, alerts, tp = counts
    return {
        'rows': rows, 'positives': positives, 'eligible': eligible, 'alerts': alerts, 'tp': tp,
        'fp': alerts - tp, 'fn': positives - tp,
        'precision': tp / alerts if alerts else None, 'precision_wilson95': wilson(tp, alerts),
        'recall': tp / positives if positives else None, 'recall_wilson95': wilson(tp, positives),
    }


def assess(scope, result, policy):
    if scope != 'independent':
        return {'status': 'NOT_ASSESSED', 'reason': 'Advancement requires a qualified independent evaluation'}
    rules, phase4, ensemble = (result[name] for name in METHODS)
    targets = [f'format:{name}' for name in policy['target_formats']]
    target_support = all(ensemble.get(k, {}).get('positives', 0) >= policy['minimum_positive_transactions_per_target_format'] for k in targets)
    supported = target_support and ensemble['all']['alerts'] >= policy['minimum_ensemble_alerts']
    precision_defined = all(method['all']['precision'] is not None for method in (rules, phase4, ensemble))
    if not supported or not precision_defined:
        return {'status': 'INSUFFICIENT_EVIDENCE', 'target_support': target_support, 'precision_defined': precision_defined}
    gain = ensemble['non-ACH']['recall'] - max(rules['non-ACH']['recall'], phase4['non-ACH']['recall'])
    checks = {
        'non_ach_gain': gain >= policy['minimum_non_ach_recall_gain_percentage_points'] / 100,
        'overall_precision': ensemble['all']['precision'] >= max(rules['all']['precision'], phase4['all']['precision']),
        'cheque_and_card_recall': all(ensemble[k]['recall'] >= max(rules[k]['recall'], phase4[k]['recall']) for k in targets),
    }
    return {'status': 'CHECK_SCENARIO_CONCENTRATION' if all(checks.values()) else 'NO_ADVANCE',
            'non_ach_recall_gain_percentage_points': 100 * gain, 'checks': checks}


def evaluate(lock_path, run, label_path, output):
    seal = json.loads((run / 'queue_seal.json').read_bytes())
    decisions = run / 'decisions.csv'
    decision_hash = sha256(decisions)
    if seal['protocol_sha256'] != sha256(lock_path) or seal['decisions_sha256'] != decision_hash:
        raise ValueError('Queue or protocol changed after sealing')
    labels_sha = sha256(label_path)
    totals = defaultdict(lambda: [0, 0, 0, 0, 0])
    daily = defaultdict(lambda: [0, 0, 0, 0, 0])
    rows = 0
    with decisions.open(newline='', encoding='utf-8') as selection, label_path.open(newline='', encoding='utf-8') as labels:
        for row, truth in zip_longest(reader(selection, DECISION_FIELDS), reader(labels, LABEL_FIELDS)):
            if row is None or truth is None or int(row['source_row_position']) != int(truth['source_row_position']):
                raise ValueError('Label rows do not match the sealed transaction keys and order')
            label = int(truth['is_laundering'])
            if label not in (0, 1):
                raise ValueError('A transaction label is not binary')
            day = int(row['timestamp']) // DAY
            payment_format = row['payment_format']
            for name in METHODS:
                eligible, admitted = (int(row[f'{name}_{field}']) for field in ('eligible', 'admitted'))
                if not 0 <= admitted <= eligible <= 1:
                    raise ValueError('Invalid sealed eligibility or admission')
                groups = ['all', f'format:{payment_format}']
                if payment_format != 'ACH':
                    groups.append('non-ACH')
                for group in groups:
                    for bucket in (totals[name, group], daily[name, day, group]):
                        bucket[0] += 1
                        bucket[1] += label
                        bucket[2] += eligible
                        bucket[3] += admitted
                        bucket[4] += label and admitted
            rows += 1
    if rows != seal['rows'] or sha256(label_path) != labels_sha or sha256(decisions) != decision_hash:
        raise ValueError('Evaluation inputs changed or row counts disagree with the seal')
    if any(counts[3] > seal['daily_cap'] for counts in daily.values()):
        raise ValueError('Sealed decisions exceeded the daily limit')

    result = {name: {group: counts_to_metrics(value) for (method, group), value in sorted(totals.items()) if method == name} for name in METHODS}
    by_day = {name: {} for name in METHODS}
    for (name, day, group), counts in sorted(daily.items()):
        by_day[name].setdefault(str(day), {})[group] = counts_to_metrics(counts)
    policy = json.loads(lock_path.read_bytes())['advance_for_manual_review']
    write_json(output, {
        'scope': seal['scope'], 'rows': rows, 'protocol_sha256': seal['protocol_sha256'],
        'queue_seal_sha256': sha256(run / 'queue_seal.json'), 'labels_sha256': labels_sha,
        'daily_cap': seal['daily_cap'], 'by_method': result,
        'by_utc_day': by_day,
        'advance_for_manual_review': assess(seal['scope'], result, policy),
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lock', type=Path, required=True)
    commands = parser.add_subparsers(dest='stage', required=True)
    admission = commands.add_parser('admit')
    admission.add_argument('--scores', type=Path, required=True)
    admission.add_argument('--out-dir', type=Path, required=True)
    admission.add_argument('--scope', required=True, choices=('fixture', 'historical', 'independent'))
    admission.add_argument('--qualification', type=Path)
    evaluation = commands.add_parser('evaluate')
    evaluation.add_argument('--run-dir', type=Path, required=True)
    evaluation.add_argument('--labels', type=Path, required=True)
    evaluation.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.stage == 'admit':
        admit(args.lock, args.scores, args.out_dir, args.scope, args.qualification)
    else:
        evaluate(args.lock, args.run_dir, args.labels, args.out)


if __name__ == '__main__':
    main()
