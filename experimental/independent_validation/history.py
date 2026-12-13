"""Prepare a diagnostic replay from previously examined, locked HI-Small evidence."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from compare import LABEL_FIELDS, SCORE_FIELDS, admit, evaluate, write_json
from freeze import ROOT, load, sha256, verified_file


PHASE4 = 'reports/ml/phase4/work'
RECOVERY = 'reports/ml/ml_recovery_20261116'
PHASE1 = 'reports/final_completion/phase1/run1'
ARCHIVED_HASHES = 'reports/ml/non_ach_recovery_20261116/protected_before.json'
ORDERED_MAPPING = 'event_time/ordered_transactions.csv'


def run(lock_path, out):
    base = load(ARCHIVED_HASHES)
    lock = json.loads(lock_path.read_bytes())
    start, end = lock['development_rows']['previously_examined_history']
    phase4 = f'{PHASE4}/predictions/lgb_original_historical_test.npy'
    ensemble = f'{RECOVERY}/work/{load(lock["methods"]["ensemble"]["manifest"]["path"])["selected"]}_historical.npy'
    formats = f'{RECOVERY}/work/format_codes.npy'
    # Phase 1 verified that all availability modes produced identical underlying
    # detections. Use detection time and row key only, without batch availability.
    rule_file = f'{PHASE1}/daily_batch_flags.csv'
    pinned = [verified_file(path, base[path]) for path in (phase4, ensemble, formats, rule_file, ORDERED_MAPPING)]

    def vector(path, length):
        data = np.load(ROOT / path, mmap_mode='r', allow_pickle=False)
        if data.shape != (length,):
            raise ValueError(f'Unexpected data shape for {path}')
        return data

    times, sources = (np.empty(end, dtype=np.int64) for _ in range(2))
    with (ROOT / ORDERED_MAPPING).open(newline='', encoding='utf-8') as f:
        rows = 0
        for row in csv.DictReader(f):
            if rows >= end or int(row['EventTimePosition']) != rows:
                raise ValueError('Non-contiguous historical event-time mapping')
            times[rows], sources[rows] = int(row['Timestamp']), int(row['SourceRowPosition'])
            rows += 1
        if rows != end:
            raise ValueError('Historical event-time mapping has the wrong length')
    format_index = vector(formats, end)[start:end]
    names = load(f'{RECOVERY}/format_contract.json')['names']
    if not np.all((format_index >= 0) & (format_index < len(names))):
        raise ValueError('A saved format code is outside the frozen format vocabulary')
    p4, ens = vector(phase4, end - start), vector(ensemble, end - start)
    if sources.min() != 0 or sources.max() != end - 1 or len(np.unique(sources)) != end:
        raise ValueError('Saved event-time source positions are not an exact source-row permutation')
    if np.any(times[1:] < times[:-1]) or np.any((times[1:] == times[:-1]) & (sources[1:] <= sources[:-1])):
        raise ValueError('Saved event-time order differs from the locked contract')
    time_by_source = np.empty_like(times)
    time_by_source[sources] = times
    matches = np.zeros(end, dtype=bool)
    with (ROOT / rule_file).open(newline='', encoding='utf-8') as f:
        records = 0
        for row in csv.DictReader(f):
            source = int(row['SourceRowPosition'])
            if not 0 <= source < end or int(row['DetectionTimestamp']) != time_by_source[source]:
                raise ValueError('Rule candidate timestamp does not match its source row')
            matches[source] = True
            records += 1
    if records != 178749 or np.count_nonzero(matches) != 178132:
        raise ValueError('The retained rule candidate counts differ from Phase 1 evidence')

    out.mkdir(parents=True, exist_ok=False)
    score_path = out / 'scores.csv'
    with score_path.open('x', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow(SCORE_FIELDS)
        for row, src in enumerate(sources[start:end]):
            writer.writerow((times[start + row], src, names[format_index[row]],
                             int(matches[src]), float(p4[row]), float(ens[row])))
    run_dir = out / 'queue'
    admit(lock_path, score_path, run_dir, 'historical')

    # No label value is read into the score or admission phases.
    label_path = out / 'labels.csv'
    positives = 0
    with (ROOT / ORDERED_MAPPING).open(newline='', encoding='utf-8') as f, label_path.open('x', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow(LABEL_FIELDS)
        for row in csv.DictReader(f):
            if int(row['EventTimePosition']) < start:
                continue
            value = int(row['Is_Laundering'])
            if value not in (0, 1):
                raise ValueError('Historical labels must be binary')
            positives += value
            writer.writerow((row['SourceRowPosition'], value))
    if positives != 1797:
        raise ValueError('Historical label totals differ from the original split')
    evaluate(lock_path, run_dir, label_path, out / 'historical_comparison.json')
    for path in pinned:
        if sha256(ROOT / path['path']) != path['sha256']:
            raise ValueError(f'Private replay evidence changed: {path["path"]}')
    write_json(out / 'historical_inputs.json', {
        'event_time_positions': [start, end], 'positives': positives,
        'pinned_earlier_evidence': pinned,
        'rule_account_candidate_records': records, 'unique_source_rule_hits': int(matches.sum()),
        'rule_source': 'Corrected Phase 1 candidates, deduplicated by transaction. The arrival timestamp is DetectionTimestamp regardless of availability mode.',
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lock', type=Path, required=True)
    parser.add_argument('--out-dir', type=Path, required=True)
    args = parser.parse_args()
    run(args.lock, args.out_dir)


if __name__ == '__main__':
    main()
