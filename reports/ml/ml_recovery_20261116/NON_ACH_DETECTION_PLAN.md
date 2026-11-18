# Non-ACH detection: next experimental milestone

## Objective and starting evidence

Increase useful non-ACH detections at a bounded human review workload. Preserve the application, frozen models, saved thresholds and all four manual-only releases. This document authorizes no deployment and records a proposed experiment, not completed results.

The selected recovery model finds 0/144 historical non-ACH positives at its locked max-F1 cutoff. Earlier Phase 6 format-specific routing did find 49/144, but emitted 36,536 false positives: 0.134% precision. Detecting a positive is therefore possible; obtaining useful precision and temporal transfer is the unresolved problem. Do not repeat that experiment unchanged.

| Format | Train positives | Validation positives | Known historical positives | Priority |
|---|---:|---:|---:|---|
| Cheque | 194 | 59 | 71 | First diagnostic cohort |
| Credit Card | 111 | 57 | 38 | First diagnostic cohort |
| Cash | 59 | 27 | 22 | Exploratory, sparse support |
| Bitcoin | 28 | 15 | 13 | Exploratory, sparse support |
| Wire | 0 | 0 | 0 | Recall cannot be evaluated |
| Reinvestment | 0 | 0 | 0 | Recall cannot be evaluated |

Sources: `reports/ml/phase6/non_ACH_detection_results.md`, `development_label_support.json` and `behaviour_observability.json`. All historical labels are already examined development evidence. Do not present another split of these records as independent confirmation.

## Stage 1 — Diagnose scores before fitting

Use training and validation only for choices. For every supported format:

1. Compare positive/negative score distributions, conditional average precision, natural prevalence and prediction calibration.
2. Determine whether positives receive low but useful ranks or are interspersed with legitimate activity. Report the validation precision–recall curve with whole score ties, candidate support and uncertainty.
3. Evaluate validation-selected format-specific cutoffs on the frozen model as a diagnostic. Threshold adjustment can recover recall while producing too many false positives; record that outcome honestly.
4. Count examples by UTC day, account and currency to detect concentration in a few related scenarios. Treat correlated transactions as limited independent evidence.

Deliverable: a per-format score/support audit identifying threshold failure, ranking failure, or both. Do not adjust cutoffs using historical results.

## Stage 2 — Explain the positive-class shift

Non-ACH prior sender inbound activity within 24 hours changes from 239/392 training positives to 3/158 validation positives. The rapid-forwarding proxy changes from 19.90% to 0.63%. Investigate this directly:

- Trace original source rows, available pattern provenance and generation documentation. Determine whether the label concerns origin, receiving, forwarding or integration activity where identifiable; mark unknowns explicitly.
- Compare sender and receiver histories, prior activity ages, repeated pairs, graph fan-out and currency-specific activity by period and format.
- Check whether inbound history exists outside the current 24-hour window using a read-only raw-history audit. Do not alter the synopsis graph window or assume longer history solves the problem.
- Separate ordinary days, sparse late scenarios and data gaps. Check timestamp resolution, role changes and account population changes.
- Compare positives against legitimate rows with similar format, currency, time period and activity level for diagnosis only. Evaluation must retain all legitimate rows at natural prevalence.

Deliverable: evidence-backed shift analysis and a determination of which prediction-time signals are present. Do not relabel difficult records, infer ground truth from AI, or drop sparse periods.

## Stage 3 — One bounded targeted model study, only if justified

Before fitting, freeze any new feature family, validation criteria and maximum fit count using Stage 1–2 evidence. Preserve the existing chronological boundaries and train-only preprocessing.

Proposed maximum: two pooled non-ACH LightGBM fits on the 392 original training positives and all legitimate non-ACH training rows: an unweighted control and one predeclared modest-weight control. This differs from the earlier global model plus separate Cheque/Card router. Retain format identity for interactions; keep all currency aggregates separated. Reuse verified causal inputs unless the audit establishes a specific missing signal. Do not add a long list of speculative features.

No new separate Cash/Bitcoin models with the current sparse labels. Do not repeat separate Cheque/Card fitting without a concrete change justified by the diagnostics. Never synthesize graph-history vectors or positives to create an apparent confirmation set.

Compare conditional AP, precision/recall, false positives per 1,000 rows and chronological stability against frozen-model score/threshold controls. Class weighting may distort probability estimates; evaluate calibration rather than treating scores as reliable probabilities.

If Stage 2 finds no supported signal or Stage 3 fails, stop the fitting search and specify the missing data. Do not relax release gates or select a fortunate historical result.

## Stage 4 — Test a bounded review allocation

Offline comparison only. Hold total workload at 100 individual alerts per UTC day. Predeclare allocations of 100/0, 90/10 and 75/25 between ACH and non-ACH. Use causal arrival-order admission with validation-selected eligibility thresholds; do not retrospectively rank a full day. Do not automatically transfer unused slots between queues in this initial comparison.

Report ACH, non-ACH and combined TP/FP, precision, recall, admissions, unfilled slots and missed candidates. Show what ACH coverage is sacrificed for each additional non-ACH true positive. Keep individual alerts separate from connected cases. Describe cold starts and partial-day budgets. These allocations are research comparisons, not approved operating limits.

Choose a candidate configuration using validation only, preserving the full trade-off table. Lock weights, inputs, thresholds and allocation before historical diagnostics. Retain the existing release criteria; a better development workload does not authorize deployment.

## Stage 5 — Independent confirmation and data requirements

Required before a generalization claim:

- A genuinely untouched later ledger or independent compatible source, with natural legitimate traffic and adjudicated labels.
- Non-ACH examples spanning currencies, formats, ordinary activity and multiple unrelated laundering scenarios; include legitimate lookalikes.
- Complete scenario/label provenance and duplicate lineage where possible. Existing pattern files are not exhaustive for non-ACH positives.
- At least 24 hours of preceding causal history, stable within-source account IDs and compatible timestamp, amount and currency fields.
- Enough independently supported positive examples to report meaningful per-format uncertainty. Zero observed positives in Wire/Reinvestment cannot establish either successful detection or absence of risk.

Freeze the candidate before labels are examined. No reviewer/AI opinions become training labels, no review pilot, and no automatic financial actions. Retain `manual_review_only` throughout.

## Completion criteria

1. Format-level score and drift causes are documented with actual evidence.
2. Every supported format has a measured pass/fail outcome at the declared workload; unsupported formats are explicitly unevaluable.
3. Any claimed gain identifies additional true positives, false-positive cost and ACH impact at the same total workload.
4. No historical result drives feature, threshold, model or allocation selection.
5. If data cannot support useful detection, the exact missing evidence is documented rather than manufacturing improved metrics.

## Research supporting evaluation choices

- [Fraud Detection Handbook: temporal validation](https://fraud-detection-handbook.github.io/fraud-detection-handbook/Chapter_5_ModelValidationAndSelection/ValidationStrategies.html): evaluate on later periods; this project additionally requires causal queue admission rather than retrospective daily ranking.
- [LightGBM parameters](https://lightgbm.readthedocs.io/en/latest/Parameters.html): imbalance weighting can impair individual probability estimates; calibration must be assessed separately.

No new training or application change was performed when preparing this plan.
