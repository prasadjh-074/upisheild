# Causal transaction-attribute ablation

## Decision

The current event-time-v3 graph-only feature set is leaving useful signal on
the table. A candidate that adds transaction context available at scoring time
has materially higher development ranking quality. It is a **research
candidate only**: the evaluation period has already been examined, no fresh
confirmation window exists, and the strongest fields can encode patterns from
the synthetic data generator.

Do not replace `event_time_v3/lgbm_model.txt`, its threshold, or its release
status with this result. The saved release remains `manual_review_only`.

## Feature contract

The experiment keeps all 12 existing pre-group event-time graph features and
adds only fields carried by the current transaction or computed from a frozen
training-data transformation:

- log received and paid amounts;
- amount deviation from the **training-only** median for the relevant
  currency;
- paid-to-received log difference, same-currency flag, self-transfer flag,
  hour-of-day, and day-of-week;
- categorical source bank, destination bank, receiving currency, payment
  currency, and payment format.

Account identifiers and the label are excluded. Transaction information is
joined through the existing `SourceRowPosition` mapping. Every category code
and amount median is fitted only on the earlier fit partition; unseen values
in a later partition receive a missing-category value. Equal timestamp groups
retain the existing pre-group graph-state policy.

## Development results

Model family and feature set were selected using only the later 20% of the
chronological training interval. The validation interval is already examined
development evidence, not independent confirmation. Test event-time rows and
labels were not loaded.

| Feature set | Internal selection AP | Validation AP | Precision at 50 transactions/day | Recall at 50/day | Precision at 250/day |
| --- | ---: | ---: | ---: | ---: | ---: |
| Saved v3 graph-only model | — | 0.02228 | 13.33% | 1.85% | 6.67% |
| Graph-only retrain | 0.01868 | 0.02191 | 14.00% | 1.94% | 6.40% |
| Graph + numeric transaction context | 0.05667 | 0.02673 | 33.33% | 4.62% | 15.60% |
| Graph + bank categories | 0.06774 | 0.06659 | 42.00% | 5.82% | 16.00% |
| Graph + currency and payment-format categories | 0.15862 | 0.13964 | 64.00% | 8.86% | **37.47%** |
| Graph + all transaction categories | **0.15870** | **0.14572** | **65.33%** | **9.05%** | 26.80% |

The selected all-category candidate used a regularized LightGBM shape with
112 boosting rounds. At 50 transactions per UTC day, it recovered 98 of the
1,083 validation positives in 150 reviewed transactions, versus 20 for the
saved v3 model. It still falls short of the project's 90% precision promotion
requirement, and must not be presented as a deployed result.

## Interpretation

The improvement is real for this historical development slice, but its source
matters. Currency and payment format contribute more of the increase than bank
context. That is consistent with the caution in the public IBM AML project:
the synthetic dataset may carry generator signatures in payment-format and
currency fields. The feature set is useful for a benchmark model and for
explaining why public Kaggle-style models can score much higher than the
original UPIShield graph-only model. It is not evidence of comparable
real-world AML performance.

## Next plan

1. Freeze this feature schema, selected configuration, and training-data hash.
2. Acquire a later labelled window or an independent compatible dataset before
   choosing a threshold or evaluating it again.
3. On that new confirmation data, compare the full candidate with the
   currency/payment-free numeric variant. This tests whether performance is
   robust or depends on synthetic shortcuts.
4. Only if confirmation meets the existing 25-candidate, 90% precision, and
   90% Wilson-lower-bound gate should a separate event-time-v4 model and Go
   feature-parity implementation be considered.

The local Kaggle source is `HI-Small_Trans.csv`; no `HI-Small_accounts.csv`
account-master file is available, so account-to-entity features were not
attempted. The complete deterministic report is
[`comparison_signal_ablation.json`](comparison_signal_ablation.json). Run the
study with:

```sh
venv/bin/python ml/run_causal_transaction_attribute_ablation.py
```

The command intentionally refuses to overwrite an existing output report.

## Train-only walk-forward check

The study then evaluated four fixed feature configurations on three sequential
windows entirely inside the original training range. Neither the historical
validation nor test ranges were loaded. This is a robustness check, not a
fresh evaluation, because the feature families were already explored on this
training history.

| Feature set | Fold 1 AP | Fold 2 AP | Fold 3 AP |
| --- | ---: | ---: | ---: |
| Graph-only | 0.00567 | 0.00980 | 0.01868 |
| Graph + numeric transaction context | 0.00734 | 0.02702 | 0.05667 |
| Graph + currency and payment-format categories | 0.05610 | **0.16168** | 0.15862 |
| Graph + all transaction categories | **0.06507** | 0.13403 | **0.15870** |

The currency/payment candidate beats the graph-only model in every window.
Its AP ranges from 0.05610 to 0.16168, so performance is not time-stable
enough to claim a fixed operating threshold. Bank categories add some signal,
but do not consistently improve over the smaller currency/payment feature set.

The confirmation study should therefore freeze two candidates in advance:

1. **Robustness candidate:** graph + numeric transaction context only.
2. **Benchmark candidate:** graph + numeric context + receiving/payment
   currency and payment format, excluding bank categories.

Comparing these candidates on later, independent labels will show whether the
large benchmark gain remains when category distributions change. The detailed
train-only results are in
[`walkforward_train_only.json`](walkforward_train_only.json), generated with:

```sh
venv/bin/python ml/run_causal_attribute_walkforward.py
```
