# Development-only existing-feature model comparison

No test rows or test labels were read. The existing v3 feature schema and pre-group timestamp behavior were retained; no release artifact was modified.

- Internal chronological winner: `lgbm_current_shape`.
- Internal selection AUPRC: 0.01868.
- Saved v3 baseline validation AUPRC: 0.02228.
- Selected candidate validation AUPRC: 0.02191.
- Validation is previously examined development evidence, not confirmation.

## Validation review-case metrics

Case budgets are per UTC day. Transactions are counted across all selected cases; case sizes can therefore make the same case budget represent very different review effort.

| Model | Cases/day | Cases selected | Transactions | Precision | Recall | Mean tx/case | P90 tx/case | Max tx/case |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| saved_event_time_v3_baseline | 50 | 150 | 250,683 | 0.178% | 41.18% | 1671.2 | 40 | 175,585 |
| saved_event_time_v3_baseline | 100 | 300 | 255,634 | 0.182% | 43.03% | 852.1 | 37 | 175,585 |
| saved_event_time_v3_baseline | 250 | 750 | 265,666 | 0.191% | 46.91% | 354.2 | 34 | 175,585 |
| saved_event_time_v3_baseline | 500 | 1,500 | 281,026 | 0.204% | 52.91% | 187.4 | 30 | 175,585 |
| lgbm_current_shape | 50 | 150 | 250,571 | 0.178% | 41.09% | 1670.5 | 37 | 175,585 |
| lgbm_current_shape | 100 | 300 | 255,633 | 0.182% | 43.03% | 852.1 | 37 | 175,585 |
| lgbm_current_shape | 250 | 750 | 265,833 | 0.191% | 46.91% | 354.4 | 36 | 175,585 |
| lgbm_current_shape | 500 | 1,500 | 280,041 | 0.201% | 51.99% | 186.7 | 30 | 175,585 |

## Model-selection details

| Candidate | Internal chronological AUPRC | Best iteration |
|---|---:|---:|
| lgbm_current_shape | 0.01868 | 175 |
| lgbm_shallow_regularized | 0.01702 | 241 |
| lgbm_mild_positive_weight_2 | 0.01772 | 135 |

## Limits

This is a small development comparison on the existing, highly imbalanced synthetic dataset. The validation period has already been used in previous experiments. Do not treat a validation gain as independent confirmation, and do not change the saved model or threshold from this report. Fresh later labels or an independent compatible dataset are still required.

The evaluation reports ranking and case-capacity metrics only. It does not select a production threshold or authorize automated actions.
