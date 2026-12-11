"""Reopen every row of the private feature bundle and verify its contract."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


ROW_DTYPE = np.dtype([('timestamp', '<i8'), ('source_row', '<u4'), ('payment_format', 'u1')])
CHUNK = 100_000


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify(bundle):
    manifest = json.loads((bundle / 'manifest.json').read_bytes())
    schema = json.loads((bundle / 'schema.json').read_bytes())
    count, width = manifest['feature_shape']
    windows = schema['window_seconds']
    expected_width = len(windows) * 11
    require(count > 0 and width == expected_width == len(schema['feature_columns']), 'Unexpected feature dimensions')
    require(windows == [3600, 21600, 86400] and schema['version'] == manifest['version'] == 'shared-graph-v1', 'Unexpected schema version')
    require(manifest['replay']['rows'] == count, 'Replay count disagrees with shape')
    for name, expected, bytes_expected in [
        ('features.f32', 'features_f32', count * width * 4),
        ('rows.bin', 'rows_bin', count * ROW_DTYPE.itemsize),
        ('schema.json', 'schema_json', manifest['schema_json']['bytes']),
    ]:
        path = bundle / name
        require(path.stat().st_size == bytes_expected == manifest[expected]['bytes'], f'{name}: wrong size')
        require(sha256(path) == manifest[expected]['sha256'], f'{name}: wrong SHA-256')

    rows = np.memmap(bundle / 'rows.bin', dtype=ROW_DTYPE, mode='r', shape=(count,))
    features = np.memmap(bundle / 'features.f32', dtype='<f4', mode='r', shape=(count, len(windows), 11))
    indices = np.sort(rows['source_row'])
    formats = schema['payment_format_codes']
    format_counts = np.zeros(len(formats), dtype=np.int64)
    groups = 1
    for start in range(0, count, CHUNK):
        stop = min(start + CHUNK, count)
        require(np.array_equal(indices[start:stop], np.arange(start, stop, dtype=np.uint32)), 'Source rows are not a permutation')
        index = rows[max(start - 1, 0):stop]
        forward = index['timestamp'][1:] > index['timestamp'][:-1]
        ties = index['timestamp'][1:] == index['timestamp'][:-1]
        increasing_source = index['source_row'][1:] > index['source_row'][:-1]
        require(np.all(forward | (ties & increasing_source)), f'Invalid event ordering near {start}')
        groups += int(forward.sum())
        codes = rows['payment_format'][start:stop]
        require(int(codes.max()) < len(formats), 'Invalid format code')
        format_counts += np.bincount(codes, minlength=len(formats))

        block = features[start:stop]
        require(np.isfinite(block).all() and np.all(np.floor(block) == block), f'Noninteger or nonfinite value near {start}')
        pair = block[:, :, 10]
        require(np.all(pair >= 0) and np.all(pair <= block[:, :, 1]) and np.all(pair <= block[:, :, 5]), 'Pair count exceeds endpoint traffic')
        for offset in (0, 5):
            in_count, out_count, in_peers, out_peers, lag = (block[:, :, offset + k] for k in range(5))
            require(np.all(in_count >= 0) and np.all(out_count >= 0) and np.all(in_peers >= 0) and np.all(out_peers >= 0), 'Negative counter')
            require(np.all(in_peers <= in_count) and np.all(out_peers <= out_count), 'Peer count exceeds transfers')
            empty = (in_count == 0) & (out_count == 0)
            present_in_range = (lag >= 1) & (lag <= np.asarray(windows))
            require(np.all((empty & (lag == -1)) | (~empty & present_in_range)), 'Invalid history indicator or activity age')
            require(np.all((lag[:, :-1] == -1) | (lag[:, :-1] == lag[:, 1:])), 'Most recent activity disagrees across windows')
        counts = block[:, :, [0, 1, 2, 3, 5, 6, 7, 8, 10]]
        require(np.all(counts[:, :-1] <= counts[:, 1:]), 'Shorter window has more history than longer window')

    first_group = int(np.searchsorted(rows['timestamp'], rows['timestamp'][0], side='right'))
    cold = np.zeros((len(windows), 11), dtype=np.float32)
    cold[:, [4, 9]] = -1
    require(np.all(features[:first_group] == cold), 'First timestamp group saw future or same-time transactions')
    require(groups == manifest['replay']['timestamp_groups'], 'Timestamp group count differs from replay')
    require(rows['timestamp'][0] == manifest['source']['first_timestamp'] and rows['timestamp'][-1] == manifest['source']['last_timestamp'], 'Observation bounds differ')
    observed_formats = {title: int(n) for title, n in zip(formats, format_counts) if n}
    require(observed_formats == manifest['source']['payment_format_counts'], 'Format counts differ from pinned source')
    return {
        'source': manifest['source']['dataset'], 'rows_verified': count, 'feature_columns': width,
        'timestamp_groups_verified': groups, 'first_timestamp_group_empty_history_rows': first_group,
        'manifest_sha256': sha256(bundle / 'manifest.json'), 'input_source_row_permutation_verified': True,
        'binary_hashes_verified': True, 'all_feature_values_checked': True,
        'format_counts_reconciled': True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bundle', type=Path, nargs='+')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = [verify(path) for path in args.bundle]
    with args.out.open('x', encoding='utf-8') as f:
        json.dump(result, f, indent=2)
        f.write('\n')
    for item in result:
        print(f'{item["source"]}: verified {item["rows_verified"]:,} rows and {item["feature_columns"]} feature columns')


if __name__ == '__main__':
    main()
