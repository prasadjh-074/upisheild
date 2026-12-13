"""Register a read-only comparison before opening any new evaluation labels."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[2]
PHASE4 = 'reports/ml/phase5/frozen_model_manifest.json'
ENSEMBLE = 'reports/ml/ml_recovery_20261116/selected_candidate_manifest.json'
RULE_CONFIG = 'reports/final_completion/phase1b/baseline_rule.json'
RAW_SCHEMA = 'reports/ml/phase3/corrected_feature_schema.json'
PREPROCESSING = 'reports/ml/phase4/preprocessing_audit.json'
RELEASES = [
    'ml/release_status.json',
    'event_time/release_status.json',
    'event_time_v2/release_status.json',
    'event_time_v3/release_status.json',
]


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def load(path):
    return json.loads((ROOT / path).read_bytes())


def verified_file(path, expected=None):
    actual = sha256(ROOT / path)
    if expected is not None and expected != actual:
        raise ValueError(f'Unexpected SHA-256 for {path}')
    return {'path': path, 'sha256': actual}


def freeze():
    phase4, ensemble = load(PHASE4), load(ENSEMBLE)
    schema, preprocessing = load(RAW_SCHEMA), load(PREPROCESSING)
    encoded = preprocessing['matrix_features']
    if len(schema['feature_columns']) != 83 or len(encoded) != 148:
        raise ValueError('Frozen raw or encoded feature width differs')
    if preprocessing['source_schema_sha256'] != phase4['raw_schema_sha256']:
        raise ValueError('Frozen feature schema fingerprint differs')
    if phase4['preprocessing_sha256'] != ensemble['preprocessing_sha256']:
        raise ValueError('The model preprocessing locks disagree')
    if not (sum(x['weight'] for x in ensemble['members'].values()) == 1.0):
        raise ValueError('Ensemble weights must sum to one')

    phase4_model = verified_file(phase4['model_path'], phase4['model_sha256'])
    members = []
    for name, val in ensemble['members'].items():
        names = val['ordered_predictor_names']
        if names[:len(encoded)] != encoded or len(names) not in (148, 163):
            raise ValueError(f'Unexpected ordered predictor contract for {name}')
        members.append({
            'name': name, 'weight': val['weight'], 'predictor_count': len(names),
            **verified_file(val['private_model_path'], val['model_sha256']),
        })
    releases = []
    for path in RELEASES:
        status = load(path)
        if status['release_status'] != 'manual_review_only' or status['automated_actions_allowed'] is not False:
            raise ValueError(f'Unexpected release policy in {path}')
        releases.append(verified_file(path))

    return {
        'registered_utc': datetime.now(timezone.utc).isoformat(),
        'code_revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'external_rows_scored_at_registration': 0,
        'model_artifacts_sha256_verified': True,
        'scope': 'Freeze comparison for a new independent transaction-level holdout. Legacy releases stay manual review only.',
        'inputs': {
            'raw_schema': verified_file(RAW_SCHEMA),
            'raw_schema_content_fingerprint': phase4['raw_schema_sha256'],
            'preprocessing': verified_file(PREPROCESSING, phase4['preprocessing_sha256']),
            'private_preprocessing': verified_file(phase4['preprocessing_path'], phase4['preprocessing_sha256']),
            'release_status': releases,
        },
        'methods': {
            'rules': {
                'config': verified_file(RULE_CONFIG),
                'engine': 'Corrected Phase 1 currency-separated rules, retained by Phase 1B. One candidate per source transaction if any endpoint has a rule flag.',
                'threshold': 1.0,
            },
            'phase4': {
                'manifest': verified_file(PHASE4), 'model': phase4_model,
                'threshold': phase4['threshold'], 'predictor_count': 148,
            },
            'ensemble': {
                'manifest': verified_file(ENSEMBLE), 'members': members,
                'threshold': ensemble['threshold'],
                'combination': 'Weighted mean of the two positive probabilities from their fixed predictor order',
            },
        },
        'development_rows': {
            'train': ensemble['training_rows'], 'validation': ensemble['validation_rows'],
            'previously_examined_history': ensemble['historical_rows'],
            'ranges': 'Zero based, event-time ordered, end exclusive, IBM HI-Small',
        },
        'data_admission': {
            'requirements': [
                'Documented independent source or untouched later ledger with authorization and label provenance',
                'One binary adjudicated or simulator-ground-truth label per transaction with known population coverage',
                'Stable distinct sender and receiver account keys, timestamps with documented timezone, payment format, both native currencies and their corresponding debit and credit amounts',
                'At least 24 hours of observed history before the declared evaluation interval for causal features',
                'Training and development identity or scenario overlap resolved using original publisher provenance',
            ],
            'labels': 'Select source eligibility without per-row outcomes. Seal source-row scores and queue decisions before joining outcomes. No fitting, policy changes or relabeling from evaluations.',
            'independent_synthetic_scope': 'Validates transport across generators only. Live banking claims need independently adjudicated banking data.',
        },
        'daily_queue': {
            'daily_max_transaction_alerts': 100,
            'order': ['UTC event timestamp', 'original source-row position'],
            'prior_state': 'Pre-timestamp-group state with 1h and 24h windows; process all observed transfers for history even when they get no slot.',
            'decision': 'For each method separately, admit the first eligible rows in order while the UTC-day counter is below 100. No replacement. Admit score at or above the fixed threshold.',
            'boundary': 'Empty queue at the evaluation start. Every UTC day has at most 100 slots. Keep partial days visible in the report.',
            'metrics': ['transaction count', 'positive count', 'eligible', 'alerts', 'true positives', 'false positives', 'precision', 'recall', 'Wilson intervals'],
            'strata': ['all', 'ACH', 'non-ACH', 'Cheque', 'Credit Card', 'by UTC day'],
        },
        'advance_for_manual_review': {
            'minimum_non_ach_recall_gain_percentage_points': 5.0,
            'comparison': 'Against both rules and Phase 4 on identical qualifying rows with identical daily caps',
            'minimum_positive_transactions_per_target_format': 50,
            'target_formats': ['Cheque', 'Credit Card'],
            'minimum_ensemble_alerts': 50,
            'preserve_overall_precision': True,
            'preserve_recall_in_each_target_format': True,
            'analyze_concentration': 'Inspect gains and losses by UTC day and scenario or sender when available. One repeated account or scenario is insufficient generalization evidence.',
            'authorization': 'Evidence may support a future manual review trial. It cannot change any saved release or permit automatic financial actions.',
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    path = parser.parse_args().out
    result = freeze()
    with path.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write('\n')
    print(f'Frozen three verified model files and the 100-alert policy in {path}')


if __name__ == '__main__':
    main()
