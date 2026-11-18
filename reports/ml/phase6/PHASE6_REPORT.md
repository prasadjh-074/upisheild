# UPIShield Phase 6 — Cross-format robustness study

All results are controlled within-dataset development diagnostics. Historical test labels were already examined before this study. No independent confirmation or production promotion is claimed. Thresholds of new models were chosen on validation only; frozen A retains exactly 0.09536953007773108. Model variants share the original chronological populations; the router fits supported formats separately and retains all other rows through B.

## Results

| Method | Overall precision | Overall recall | Overall AP | Non-ACH alerts | Non-ACH TP | Non-ACH precision | Non-ACH recall | Non-ACH AP |
|---|---|---|---|---|---|---|---|---|
| A_frozen | 66.89% | 50.47% | 0.553963 | 0 | 0 | undefined | 0.00% | 0.001310 |
| B_no_format | 42.55% | 34.50% | 0.340371 | 702 | 0 | 0.00% | 0.00% | 0.000523 |
| C_behaviour_graph | 23.69% | 16.64% | 0.100988 | 754 | 0 | 0.00% | 0.00% | 0.000369 |
| D_format_weighted | 47.79% | 22.31% | 0.227452 | 277 | 0 | 0.00% | 0.00% | 0.001375 |
| E_format_router | 2.49% | 52.53% | 0.549351 | 36585 | 49 | 0.13% | 34.03% | 0.000927 |


The table is historical development evidence, not a fresh confirmation. See validation results before comparing historical outcomes. No release change follows from any improvement.

## Pattern constraint

All 3,209 uniquely joined supplied pattern transactions are ACH. Non-ACH positives exist, but have no supplied type assignments. Strict unseen-pattern holdout is blocked by missing scenario/type provenance and contaminated replay context; the study reports the gap rather than creating a false holdout.

## Verification

147 protected-file hashes match their pre-study values. All four release files remain manual_review_only with automated_actions_allowed=false. Frozen threshold remains 0.09536953007773108. Application code, released models and reviewer workflows were not modified.

## Deliverables

- format_dependence_analysis.md
- model_comparison.md
- behavioural_feature_ablation.md
- non_ACH_detection_results.md
- pattern_holdout_evaluation.md
- review_capacity_analysis.md
- robustness_limitations.md
- next_phase_recommendation.md

## Reproduction

See `reproduction.md`, `experiment_plan.json`, `evaluation_lock.json`, `results/`, `regression_tests.txt`, and `verification_evidence.json`. Large experiment weights/predictions stay in ignored `work/`; original Phase4/5 artifacts are untouched.

## What the measurements establish

Removing format did not recover the non-ACH positives: B produced 702 historical non-ACH alerts, all false positives. C produced 754, also all false positives. D found 3 validation non-ACH positives but none in the historical test (277 false alerts). E found 49 historical non-ACH positives out of 36,585 alerts (36,536 false positives; 0.134% precision). That recall increase does not constitute a useful review workflow.

At every requested daily budget, frozen A had higher aggregate precision and recall than B/C/D/E on the known historical period. At 100/day A admitted 692 alerts with 77.46% precision and 29.83% recall. Every method admitted zero non-ACH true positives at that budget. At 200/day only E admitted a non-ACH true positive: 1 TP and 586 FP. These comparisons are diagnostic and do not certify A for release.

The model also depends on behavior within format: conditional validation permutations gave mean AP drops of 0.41625 for velocity/recency, 0.35049 for currency-aware amounts, 0.28193 for repeated counterparties, 0.14412 for fan-in/out, and 0.01454 for rapid-forwarding proxies. Correlated/off-manifold perturbations limit interpretation; these are not causal effect sizes or independent validation.
