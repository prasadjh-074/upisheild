"""Check whether the official SAML-D v2 file supports a shared graph benchmark."""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import date, datetime, time, timezone
from functools import lru_cache
import hashlib
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile


DATASET = 'berkanoztas/synthetic-transaction-monitoring-dataset-aml'
ARCHIVE_SIZE = 202_528_964
ARCHIVE_MD5 = '3c6694a521dd0bd5145cb2146aadf875'
CSV_SIZE = 996_168_850
PUBLISHED_ROWS = 9_504_852
DAY = 86_400
EPOCH = date(1970, 1, 1)
HEADER = ('Time', 'Date', 'Sender_account', 'Receiver_account', 'Amount', 'Payment_currency',
          'Received_currency', 'Sender_bank_location', 'Receiver_bank_location', 'Payment_type',
          'Is_laundering', 'Laundering_type')
TARGETS = {'cheque': 'Cheque', 'credit card': 'Credit Card', 'ach': 'ACH'}
MIN_POSITIVE_PER_TARGET = 50
ACCOUNT_KEY_SOURCE = 'https://eprints.bournemouth.ac.uk/41326/1/OZTAS%2C%20Berkan_Ph.D._2024.pdf#page=85'


@lru_cache(maxsize=4096)
def date_seconds(text):
    parsed = date.fromisoformat(text)
    if parsed.isoformat() != text:
        raise ValueError('Date field must use ISO calendar dates')
    return (parsed - EPOCH).days * DAY


@lru_cache(maxsize=DAY)
def time_seconds(text):
    parsed = time.fromisoformat(text)
    if len(text) != 8 or parsed.isoformat(timespec='seconds') != text or parsed.tzinfo is not None:
        raise ValueError('Time field must use HH:MM:SS on the dataset clock')
    return 3600 * parsed.hour + 60 * parsed.minute + parsed.second


def stamp_text(stamp):
    return datetime.fromtimestamp(stamp, timezone.utc).strftime('%Y-%m-%d %H:%M:%S')


def archive_digest(path):
    md5, sha = hashlib.md5(usedforsecurity=False), hashlib.sha256()
    with path.open('rb') as input_file:
        for block in iter(lambda: input_file.read(8 << 20), b''):
            md5.update(block)
            sha.update(block)
    if path.stat().st_size != ARCHIVE_SIZE or md5.hexdigest() != ARCHIVE_MD5:
        raise ValueError('Archive does not match the publisher fingerprint for version 2')
    return sha.hexdigest()


def scenario_support(positives, start):
    # All labeled edges, including warmup edges, can join accounts into one group.
    parents = {}

    def root(account):
        parents.setdefault(account, account)
        while parents[account] != account:
            parents[account] = parents[parents[account]]
            account = parents[account]
        return account

    for _, _, _, sender, receiver in positives.values():
        parents[root(sender)] = root(receiver)

    support = {}
    for key, target in TARGETS.items():
        kinds, components, days = Counter(), Counter(), set()
        for ts, method, kind, sender, _ in positives.values():
            if ts >= start and method.strip().casefold() == key:
                kinds[kind] += 1
                components[root(sender)] += 1
                days.add(ts // DAY)
        count = sum(kinds.values())
        support[target] = {
            'unique_positive_transactions_after_warmup': count,
            'positive_typology_counts': dict(sorted(kinds.items())),
            'positive_account_components': len(components),
            'largest_component_positives_for_method': max(components.values(), default=0),
            'days_with_positive_transactions': len(days),
            'multiple_typologies_and_account_components': len(kinds) >= 2 and len(components) >= 2,
        }
    return support


def inspect_archive(archive_path):
    fingerprint = archive_digest(archive_path)
    all_methods, positive_methods, typologies = Counter(), Counter(), Counter()
    by_day = defaultdict(Counter)
    positive_by_day = defaultdict(Counter)
    account_locations = {}
    accounts_multiple_locations = set()
    positives = {}
    duplicate_positive_rows = Counter()
    group_keys = {}
    duplicate_rows = label_conflicts = backwards = tied_previous = self_transfers = 0
    first = last = previous = None

    with ZipFile(archive_path) as archive:
        if archive.namelist() != ['SAML-D.csv']:
            raise ValueError('Unexpected version 2 archive contents')
        member = archive.getinfo('SAML-D.csv')
        if member.file_size != CSV_SIZE:
            raise ValueError('Unexpected uncompressed CSV length')
        with io.TextIOWrapper(archive.open(member), encoding='utf-8-sig', newline='') as source:
            rows = csv.reader(source, strict=True)
            if tuple(next(rows, ())) != HEADER:
                raise ValueError('Unexpected SAML-D CSV header')
            for position, row in enumerate(rows):
                if len(row) != len(HEADER):
                    raise ValueError(f'Unexpected number of fields at source row {position}')
                try:
                    ts = date_seconds(row[1]) + time_seconds(row[0])
                except ValueError as exc:
                    raise ValueError(f'Invalid timestamp at source row {position}') from exc
                sender, receiver, pay_method, label, kind = row[2], row[3], row[9], row[10], row[11]
                if not pay_method.strip() or label not in ('0', '1') or not kind.strip():
                    raise ValueError(f'Missing payment method or invalid label at source row {position}')
                for account, location in ((sender, row[7]), (receiver, row[8])):
                    if not account.isascii() or not account.isdecimal() or not location.strip():
                        raise ValueError(f'Invalid account key or location at source row {position}')
                    if account_locations.setdefault(account, location) != location:
                        accounts_multiple_locations.add(account)
                self_transfers += sender == receiver
                first = ts if first is None else min(first, ts)
                last = ts if last is None else max(last, ts)
                if previous != ts:
                    backwards += previous is not None and ts < previous
                    group_keys.clear()
                else:
                    tied_previous += 1
                previous = ts

                # The comparison key contains only recorded transaction attributes.
                key = tuple(row[2:10])
                if key in group_keys:
                    duplicate_rows += 1
                    label_conflicts += (group_keys[key] != label)
                else:
                    group_keys[key] = label

                all_methods[pay_method] += 1
                by_day[ts // DAY][pay_method] += 1
                if label == '1':
                    positive_methods[pay_method] += 1
                    positive_by_day[ts // DAY][pay_method] += 1
                    typologies[kind] += 1
                    positive_key = (ts, key)
                    if positive_key in positives:
                        duplicate_positive_rows[pay_method] += 1
                    else:
                        positives[positive_key] = (ts, pay_method, kind, sender, receiver)

    if sum(all_methods.values()) != PUBLISHED_ROWS or first is None:
        raise ValueError('Transaction count does not match the version 2 publication')
    if archive_digest(archive_path) != fingerprint:
        raise ValueError('Source archive changed during the audit')
    # End warmup at the first midnight with at least 24 hours of observed history.
    start = ((first + 2 * DAY - 1) // DAY) * DAY
    eligible, eligible_positive = Counter(), Counter()
    for day, counts in by_day.items():
        if day * DAY >= start:
            eligible.update(counts)
            eligible_positive.update(positive_by_day[day])
    support = scenario_support(positives, start)
    checks = {
        'warmup_and_later_evaluation_rows': last >= start and sum(eligible.values()) > 0,
        'ach_and_target_formats_have_negative_examples': all(
            any(method.casefold() == key and eligible[method] > eligible_positive[method] for method in all_methods)
            for key in TARGETS
        ),
        'target_format_minimum_positive_support': all(
            support[method]['unique_positive_transactions_after_warmup'] >= MIN_POSITIVE_PER_TARGET
            for method in ('Cheque', 'Credit Card')
        ),
        'target_format_multiple_typologies_and_components': all(
            support[method]['multiple_typologies_and_account_components'] for method in ('Cheque', 'Credit Card')
        ),
        'valid_publisher_defined_account_identifiers': True,
        'no_conflicting_labels_on_exact_transaction_keys': label_conflicts == 0 and backwards == 0,
    }
    return {
        'dataset': DATASET, 'version': 2, 'license': 'CC BY-NC-SA 4.0',
        'archive_bytes': ARCHIVE_SIZE, 'archive_md5_matches_publisher': True, 'archive_sha256': fingerprint,
        'member': {'name': member.filename, 'bytes': member.file_size, 'zip_crc32': f'{member.CRC:08x}'},
        'header': list(HEADER), 'rows': sum(all_methods.values()), 'positive_labels': sum(positive_methods.values()),
        'unique_accounts': len(account_locations), 'account_keys_seen_in_multiple_locations': len(accounts_multiple_locations),
        'account_key': {
            'source': ACCOUNT_KEY_SOURCE,
            'graph_identity': 'Use the exact account ID string in the SAML-D namespace, independent of its role and recorded bank location.',
            'distinct_accounts_by_source_id_length': dict(sorted(Counter(map(len, account_locations)).items())),
            'location_policy': 'Recorded locations can vary for a published account ID. Keep locations out of the account key and scoring features.',
        },
        'observation': {
            'first_source_timestamp': stamp_text(first), 'last_source_timestamp': stamp_text(last),
            'source_timezone_field': None,
            'benchmark_clock': 'Use the combined Date and Time as a single simulation clock. Interpret it as UTC by convention when forming review days.',
            'days_with_rows': len(by_day), 'adjacent_timestamp_inversions': backwards,
            'rows_tied_with_previous_timestamp': tied_previous,
            'ordering_for_replay': 'Timestamp ascending, then zero-based original CSV data row ascending. Replay all equal timestamps from pre-group state.',
        },
        'duplicates': {'same_timestamp_exact_transaction_extra_rows': duplicate_rows,
                       'same_timestamp_label_conflicts': label_conflicts,
                       'scope': 'These checks are exact across the file when source timestamps are nondecreasing.',
                       'self_transfers': self_transfers,
                       'duplicate_positive_rows_by_raw_method': dict(duplicate_positive_rows)},
        'evaluation_window': {
            'warmup_start': stamp_text(first), 'evaluation_start_inclusive': stamp_text(start),
            'evaluation_end_inclusive': stamp_text(last),
            'rows': sum(eligible.values()), 'positives': sum(eligible_positive.values()),
            'days_with_rows': sum(day * DAY >= start for day in by_day),
        },
        'by_payment_method': {
            method: {'normalized_format_for_reporting': TARGETS.get(method.strip().casefold(), method),
                     'rows': count, 'positives': positive_methods[method],
                     'evaluation_rows': eligible[method], 'evaluation_positives': eligible_positive[method]}
            for method, count in sorted(all_methods.items())
        },
        'positive_typologies': dict(sorted(typologies.items())),
        'target_support': support,
        'scenario_scope': 'The source publishes typology names but lacks instance IDs. Connected components of the positive account graph describe account disjoint groups, without asserting exact scenario instance counts.',
        'label_handling': 'Aggregate auditing only. Individual labels and typology values are excluded from feature generation and no per-transaction outcomes were exported.',
        'shared_predictor_inputs': ['Date', 'Time', 'Sender_account', 'Receiver_account'],
        'reporting_only_inputs': ['Payment_type'],
        'checks': checks,
        'decision': 'QUALIFIED_FOR_SHARED_GRAPH_SYNTHETIC_BENCHMARK' if all(checks.values()) else 'STOP_DATA_ADMISSION',
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    try:
        info = inspect_archive(args.archive)
    except (ValueError, csv.Error) as exc:
        sys.exit(str(exc))
    with args.out.open('x', encoding='utf-8') as f:
        json.dump(info, f, indent=2)
        f.write('\n')
    print(f'{info["decision"]} | {info["rows"]:,} rows, {info["positive_labels"]:,} labeled positives')


if __name__ == '__main__':
    main()
