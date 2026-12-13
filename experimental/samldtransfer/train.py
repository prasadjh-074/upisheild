"""Fit and freeze one shared-graph learner on the IBM development partitions."""

import argparse
import csv
from datetime import datetime, timezone
from functools import lru_cache
import heapq
from itertools import islice
import json
from pathlib import Path
import platform

import numpy as np

from transfer_protocol import (
    CAP,
    IBM_TRAIN_STOP,
    IBM_VAL_STOP,
    causal_admissions,
    load_bundle,
    rule_scores,
    sha256,
    write_json_new,
)


IBM_HEADER = [
    'Timestamp', 'From Bank', 'Account', 'To Bank', 'Account',
    'Amount Received', 'Receiving Currency', 'Amount Paid', 'Payment Currency',
    'Payment Format', 'Is Laundering',
]
IBM_SHA256 = 'b19d39f515523373f991b689c07e11e7b0b95c17a2c27a87d91584ae16c5b040'
IBM_ORDERED_SHA256 = '4a784da1097993ec917d74862113cb3a67f3a147bd757ec3432ed4cc25635606'
IBM_ORDERED_HEADER = ['EventTimePosition', 'SourceRowPosition', 'Timestamp', 'FromID', 'ToID', 'Amount', 'Is_Laundering']
MIN_ALERTS = 50
PRECISION_FLOOR = 0.5
ROUNDS = 400
PATIENCE = 35
PARAMETERS = {
    'objective': 'binary',
    'metric': 'average_precision',
    'device_type': 'cpu',
    'num_threads': 4,
    'deterministic': True,
    'force_col_wise': True,
    'seed': 20261212,
    'learning_rate': 0.05,
    'max_depth': 4,
    'num_leaves': 16,
    'min_data_in_leaf': 200,
    'max_bin': 63,
    'lambda_l2': 8,
    'min_gain_to_split': 0.01,
    'verbosity': -1,
}


@lru_cache(maxsize=32_768)
def ibm_timestamp(text):
    stamp = datetime.fromisoformat(text.replace('/', '-'))
    return int(stamp.replace(tzinfo=timezone.utc).timestamp())


def load_development_labels(source, rows, format_names, stop, source_size):
    """Fill only the selected source positions, checking each time and format."""
    if len(rows) != stop or source_size < stop:
        raise ValueError('IBM development row dimensions differ')
    selected_positions = rows['source_row']
    if np.any(selected_positions >= source_size) or len(np.unique(selected_positions)) != stop:
        raise ValueError('IBM development row keys are invalid')
    inverse_positions = np.full(source_size, -1, dtype=np.int32)
    inverse_positions[selected_positions] = np.arange(stop, dtype=np.int32)
    labels = np.empty(stop, dtype=np.uint8)
    timestamps, payments = rows['timestamp'], rows['payment_format']
    format_codes = {name.casefold(): code for code, name in enumerate(format_names)}
    selected = observed = 0
    with source.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.reader(stream)
        if next(reader, None) != IBM_HEADER:
            raise ValueError('Unexpected IBM source CSV header')
        for source_index, record in enumerate(reader):
            if source_index >= source_size:
                raise ValueError('IBM source contains extra rows')
            observed += 1
            position = int(inverse_positions[source_index])
            if position < 0:
                continue
            if (len(record) != len(IBM_HEADER)
                    or ibm_timestamp(record[0]) != int(timestamps[position])
                    or format_codes.get(record[9].casefold(), -1) != int(payments[position])):
                raise ValueError(f'IBM development source row {source_index} is misaligned')
            label = record[10]
            if label not in ('0', '1'):
                raise ValueError(f'Nonbinary label at IBM development source row {source_index}')
            labels[position] = label == '1'
            selected += 1
    if observed != source_size or selected != stop:
        raise ValueError('IBM source or development label count differs')
    return labels


def load_ordered_development_labels(mapping, rows):
    # Phase 2 verified this exact mapping against the raw source for every event.
    if sha256(mapping) != IBM_ORDERED_SHA256:
        raise ValueError('Unexpected IBM ordered mapping SHA-256')
    labels = np.empty(len(rows), dtype=np.uint8)
    matched = 0
    with mapping.open(encoding='utf-8', newline='') as stream:
        reader = csv.reader(stream)
        if next(reader, None) != IBM_ORDERED_HEADER:
            raise ValueError('Unexpected IBM ordered mapping header')
        positions, timestamps = rows['source_row'], rows['timestamp']
        for position, record in enumerate(islice(reader, len(rows))):
            if (len(record) != len(IBM_ORDERED_HEADER) or int(record[0]) != position
                    or int(record[1]) != int(positions[position]) or int(record[2]) != int(timestamps[position])
                    or record[6] not in ('0', '1')):
                raise ValueError(f'IBM ordered development label differs at event position {position}')
            labels[position] = record[6] == '1'
            matched += 1
    if matched != len(rows):
        raise ValueError('IBM ordered development labels ended early')
    return labels


def average_precision(scores, labels):
    positives = int(labels.sum())
    if positives == 0:
        return None
    order = np.argsort(-scores, kind='stable')
    ordered = scores[order]
    tie_ends = np.flatnonzero(np.r_[ordered[:-1] != ordered[1:], True])
    cumulative_hits = np.cumsum(labels[order], dtype=np.int64)[tie_ends]
    precisions = cumulative_hits / (tie_ends + 1)
    return float(np.dot(np.diff(cumulative_hits, prepend=0), precisions) / positives)


def select_threshold(scores, labels, timestamps, cap, minimum_alerts, precision_floor, score_floor):
    """Search all eligible tied thresholds with the exact first-eligible queue.

    Activate rows in descending score order. For each UTC day, a max heap
    retains its first cap eligible source positions as earlier rows activate.
    Evaluate a threshold after its entire equal-score group has activated.
    """
    if not len(scores) or scores.shape != labels.shape or scores.shape != timestamps.shape:
        raise ValueError('Missing or misaligned threshold selection data')
    if not np.isfinite(scores).all() or np.any(timestamps[1:] < timestamps[:-1]):
        raise ValueError('Nonfinite scores or unordered timestamps')
    positives = int(labels.sum())
    if positives == 0:
        raise ValueError('Threshold selection requires positive validation labels')
    _, day_codes = np.unique(timestamps // 86400, return_inverse=True)
    heaps = [[] for _ in range(int(day_codes.max()) + 1)]
    order = np.argsort(-scores, kind='stable')
    order = order[scores[order] >= score_floor]
    ordered = scores[order]
    stops = np.flatnonzero(np.r_[ordered[:-1] != ordered[1:], True]) + 1 if len(order) else []
    incumbent = fallback = None
    alerts = hits = start = qualified_count = supported_count = 0
    for stop in stops:
        for raw_index in order[start:stop]:
            index = int(raw_index)
            heap = heaps[day_codes[index]]
            if len(heap) < cap:
                heapq.heappush(heap, -index)
                alerts += 1
                hits += int(labels[index])
            elif index < -heap[0]:
                evicted = -heapq.heapreplace(heap, -index)
                hits += int(labels[index]) - int(labels[evicted])
        start = stop
        if alerts < minimum_alerts:
            continue
        supported_count += 1
        cutoff = float(ordered[stop - 1])
        precision = hits / alerts
        f1 = 2 * hits / (alerts + positives)
        record = {
            'threshold': cutoff,
            'alerts': alerts,
            'true_positives': hits,
            'precision': precision,
            'recall': hits / positives,
            'f1': f1,
        }
        if precision >= precision_floor:
            qualified_count += 1
            priority = (hits, precision, cutoff)
            if incumbent is None or priority > incumbent[0]:
                incumbent = (priority, record)
        priority = (f1, precision, hits, cutoff)
        if fallback is None or priority > fallback[0]:
            fallback = (priority, record)
    if incumbent is not None:
        status, selected = 'validation_gate_passed', incumbent[1]
    elif fallback is not None:
        status, selected = 'benchmark_only_below_validation_precision', fallback[1]
    else:
        status, selected = 'disabled_insufficient_validation_support', None
    return {
        'status': status,
        'threshold': selected['threshold'] if selected else None,
        'selected_validation_point': selected,
        'thresholds_considered': len(stops),
        'thresholds_with_minimum_alerts': supported_count,
        'thresholds_passing_validation_gate': qualified_count,
        'minimum_validation_alerts': minimum_alerts,
        'validation_precision_floor': precision_floor,
        'minimum_eligible_score': score_floor,
    }


def metrics(scores, labels, timestamps, payments, formats, threshold, cap):
    selected = causal_admissions(scores, timestamps, threshold, cap)
    eligible = scores >= threshold if threshold is not None else np.zeros(len(scores), dtype=bool)
    if np.any(selected & ~eligible):
        raise ValueError('Causal queue retained an ineligible transaction')

    def counts(mask):
        picks = selected[mask]
        subset = labels[mask]
        n = len(subset)
        truth = int(subset.sum())
        alerts = int(picks.sum())
        tp = int(subset[picks].sum())
        return {
            'transactions': n, 'positives': truth, 'prevalence': truth / n if n else None,
            'threshold_eligible': int(eligible[mask].sum()), 'alerts': alerts,
            'true_positives': tp, 'false_positives': alerts - tp, 'false_negatives': truth - tp,
            'precision': tp / alerts if alerts else None, 'recall': tp / truth if truth else None,
            'f1': 2 * tp / (truth + alerts) if truth + alerts else None,
            'average_precision': average_precision(scores[mask], subset),
        }

    ach = payments == formats.index('ACH')
    return {
        'all': counts(slice(None)),
        'by_payment_method': {
            'ACH': counts(ach),
            'non-ACH': counts(~ach),
            'Cheque': counts(payments == formats.index('Cheque')),
            'Credit Card': counts(payments == formats.index('Credit Card')),
        },
    }


def time_range(rows):
    return [
        datetime.fromtimestamp(int(rows['timestamp'][pos]), tz=timezone.utc).isoformat()
        for pos in (0, -1)
    ]


def train(bundle, source, out_dir, protocol, ordered_labels=None):
    import lightgbm as lgb

    protocol_digest = sha256(protocol)
    registered = json.loads(protocol.read_bytes())
    manifest, schema, features, rows = load_bundle(bundle)
    schema_digest = sha256(bundle / 'schema.json')
    if (registered['feature_schema_sha256'] != schema_digest
            or registered['queue']['cap'] != CAP
            or registered['threshold_selection']['minimum_admitted'] != MIN_ALERTS
            or registered['threshold_selection']['point_precision_floor'] != PRECISION_FLOOR
            or registered['ibm']['train'] != [0, IBM_TRAIN_STOP]
            or registered['ibm']['validation'] != [IBM_TRAIN_STOP, IBM_VAL_STOP]):
        raise ValueError('Training configuration disagrees with the preregistered protocol')
    if manifest['source']['dataset'] != 'ibm-hi-small':
        raise ValueError('Phase 3 accepts IBM HI-Small only')
    if manifest['source']['source_csv_sha256'] != IBM_SHA256:
        raise ValueError('Unexpected IBM bundle source SHA-256')
    if source is not None and sha256(source) != IBM_SHA256:
        raise ValueError('Unexpected IBM raw source SHA-256')
    if not 0 < IBM_TRAIN_STOP < IBM_VAL_STOP < len(rows):
        raise ValueError('Unexpected IBM partition bounds')
    if rows['timestamp'][IBM_TRAIN_STOP - 1] >= rows['timestamp'][IBM_TRAIN_STOP] or (
        rows['timestamp'][IBM_VAL_STOP - 1] >= rows['timestamp'][IBM_VAL_STOP]
    ):
        raise ValueError('IBM partition breaks a timestamp group')

    out_dir.mkdir(mode=0o700)
    columns = schema['feature_columns']
    formats = schema['payment_format_codes']
    development = rows[:IBM_VAL_STOP]
    if ordered_labels is not None:
        labels = load_ordered_development_labels(ordered_labels, development)
        label_source = {'kind': 'verified ordered mapping', 'sha256': IBM_ORDERED_SHA256}
    else:
        labels = load_development_labels(source, development, formats, IBM_VAL_STOP, len(rows))
        label_source = {'kind': 'raw ledger', 'sha256': IBM_SHA256}
    tr, va = slice(0, IBM_TRAIN_STOP), slice(IBM_TRAIN_STOP, IBM_VAL_STOP)
    train_positives = int(labels[tr].sum())
    if not 0 < train_positives < IBM_TRAIN_STOP:
        raise ValueError('IBM training partition requires both classes')
    parameters = {
        **PARAMETERS,
        'scale_pos_weight': ((IBM_TRAIN_STOP - train_positives) / train_positives) ** 0.5,
    }
    print(f'IBM alignment verified for {IBM_VAL_STOP:,} development transactions', flush=True)
    dtrain = lgb.Dataset(features[tr], label=labels[tr], feature_name=columns)
    dvalid = lgb.Dataset(features[va], label=labels[va], reference=dtrain, feature_name=columns)
    evaluation = {}
    learner = lgb.train(
        parameters, dtrain, num_boost_round=ROUNDS, valid_sets=[dvalid], valid_names=['validation'],
        callbacks=[lgb.early_stopping(PATIENCE, verbose=False), lgb.record_evaluation(evaluation)],
    )
    iteration = int(learner.best_iteration)
    if iteration < 1 or learner.feature_name() != columns:
        raise ValueError('LightGBM output disagrees with locked predictor contract')
    model = out_dir / 'lightgbm.txt'
    with model.open('x', encoding='utf-8') as stream:
        stream.write(learner.model_to_string(num_iteration=iteration))
    print(f'LightGBM selected iteration {iteration} of {len(evaluation["validation"]["average_precision"])}', flush=True)

    scores_by_method = {
        'rules': rule_scores(features[:IBM_VAL_STOP], columns),
        'lightgbm': learner.predict(features[:IBM_VAL_STOP], num_iteration=iteration, num_threads=PARAMETERS['num_threads']),
    }
    methods = {}
    timestamps, payments = development['timestamp'], development['payment_format']
    for name, scores in scores_by_method.items():
        policy = select_threshold(
            scores[va], labels[va], timestamps[va], CAP, MIN_ALERTS, PRECISION_FLOOR,
            score_floor=1 if name == 'rules' else 0,
        )
        threshold = policy['threshold']
        train_metrics = metrics(scores[tr], labels[tr], timestamps[tr], payments[tr], formats, threshold, CAP)
        validation_metrics = metrics(scores[va], labels[va], timestamps[va], payments[va], formats, threshold, CAP)
        selected_point = policy['selected_validation_point']
        if selected_point:
            for field in ('alerts', 'true_positives'):
                if validation_metrics['all'][field] != selected_point[field]:
                    raise ValueError('Selected threshold search disagrees with chronological queue')
        methods[name] = {
            'threshold': threshold,
            'validation_threshold_selection': policy,
            'train_metrics': train_metrics,
            'validation_metrics': validation_metrics,
        }
        print(f'{name}: {policy["status"]}, threshold={threshold}, '
              f'alerts={validation_metrics["all"]["alerts"]}, '
              f'true positives={validation_metrics["all"]["true_positives"]}', flush=True)
    methods['lightgbm'].update({
        'model_sha256': sha256(model),
        'library_version': lgb.__version__,
        'best_iteration': iteration,
        'model_file': model.name,
        'model_format': 'LightGBM text',
        'parameters': parameters,
        'max_iteration': ROUNDS,
        'early_stopping_rounds': PATIENCE,
        'validation_ap_history': evaluation['validation']['average_precision'],
        'feature_importance_gain': dict(zip(
            columns, map(float, learner.feature_importance(importance_type='gain')),
        )),
    })
    lock = {
        'experiment': registered['experiment'],
        'protocol_sha256': protocol_digest,
        'schema_sha256': schema_digest,
        'cap': CAP,
        'methods': methods,
        'training_dataset': {
            'dataset': manifest['source']['dataset'],
            'source_csv_sha256': IBM_SHA256,
            'feature_sha256': manifest['features_f32']['sha256'],
            'row_index_sha256': manifest['rows_bin']['sha256'],
            'train_rows_end_exclusive': [0, IBM_TRAIN_STOP],
            'validation_rows_end_exclusive': [IBM_TRAIN_STOP, IBM_VAL_STOP],
            'train_timestamp_range_utc': time_range(development[tr]),
            'validation_timestamp_range_utc': time_range(development[va]),
            'development_labels_joined': len(labels),
            'label_source': label_source,
            'historical_test_labels_used': 0,
            'saml_d_rows_scored_or_labels_opened': 0,
        },
        'feature_names': columns,
        'code_sha256': {
            'train.py': sha256(Path(__file__)),
            'transfer_protocol.py': sha256(Path(__file__).with_name('transfer_protocol.py')),
        },
        'runtime': {'python_version': platform.python_version(), 'numpy_version': np.__version__},
        'release_status': 'manual_review_only',
        'automated_actions_allowed': False,
    }
    if sha256(protocol) != protocol_digest:
        raise ValueError('Protocol changed during training')
    write_json_new(out_dir / 'lock.json', lock)
    print(f'Frozen Phase 3 lock {sha256(out_dir / "lock.json")}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--ibm-source', type=Path)
    source.add_argument('--ibm-ordered-labels', type=Path)
    parser.add_argument('--out-dir', type=Path, required=True)
    parser.add_argument('--protocol', type=Path, required=True)
    args = parser.parse_args()
    train(args.bundle, args.ibm_source, args.out_dir, args.protocol, args.ibm_ordered_labels)


if __name__ == '__main__':
    main()
