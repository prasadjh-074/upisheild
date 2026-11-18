# UPIShield: controlled ML recovery study — 16 November 2026

## Outcome

Validation-only selection chose **ensemble_xgb_depth6_lgb0.5**. Its historical results are retrospective development diagnostics, not independent validation. The original live scorer, frozen Phase 4 model, saved thresholds and application are unchanged.

At its locked max-F1 cutoff, historical precision was **73.03%** and recall **48.53%**, compared with 66.89% / 50.47% for corrected Phase 4. This is a precision/coverage trade-off on known data, not a dramatic generalization breakthrough.

The separately predeclared precision-first policy selected cutoff `0.6202008662932562` on validation. On known history it gave **96.22% precision / 24.10% recall** (433 TP, 17 FP). In the ordinary period it gave **95.26% / 19.35%**. This is a useful high-precision operating option with low coverage, not independent proof or a new deployed threshold.

Against the corrected frozen model, validation average precision changed by **+0.008382** and F1 by **+1.58 percentage points**. The predeclared development-gain criterion (AP +0.02 and no F1 reduction) **did not pass**. That criterion does not authorize deployment or establish statistical significance.

## What was investigated

The literature review considered tree capacity, longer training, contextual motif features, CatBoost, stronger XGBoost controls, class weighting, averaging, threshold selection, calibration, sampling, hard-negative mining, focal loss and graph/deep alternatives. Seven fits were predeclared; six possible cross-family blends required no additional fitting. This is a bounded study, not a claim to have exhausted every algorithm. See [research review](research_review.md) and [frozen protocol](experiment_plan.json).

The frozen baseline selected 594 iterations against a 600-tree maximum. A longer-budget control tested that ceiling without assuming underfitting. The motif experiment added the existing verified 15 causal fields to the full contextual matrix rather than repeating the earlier numeric-only experiment. CatBoost used the same numeric/missing inputs and three original low-cardinality categories with one-hot processing, without account IDs or target-statistic encoding.

## Populations and leakage controls

- Train: ordered rows `[0, 3,046,861)`; validation: `[3,046,861, 4,062,781)`; historical diagnostic: `[4,062,781, 5,078,345)`.
- Reused the unchanged corrected currency-aware, prior-state feature cache and train-fitted preprocessing. Equal-timestamp groups remain intact. No original CSV or feature replay was rewritten.
- Existing validation/history have been examined in previous research. Validation was used for early stopping, model selection, blends and thresholds; this repeated selection can overfit validation. All new historical predictions were produced after the selection lock. Neither partition becomes independent through this procedure.
- Evaluation retained natural prevalence and every difficult ordinary/tail-period example. No reviewer or AI outcomes were used as labels. Deleted TransXion CSVs remain deleted.
- A transaction label is not proof that an account is a mule. Case admission and first-labelled-sender timing are separate operational proxies.

## Controlled comparison

All rows below use each method's validation-selected max-F1 threshold with at least 50 validation candidates. AP means average precision, not accuracy or trapezoidal PR area. Threshold improvements and ranking improvements are distinct.

| Method | Population | Alerts | TP / FP | Precision | Recall | F1 | AP |
|---|---|---:|---:|---:|---:|---:|---:|
| ensemble_xgb_depth6_lgb0.5 | validation | 627 | 455 / 172 | 72.57% | 42.01% | 53.22% | 0.474348 |
| ensemble_xgb_depth6_lgb0.5 | historical | 1,194 | 872 / 322 | 73.03% | 48.53% | 58.31% | 0.563895 |
| ensemble_xgb_depth6_lgb0.75 | validation | 583 | 440 / 143 | 75.47% | 40.63% | 52.82% | 0.473904 |
| ensemble_xgb_depth6_lgb0.75 | historical | 1,115 | 842 / 273 | 75.52% | 46.86% | 57.83% | 0.565715 |
| ensemble_cat_native_lgb0.75 | validation | 597 | 441 / 156 | 73.87% | 40.72% | 52.50% | 0.472136 |
| ensemble_cat_native_lgb0.75 | historical | 1,130 | 844 / 286 | 74.69% | 46.97% | 57.67% | 0.562685 |
| ensemble_xgb_depth6_lgb0.25 | validation | 670 | 464 / 206 | 69.25% | 42.84% | 52.94% | 0.471904 |
| ensemble_xgb_depth6_lgb0.25 | historical | 1,254 | 887 / 367 | 70.73% | 49.36% | 58.14% | 0.559508 |
| lgb_context_motifs | validation | 588 | 437 / 151 | 74.32% | 40.35% | 52.30% | 0.470995 |
| lgb_context_motifs | historical | 1,142 | 852 / 290 | 74.61% | 47.41% | 57.98% | 0.565157 |
| ensemble_cat_native_lgb0.5 | validation | 646 | 455 / 191 | 70.43% | 42.01% | 52.63% | 0.469212 |
| ensemble_cat_native_lgb0.5 | historical | 1,225 | 872 / 353 | 71.18% | 48.53% | 57.71% | 0.554513 |
| lgb_budget1800 | validation | 669 | 454 / 215 | 67.86% | 41.92% | 51.83% | 0.468763 |
| lgb_budget1800 | historical | 1,282 | 897 / 385 | 69.97% | 49.92% | 58.27% | 0.559350 |
| lgb_depth6 | validation | 645 | 447 / 198 | 69.30% | 41.27% | 51.74% | 0.466394 |
| lgb_depth6 | historical | 1,233 | 879 / 354 | 71.29% | 48.91% | 58.02% | 0.557692 |
| frozen_Phase4 | validation | 722 | 466 / 256 | 64.54% | 43.03% | 51.63% | 0.465966 |
| frozen_Phase4 | historical | 1,356 | 907 / 449 | 66.89% | 50.47% | 57.53% | 0.553963 |
| lgb_depth8 | validation | 601 | 439 / 162 | 73.04% | 40.54% | 52.14% | 0.465034 |
| lgb_depth8 | historical | 1,141 | 846 / 295 | 74.15% | 47.08% | 57.59% | 0.555882 |
| xgb_depth6 | validation | 686 | 453 / 233 | 66.03% | 41.83% | 51.22% | 0.463345 |
| xgb_depth6 | historical | 1,296 | 896 / 400 | 69.14% | 49.86% | 57.94% | 0.551586 |
| lgb_depth6_weight3 | validation | 710 | 464 / 246 | 65.35% | 42.84% | 51.76% | 0.460407 |
| lgb_depth6_weight3 | historical | 1,289 | 884 / 405 | 68.58% | 49.19% | 57.29% | 0.547580 |
| ensemble_cat_native_lgb0.25 | validation | 679 | 457 / 222 | 67.30% | 42.20% | 51.87% | 0.459162 |
| ensemble_cat_native_lgb0.25 | historical | 1,258 | 876 / 382 | 69.63% | 48.75% | 57.35% | 0.536537 |
| cat_native | validation | 786 | 443 / 343 | 56.36% | 40.90% | 47.41% | 0.423275 |
| cat_native | historical | 1,468 | 862 / 606 | 58.72% | 47.97% | 52.80% | 0.491551 |

![Model comparison](figures/model_comparison.png)

The legacy live model's 6.54% precision / 0.56% recall is a different 12-feature model. The fair new-model baseline is corrected Phase 4, not that legacy figure. A higher historical score alone never changes the validation-selected winner.

## Ordinary periods and cross-format weakness

| Method | Historical segment | Rows | Positives | Alerts | TP / FP | Precision | Recall | AP |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| frozen_Phase4 | ordinary | 1,014,456 | 1,142 | 900 | 480 / 420 | 53.33% | 42.03% | 0.418925 |
| frozen_Phase4 | tail | 1,108 | 655 | 456 | 427 / 29 | 93.64% | 65.19% | 0.940940 |
| frozen_Phase4 | ACH | 139,209 | 1,653 | 1,356 | 907 / 449 | 66.89% | 54.87% | 0.601030 |
| frozen_Phase4 | nonACH | 876,355 | 144 | 0 | 0 / 0 | undefined | 0.00% | 0.001310 |
| ensemble_xgb_depth6_lgb0.5 | ordinary | 1,014,456 | 1,142 | 753 | 456 / 297 | 60.56% | 39.93% | 0.428110 |
| ensemble_xgb_depth6_lgb0.5 | tail | 1,108 | 655 | 441 | 416 / 25 | 94.33% | 63.51% | 0.947750 |
| ensemble_xgb_depth6_lgb0.5 | ACH | 139,209 | 1,653 | 1,194 | 872 / 322 | 73.03% | 52.75% | 0.612010 |
| ensemble_xgb_depth6_lgb0.5 | nonACH | 876,355 | 144 | 0 | 0 / 0 | undefined | 0.00% | 0.001271 |

Ordinary means timestamp before 2022-09-11 00:00 UTC; the sparse late benchmark cluster is reported separately, never deleted. All 3,209 supplied exactly mapped structured-pattern transactions are ACH. Non-ACH training has 392 positive labels and validation has 158; the historical diagnostic has 144. Non-ACH labels are retained, although supplied structured-pattern membership is unavailable for those positives. Format dependence can reflect the synthetic generation mechanism; it is not automatically a leakage bug, and it does not demonstrate transfer to real UPI.

## Additional train/validation EDA

The table measures activation of existing prior-state conditions, by transaction label. These are all transactions in each group, not first-labelled-account events. The historical interval is excluded. This descriptive audit does not add training features or change the frozen experiment choices.

| Period | Format | Label | Rows | Prior sender inbound 24h | Fan-in 3 | Fan-out 3 | Repeated pair | Existing rapid forwarding 24h |
|---|---|---|---:|---:|---:|---:|---:|---:|
| train | ACH | 0 | 336,749 | 61.33% | 6.97% | 25.74% | 53.57% | 4.43% |
| train | ACH | 1 | 1,905 | 56.90% | 6.93% | 15.28% | 4.57% | 1.63% |
| train | nonACH | 0 | 2,707,815 | 59.24% | 9.84% | 33.10% | 55.10% | 6.85% |
| train | nonACH | 1 | 392 | 60.97% | 49.74% | 92.09% | 61.22% | 19.90% |
| validation | ACH | 0 | 122,009 | 65.62% | 3.16% | 29.34% | 65.80% | 3.75% |
| validation | ACH | 1 | 925 | 60.32% | 7.24% | 22.59% | 3.89% | 1.51% |
| validation | nonACH | 0 | 892,828 | 58.51% | 1.67% | 42.25% | 73.02% | 3.60% |
| validation | nonACH | 1 | 158 | 1.90% | 0.00% | 91.77% | 70.25% | 0.63% |

Signal availability and marginal class differences do not establish conditional predictive value. High legitimate activation can explain weak standalone rules, while an absence of these signals does not prove laundering is unobservable through every possible feature. Full condition definitions and fractions are in `behaviour_observability.json`.

A concrete conditional shift appears in non-ACH positives: prior sender inbound activity within 24 hours occurs in 239/392 training positives (60.97%) but only 3/158 validation positives (1.90%). The existing rapid-forwarding proxy occurs in 19.90% versus 0.63%. These differences support investigating changes in scenario composition or observability; they do not establish a causal explanation or an irreducible error bound. ACH positives also differ from legitimate ACH rows in repeated-pair frequency. The new models were not retuned after observing these tables.

## Precision–recall operating choices

These are different validation-selected operating points on the same ranking. A high-precision cutoff can substantially reduce coverage. They are measured alternatives, not replacements for saved thresholds. A validation point estimate of 90% does not establish 90% precision later; Wilson intervals are also reported. Table cutoffs are rounded for display; use the full-precision values in `selection_lock.json` for scoring.

| Method | Policy | Locked cutoff | Population | Alerts | TP / FP | Precision | Recall | Precision Wilson 95% |
|---|---|---:|---|---:|---:|---:|---:|---|
| frozen_Phase4 | f1 | 0.09536953008 | validation | 722 | 466 / 256 | 64.54% | 43.03% | 60.98%–67.95% |
| frozen_Phase4 | precision0.5 | 0.05997138044 | validation | 1010 | 505 / 505 | 50.00% | 46.63% | 46.92%–53.08% |
| frozen_Phase4 | precision0.75 | 0.1540056436 | validation | 538 | 404 / 134 | 75.09% | 37.30% | 71.27%–78.56% |
| frozen_Phase4 | precision0.9 | 0.3833184508 | validation | 314 | 283 / 31 | 90.13% | 26.13% | 86.33%–92.96% |
| frozen_Phase4 | wilson90 | 0.509878405 | validation | 233 | 219 / 14 | 93.99% | 20.22% | 90.17%–96.39% |
| frozen_Phase4 | f1 | 0.09536953008 | historical | 1356 | 907 / 449 | 66.89% | 50.47% | 64.34%–69.34% |
| frozen_Phase4 | precision0.5 | 0.05997138044 | historical | 1832 | 988 / 844 | 53.93% | 54.98% | 51.64%–56.20% |
| frozen_Phase4 | precision0.75 | 0.1540056436 | historical | 1072 | 814 / 258 | 75.93% | 45.30% | 73.28%–78.40% |
| frozen_Phase4 | precision0.9 | 0.3833184508 | historical | 648 | 574 / 74 | 88.58% | 31.94% | 85.90%–90.81% |
| frozen_Phase4 | wilson90 | 0.509878405 | historical | 494 | 464 / 30 | 93.93% | 25.82% | 91.46%–95.71% |
| ensemble_xgb_depth6_lgb0.5 | f1 | 0.1255730585 | validation | 627 | 455 / 172 | 72.57% | 42.01% | 68.95%–75.91% |
| ensemble_xgb_depth6_lgb0.5 | precision0.5 | 0.0615991224 | validation | 1040 | 520 / 520 | 50.00% | 48.01% | 46.97%–53.03% |
| ensemble_xgb_depth6_lgb0.5 | precision0.75 | 0.1459114983 | validation | 585 | 439 / 146 | 75.04% | 40.54% | 71.38%–78.38% |
| ensemble_xgb_depth6_lgb0.5 | precision0.9 | 0.4701305345 | validation | 292 | 263 / 29 | 90.07% | 24.28% | 86.10%–93.00% |
| ensemble_xgb_depth6_lgb0.5 | wilson90 | 0.6202008663 | validation | 196 | 185 / 11 | 94.39% | 17.08% | 90.23%–96.84% |
| ensemble_xgb_depth6_lgb0.5 | f1 | 0.1255730585 | historical | 1194 | 872 / 322 | 73.03% | 48.53% | 70.44%–75.47% |
| ensemble_xgb_depth6_lgb0.5 | precision0.5 | 0.0615991224 | historical | 1826 | 992 / 834 | 54.33% | 55.20% | 52.03%–56.60% |
| ensemble_xgb_depth6_lgb0.5 | precision0.75 | 0.1459114983 | historical | 1123 | 845 / 278 | 75.24% | 47.02% | 72.64%–77.68% |
| ensemble_xgb_depth6_lgb0.5 | precision0.9 | 0.4701305345 | historical | 615 | 570 / 45 | 92.68% | 31.72% | 90.35%–94.49% |
| ensemble_xgb_depth6_lgb0.5 | wilson90 | 0.6202008663 | historical | 450 | 433 / 17 | 96.22% | 24.10% | 94.03%–97.63% |

![Operating choices](figures/operating_points.png)

High-precision policies must also be checked outside the late benchmark cluster:

| Method | Validation-selected policy | Historical ordinary alerts | TP / FP | Ordinary precision | Ordinary recall |
|---|---|---:|---:|---:|---:|
| frozen_Phase4 | precision0.9 | 372 | 308 / 64 | 82.80% | 26.97% |
| frozen_Phase4 | wilson90 | 279 | 254 / 25 | 91.04% | 22.24% |
| ensemble_xgb_depth6_lgb0.5 | precision0.9 | 338 | 303 / 35 | 89.64% | 26.53% |
| ensemble_xgb_depth6_lgb0.5 | wilson90 | 232 | 221 / 11 | 95.26% | 19.35% |

## Causal review workload

Cases are formed causally from same-UTC-day candidate edges sharing either endpoint, transitively. The first eligible new connected cases consume admission slots. Subsequent connected candidates can join admitted cases. Merges do not refund slots; previously declined rows are never admitted retroactively. Labels and future scores cannot affect admission. This is not a retrospective top-K ranking.

Each evaluation interval starts with an empty simulated queue. Its first partial UTC day receives the full nominal budget; the preceding interval's admissions are not carried over. Sparse late-cluster days do not represent normal operational workload. Counts by observed day are retained rather than dividing by a long gap and presenting an artificially low daily average.

**A case budget is not a transaction workload cap.** Large connected components can contain many transactions. The machine-readable daily workload includes maximum case size, repeat-account admissions and cases over 100 observed rows. The table reports transaction precision among admitted evidence; it is not independently adjudicated case-level precision.

| Method | Population | New-case cap/day | Admitted slots | Transactions | TP / FP | Precision | Recall | Oversize cases present |
|---|---|---:|---:|---:|---:|---:|---:|---|
| frozen_Phase4 | validation | 25 | 75 | 141 | 114 / 27 | 80.85% | 10.53% | False |
| frozen_Phase4 | validation | 50 | 150 | 283 | 216 / 67 | 76.33% | 19.94% | False |
| frozen_Phase4 | validation | 100 | 300 | 497 | 356 / 141 | 71.63% | 32.87% | False |
| frozen_Phase4 | validation | 200 | 474 | 695 | 462 / 233 | 66.47% | 42.66% | False |
| frozen_Phase4 | historical | 25 | 191 | 483 | 434 / 49 | 89.86% | 24.15% | False |
| frozen_Phase4 | historical | 50 | 315 | 700 | 594 / 106 | 84.86% | 33.06% | False |
| frozen_Phase4 | historical | 100 | 470 | 939 | 744 / 195 | 79.23% | 41.40% | False |
| frozen_Phase4 | historical | 200 | 630 | 1158 | 866 / 292 | 74.78% | 48.19% | False |
| ensemble_xgb_depth6_lgb0.5 | validation | 25 | 75 | 143 | 125 / 18 | 87.41% | 11.54% | False |
| ensemble_xgb_depth6_lgb0.5 | validation | 50 | 150 | 296 | 247 / 49 | 83.45% | 22.81% | False |
| ensemble_xgb_depth6_lgb0.5 | validation | 100 | 300 | 502 | 387 / 115 | 77.09% | 35.73% | False |
| ensemble_xgb_depth6_lgb0.5 | validation | 200 | 413 | 627 | 455 / 172 | 72.57% | 42.01% | False |
| ensemble_xgb_depth6_lgb0.5 | historical | 25 | 191 | 480 | 437 / 43 | 91.04% | 24.32% | False |
| ensemble_xgb_depth6_lgb0.5 | historical | 50 | 314 | 693 | 600 / 93 | 86.58% | 33.39% | False |
| ensemble_xgb_depth6_lgb0.5 | historical | 100 | 454 | 911 | 749 / 162 | 82.22% | 41.68% | False |
| ensemble_xgb_depth6_lgb0.5 | historical | 200 | 604 | 1105 | 855 / 250 | 77.38% | 47.58% | False |

A separate 100-individual-alert/day queue gives:

| Population | Transactions | TP / FP | Precision | Recall | Ordinary TP / FP |
|---|---:|---:|---:|---:|---:|
| validation | 300 | 225 / 75 | 75.00% | 20.78% | 225 / 75 |
| historical | 690 | 553 / 137 | 80.14% | 30.77% | 183 / 117 |

The same 100-individual-alert/day queue, applied to baseline and selected locked policies:

| Method | Policy | Historical alerts | TP / FP | Precision | Recall | Ordinary TP / FP | Ordinary precision / recall |
|---|---|---:|---:|---:|---:|---:|---|
| frozen_Phase4 | f1 | 692 | 536 / 156 | 77.46% | 29.83% | 168 / 132 | 56.00% / 14.71% |
| frozen_Phase4 | wilson90 | 444 | 425 / 19 | 95.72% | 23.65% | 215 / 14 | 93.89% / 18.83% |
| ensemble_xgb_depth6_lgb0.5 | f1 | 690 | 553 / 137 | 80.14% | 30.77% | 183 / 117 | 61.00% / 16.02% |
| ensemble_xgb_depth6_lgb0.5 | wilson90 | 444 | 428 / 16 | 96.40% | 23.82% | 216 / 10 | 95.58% / 18.91% |

First-labelled-sender timing is measured only for incident positive senders whose first label occurs inside the evaluated interval. Pre-onset flags receive no credit. Undetected accounts remain censored; a median over detected accounts alone must not be presented as population detection speed. This experiment is offline and does not measure API/SSE or processing latency.

## Calibration and stability

| Method | Population | Brier | Log loss | Fixed-bin ECE |
|---|---|---:|---:|---:|
| frozen_Phase4 | validation | 0.0007621 | 0.0039045 | 0.0003175 |
| frozen_Phase4 | historical | 0.0011580 | 0.0055028 | 0.0005704 |
| ensemble_xgb_depth6_lgb0.5 | validation | 0.0007448 | 0.0038474 | 0.0003131 |
| ensemble_xgb_depth6_lgb0.5 | historical | 0.0011178 | 0.0054059 | 0.0005423 |

Low prevalence makes aggregate calibration errors look small. Per-format counts, confidence intervals and four chronological validation blocks are retained in each fit result; those blocks are descriptive checks on a reused validation period, not four fresh holdouts. No calibrator was fit, and no causal feature attribution is inferred from correlation.

Two early raw fit records retain a Wilson lower endpoint of approximately `-1.7e-18` for zero non-ACH recall, a floating-point roundoff artifact. Final evaluations clamp interval endpoints to `[0,1]`. Scores, confusion counts, thresholds and the immutable selection lock are unchanged; see `numerical_notes.json`.

## Execution, failures and preservation

| Stage | Method | Exit status |
|---|---|---|
| train | lgb_budget1800 | 0 |
| train | lgb_depth6 | 0 |
| train | lgb_depth8 | 0 |
| train | lgb_context_motifs | 0 |
| train | lgb_depth6_weight3 | 0 |
| train | cat_native | 0 |
| train | xgb_depth6 | 0 |
| lock | selection lock | 0 |
| historical | lgb_budget1800 | 0 |
| historical | lgb_depth6 | 0 |
| historical | lgb_depth8 | 0 |
| historical | lgb_context_motifs | 0 |
| historical | lgb_depth6_weight3 | 0 |
| historical | cat_native | 0 |
| historical | xgb_depth6 | 0 |

The first coordinator import failed because a newly added helper called `select.py` shadowed the Python standard-library module. It was renamed before remaining fits ran; the independent first fit continued. No model fit was lost to that setup issue. See `setup_issue.json`. A LightGBM deprecated-argument warning is retained in the private logs; it did not change fit results. A separate categorical preflight caught dictionary order differing from encoded-column order. Explicit column ordering was repaired before CatBoost fitting; 128 original training rows matched every decoded format/currency value. The repair and regression tests are recorded rather than hidden.

The initial preservation checker also flagged retained aggregate EDA summary CSVs as if they were the three deleted raw TransXion files. The check was corrected to use the original deletion record. The initial failed evidence is preserved in `verification_initial_aggregate_misclassification.json`; no deleted raw file was downloaded again and no retained report table was removed.

- Protected artifacts checked: **958**; changed/missing: **0**.
- Four manual-only release files: **True**; deleted TransXion CSVs still absent: **True**.
- 9 new focused tests and 59 existing Python regression tests passed. No Go application code changed; this study does not claim a new live-stack test.
- New weights, predictions and the isolated CatBoost runtime are under ignored `work/`. No weights, raw datasets, review workflow files or credentials were staged. No push, merge or deployment occurred.

## Practical next move

1. Use the measured precision–recall choices to decide whether the existing manual-review prototype needs a precision-first or coverage-first demonstration. Keep every new option experimental until its feature adapter, probability semantics and independent evaluation are verified.
2. If the development-gain criterion failed, keep the frozen corrected baseline as the reference. Do not add more algorithms merely to search for a fortunate historical score. If it passed, replicate the locked configuration before treating the gain as reproducible.
3. The unresolved target is cross-format, ordinary-period detection, not an aggregate headline. Collect prediction-time-compatible non-ACH laundering examples with explicit scenario membership and legitimate merchant/payroll/treasury controls; retain currency identity and event-time history.
4. For confirmation, obtain a genuinely untouched later period or independent compatible generator/source. Freeze the schema, weights, threshold, queue policy and evaluation definitions beforehand. Report uncertainty and abstain from strong subgroup claims when support is small. Retain at least 24 hours of preceding label-free context, stable within-source account identifiers, raw timestamps, payment format and currency fields, and an auditable label/scenario source. Do not reset history at the evaluation boundary.
5. Keep `manual_review_only`, no financial enforcement, and human verification. Dataset labels alone do not establish real-world UPI performance.

## Reproduction and artifacts

See [reproduction instructions](README.md), [all measurements](all_results.json), [selection lock](selection_lock.json), [operating points](operating_points.json), [causal case workloads](causal_case_capacity.json), [preservation checks](verification.json) and [research sources](research_review.md).
