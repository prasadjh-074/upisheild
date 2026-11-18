"""Read-only preservation and evidence checks after the controlled study."""
from common import *
import subprocess
import re
from datetime import datetime, timezone


def main():
    ledger = read('protected_hashes_before.json')
    mismatches = []
    for name, expected in ledger.items():
        path = R / name
        actual = sha(path) if path.is_file() else None
        if actual != expected:
            mismatches.append({'path': name, 'expected': expected, 'actual': actual})
    releases = {}
    for name in ['ml/release_status.json', 'event_time/release_status.json',
                 'event_time_v2/release_status.json', 'event_time_v3/release_status.json']:
        obj = json.loads((R / name).read_text())
        releases[name] = {'release_status': obj.get('release_status', obj.get('status')),
                          'automated_actions_allowed': obj.get('automated_actions_allowed')}
    status = subprocess.check_output(['git', 'status', '--short'], cwd=R, text=True)
    diff = subprocess.check_output(['git', 'diff', '--name-only', 'HEAD'], cwd=R, text=True).splitlines()
    lock = read('selection_lock.json')
    stages = read('execution_stages.json')
    pre, x, y, ts, src, sender, receiver = data()
    forbidden = {'Is_Laundering', 'Timestamp', 'SourceRowPosition', 'EventTimePosition',
                 'FromID', 'ToID', 'Split', 'RingID', 'PatternID'}
    leaks = sorted(forbidden.intersection(pre['matrix_source_features']))
    ordered = bool(np.all(ts[1:] >= ts[:-1]) and
                   np.all(src[1:][ts[1:] == ts[:-1]] > src[:-1][ts[1:] == ts[:-1]]))
    contract = {
        'shape': list(x.shape), 'training_preprocessing_fit_range': pre['fit_range'],
        'forbidden_predictor_columns_present': leaks,
        'event_time_then_source_order_verified': ordered,
        'split_boundaries_preserve_timestamp_groups': bool(ts[A] > ts[A - 1] and ts[B] > ts[B - 1]),
        'preprocessing_sha256': sha(OLD / 'preprocessing.json'),
        'extra_manifest': json.loads((R / 'reports/final_completion/ml_precision_research/work/replay1/manifest.json').read_text()),
        'claim_limit': 'Cache contract and hash checks, not a fresh replay-based proof of every causal feature',
    }
    extras = R / 'reports/final_completion/ml_precision_research/work/replay1/extras.f32'
    contract['motif_cache_actual_sha256'] = sha(extras)
    contract['motif_cache_matches_verified_manifest'] = (
        contract['motif_cache_actual_sha256'] == contract['extra_manifest']['features_sha256'] ==
        '3ddda6181c402072ca6fce4a7b8d254159b0130a6cb31a658570cd9ac2f92a64')
    contract['motif_base_schema_matches_preprocessing'] = (
        pre['source_schema_sha256'] == contract['extra_manifest']['base_summary']['schema_sha256'])
    support = read('behaviour_observability.json')['groups']
    contract['eda_counts_match_label_arrays'] = all(
        sum(g['rows'] for g in support if g['split'] == split) == b - a and
        sum(g['rows'] for g in support if g['split'] == split and g['Is_Laundering'] == 1) == int(y[a:b].sum())
        for split, a, b in [('train', 0, A), ('validation', A, B)])
    write('input_contract_audit.json', contract)
    selected = lock['selected']
    members = lock['ensembles'].get(selected, {selected: 1.0})
    model_refs = {}
    runs = {r['name']: r for r in read('experiment_plan.json')['runs']}
    reload_checks = {}
    for name in lock['methods_to_score']:
        evidence = read('historical/' + name + '.json')
        reload_checks[name] = evidence['validation_reload_check']
        if evidence['selection_lock_sha256'] != sha(O / 'selection_lock.json'):
            raise RuntimeError('Historical scoring used a different selection lock')
    for name, weight in members.items():
        if name == 'frozen_Phase4':
            path = OLD / 'models/lgb_original.joblib'
            family = 'lgb'
            features = pre['matrix_features']
        else:
            fit = read('results/' + name + '.json')
            path = R / fit['model_path']
            if sha(path) != fit['model_sha256']:
                raise RuntimeError('New candidate weight hash changed: ' + name)
            run = runs[name]; family = run['family']
            features = (pre['matrix_features'] + contract['extra_manifest']['names']
                        if run['extras'] else pre['matrix_features'])
            if family == 'cat':
                features = [feature for feature, source in zip(pre['matrix_features'], pre['matrix_source_features'])
                            if source not in pre['categorical_vocabulary_training']]
                features += read('category_contract.json')['names']
        model_refs[name] = {'weight': weight, 'family': family,
                            'private_model_path': str(path.relative_to(R)),
                            'model_sha256': sha(path), 'ordered_predictor_names': features}
    write('selected_candidate_manifest.json', {
        'selected': selected, 'members': model_refs,
        'threshold': lock['primary_threshold'],
        'operating_profiles_from_validation': lock['thresholds'][selected],
        'preprocessing_sha256': contract['preprocessing_sha256'],
        'training_rows': [0, A], 'validation_rows': [A, B],
        'historical_rows': [B, N], 'selection_lock_sha256': sha(O / 'selection_lock.json'),
        'prediction_boundary': 'completed observed transfer; prior equal-timestamp-group graph state',
        'score_target': 'Is_Laundering transaction label, not account guilt or financial enforcement',
        'offline_only': True, 'manual_review_only': True, 'automated_actions_allowed': False,
        'go_feature_adapter_verified': False, 'independent_confirmation': False,
    })
    fitted = [s for s in stages if s['stage'] == 'train' and s['exit_code'] == 0]
    stage_errors = [s for s in stages if s['exit_code'] != 0]
    # The removed data directory is authoritative; reports/provenance may remain.
    deletion = R / 'reports/ml/transxion_eda_20261116/dataset_deletion_record.json'
    deletion_info = json.loads(deletion.read_text()) if deletion.exists() else {}
    removed_names = {entry['file'] for entry in deletion_info.get('removed_files', [])}
    removed = []
    for directory in ['data', 'datasets', 'reports/ml/transxion_eda_20261116']:
        root = R / directory
        for p in root.rglob('*.csv') if root.exists() else []:
            if 'transxion' in str(p).lower() and p.name in removed_names:
                removed.append(str(p.relative_to(R)))
    tests = {}
    for key, filename in [('new_recovery_tests', 'tests.txt'),
                          ('existing_regression_tests', 'existing_python_tests.txt')]:
        evidence = (O / filename).read_text()
        count = re.findall(r'^Ran (\d+) tests? in ', evidence, re.M)
        tests[key] = {'count': int(count[-1]) if count else None,
                      'passed': evidence.rstrip().endswith('OK') and bool(count),
                      'evidence': filename, 'sha256': sha(O / filename)}
    result = {
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'protected_files_checked': len(ledger), 'protected_mismatches': mismatches,
        'release_files': releases,
        'manual_only_all_four': all(v['release_status'] == 'manual_review_only' and
                                    v['automated_actions_allowed'] is False for v in releases.values()),
        'deleted_dataset_absent': not removed,
        'unexpected_TransXion_csvs': removed,
        'prior_deletion_record': deletion_info,
        'tracked_file_changes': diff, 'git_status_short': status,
        'selection_lock_sha256': sha(O / 'selection_lock.json'),
        'model_fits_completed': len(fitted), 'stage_errors': stage_errors,
        'selected': lock['selected'],
        'input_contract_valid': not leaks and ordered and
            contract['split_boundaries_preserve_timestamp_groups'] and pre['fit_range'] == [0, A] and
            contract['motif_cache_matches_verified_manifest'] and
            contract['motif_base_schema_matches_preprocessing'] and contract['eda_counts_match_label_arrays'],
        'python_saved_weight_reload_checks': reload_checks,
        'historical_diagnostic_only': True, 'independent_validation': False,
        **tests,
        'application_code_modified': any(p.startswith(('cmd/', 'internal/')) for p in diff),
        'push_merge_deploy_performed': False,
    }
    write('verification.json', result)
    print(json.dumps({k: result[k] for k in ['protected_files_checked', 'protected_mismatches',
          'manual_only_all_four', 'deleted_dataset_absent', 'tracked_file_changes', 'stage_errors']}))
    if (mismatches or not result['manual_only_all_four'] or removed or stage_errors or
            not result['input_contract_valid'] or
            not all(t['passed'] for t in tests.values())):
        raise SystemExit('Verification failed; see verification.json')


if __name__ == '__main__':
    main()
