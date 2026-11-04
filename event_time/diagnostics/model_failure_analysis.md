# Event-time model failure: read-only diagnostics

All test-set findings below are retrospective diagnostics. No thresholds or features were selected from test labels.

## Integrity checks

- Model SHA-256: `23cbb6e6a6bed72585716d14674baa529c625cc235261d954fa0b686f362f7e5`
- Feature SHA-256: `a12733c1ec86d8cc7adb20e843e1ecc88ab9970fb3f8272e1b54b7739d73bc36`
- Mapping SHA-256: `4a784da1097993ec917d74862113cb3a67f3a147bd757ec3432ed4cc25635606`
- Threshold SHA-256: `f79554f6af3494f8eac241a18cf82609e57aa9dabbe112ef7bfd39d5ec23e3b5`
- All four hashes match the event-time manifest; split positions match the saved 60/20/20 chronological boundaries.
- Event-time rows are timestamp/source-row sorted. Same-timestamp features use pre-group state; tests establish isolation and no future timestamp influence.
- IDs, labels, source position, timestamp, and split metadata are not model columns.

## Split results

| Split | Rows | Positive rate | Alerts at saved threshold | Precision | Recall | AUPRC | Positive score median | Negative score median | Brier |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| train | 3,046,861 | 0.0754% | 23 | 100.00% | 1.00% | 0.14966 | 0.00985 | 0.00012 | 0.000694 |
| validation | 1,015,920 | 0.1066% | 11 | 90.91% | 0.92% | 0.10941 | 0.00646 | 0.00013 | 0.001001 |
| test | 1,015,564 | 0.1769% | 153 | 6.54% | 0.56% | 0.03273 | 0.00594 | 0.00015 | 0.002019 |

## Diagnosis

The leading evidence is temporal feature-distribution drift and weak generalization from sparse prior-state signals, plus a feature-timing mismatch against the source-order baseline. Test prevalence rises from 0.075% in train to 0.177% in test; that increase alone would not explain the precision collapse. The largest test-vs-train KS shifts are in receiver in-degree, sender in-degree, and sender out-degree (full ranked values and zero/outlier rates are listed in feature_drift_summary_test_vs_train). No manifest/hash/split or event-time causal-order defect was found. Label timing/observability is plausible because a labelled transaction can be an account's first observable event, but this analysis cannot establish label noise or timing causality.

The split uses event-time order, 60/20/20 rows, and preserved timestamp groups. The stored test values reproduce the manifest: 153 candidates, 6.54% precision, 0.56% recall, and AUPRC 0.03273. Validation’s apparent 90.91% precision came from only 11 candidates (10 true positives), which is weak evidence and did not generalize.

The largest test distribution shifts by KS against train are Receiver_InDeg (KS 0.546, zero 2.6%), Sender_InDeg (KS 0.392, zero 21.9%), Sender_OutDeg (KS 0.387, zero 5.8%). These large changes in graph-degree distributions, along with rising feature zero rates, provide direct evidence of temporal covariate drift. Test prevalence rises from about 0.075% in train to 0.177%; higher prevalence ordinarily increases precision at a fixed sensitivity/specificity, so prevalence drift alone cannot explain this collapse.

Event-time features are prior-state only; many labelled laundering transactions may be the first observable step of a pattern, making account history sparse before the label. This is a plausible label timing / causal observability limitation, not proven label noise.

The source-order baseline is not a controlled comparator: `cmd/streamer` calls `Ingest` before `ExtractFeatures`, so its rolling features include the current transaction. Event-time features are read from pre-group state. That information-timing difference can explain part of the apparent source-order advantage; the evidence does not quantify its isolated effect.

## Feature evidence

The JSON contains positive/negative score percentiles and overlap statistics, calibration bins, label-conditional feature distributions, missing/zero/infinite/outlier rates, train-versus-later KS drift, train/validation univariate precision-recall strength, and model split/gain importance. Test labels are not used for univariate feature assessment.

Score overlap is reported per split as a 100-bin histogram overlap coefficient plus cross-median rates; this makes positive/negative score mixing explicit alongside the percentile tables.

Top model gain features: Sender_OutDeg (gain 19154.63), TxAmount (gain 17349.78), Receiver_InDeg (gain 13035.72), Sender_HoldMins (gain 11917.34), Sender_InDeg (gain 10655.48).

Top direction-agnostic univariate features across train/validation: Receiver_InDeg (AP 0.0136), Sender_OutDeg (AP 0.0113), Receiver_InAmt24h (AP 0.0040), Sender_OutAmt24h (AP 0.0037), TxAmount (AP 0.0017). Univariate AP has split-specific prevalence baselines and is descriptive, not a feature-selection decision.

Feature importance is model usage, not causal attribution. These features are all prior-state observable in event-time processing.

## Error samples and pattern mapping

Saved 25 highest-score test false positives and 25 representative test false negatives in separate CSVs. Samples include event/source positions, time, amount, score, features, and detector reasons where available. Exact source-row pattern joins are now verified; retrospective final-detector overlap is in `event_time/pattern_evaluation/pattern_recall.json`. This report does not treat that rule-candidate overlap as LightGBM model performance.

## Answers and next step

1. **Main cause:** temporal covariate drift and weak generalization of sparse prior-state features, likely compounded by feature-timing mismatch with source-order. Prevalence alone does not explain the collapse. No event-time integrity bug was found; label timing remains plausible but unproven.
2. **Helpful existing signals:** see the train/validation-only ranking above and full JSON diagnostics; these are associations, not causal attributions.
3. **Likely missing causal signals:** inbound-to-outbound lag/value fraction, counterparty novelty/concentration, transaction velocity/burstiness, and bounded multi-hop flow continuity.
4. **Smallest safe next experiment:** On a future development copy, add one predeclared causal feature family (inbound-to-outbound lag and forwarded amount fraction), derive it strictly before each event-time group, compare against the unchanged 12-feature model using train/validation only, freeze the choice, and evaluate once on a newly reserved later holdout.

The source-row pattern transaction join and rule-candidate overlap are documented in `event_time/pattern_evaluation`. That retrospective detector result is separate from LightGBM performance. Keep release status manual review only. No model, threshold, feature, replay, alert, or release artifact was changed.
