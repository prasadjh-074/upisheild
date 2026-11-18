# Phase 6 — Controlled model comparison

All results are controlled within-dataset development diagnostics. Historical test labels were already examined before this study. No independent confirmation or production promotion is claimed. Thresholds of new models were chosen on validation only; frozen A retains exactly 0.09536953007773108. Model variants share the original chronological populations; the router fits supported formats separately and retains all other rows through B.

- A: frozen Phase4 LightGBM, 148 encoded features, unchanged threshold.
- B: same training population and fixed LightGBM configuration, all payment-format columns removed (140 columns).
- C: prior activity, velocity, recency, counterparties, pair repetitions, fan-in/out only (64 columns); excludes transaction format, currency identity, current amounts and monetary-history features.
- D: all 148 features, training-positive format weighting capped at 10 before normalization; negative weights 1 and total positive weight preserved. This is an experimental weighting scheme, not a guarantee of class balance or robustness.
- E: no-format models for ACH, Cheque and Credit Card (minimum 100 train positives and 30 validation positives). Bitcoin, Cash, Wire, Reinvestment use B's model/threshold. Format routing remains explicitly format-dependent; pooled probabilities are not jointly calibrated.

| Method | Population | Group | Rows | Positives | Alerts | TP | FP | Precision | Recall | AP |
|---|---|---|---|---|---|---|---|---|---|---|
| A_frozen | validation | overall | 1015920 | 1083 | 722 | 466 | 256 | 64.54% | 43.03% | 0.465966 |
| A_frozen | validation | ACH | 122934 | 925 | 722 | 466 | 256 | 64.54% | 50.38% | 0.543789 |
| A_frozen | validation | non-ACH | 892986 | 158 | 0 | 0 | 0 | undefined (0 alerts) | 0.00% | 0.001373 |
| A_frozen | historical_test | overall | 1015564 | 1797 | 1356 | 907 | 449 | 66.89% | 50.47% | 0.553963 |
| A_frozen | historical_test | ACH | 139209 | 1653 | 1356 | 907 | 449 | 66.89% | 54.87% | 0.601030 |
| A_frozen | historical_test | non-ACH | 876355 | 144 | 0 | 0 | 0 | undefined (0 alerts) | 0.00% | 0.001310 |
| B_no_format | validation | overall | 1015920 | 1083 | 827 | 306 | 521 | 37.00% | 28.25% | 0.253695 |
| B_no_format | validation | ACH | 122934 | 925 | 354 | 306 | 48 | 86.44% | 33.08% | 0.455487 |
| B_no_format | validation | non-ACH | 892986 | 158 | 473 | 0 | 473 | 0.00% | 0.00% | 0.000669 |
| B_no_format | historical_test | overall | 1015564 | 1797 | 1457 | 620 | 837 | 42.55% | 34.50% | 0.340371 |
| B_no_format | historical_test | ACH | 139209 | 1653 | 755 | 620 | 135 | 82.12% | 37.51% | 0.512337 |
| B_no_format | historical_test | non-ACH | 876355 | 144 | 702 | 0 | 702 | 0.00% | 0.00% | 0.000523 |
| C_behaviour_graph | validation | overall | 1015920 | 1083 | 486 | 107 | 379 | 22.02% | 9.88% | 0.059798 |
| C_behaviour_graph | validation | ACH | 122934 | 925 | 162 | 107 | 55 | 66.05% | 11.57% | 0.143808 |
| C_behaviour_graph | validation | non-ACH | 892986 | 158 | 324 | 0 | 324 | 0.00% | 0.00% | 0.000443 |
| C_behaviour_graph | historical_test | overall | 1015564 | 1797 | 1262 | 299 | 963 | 23.69% | 16.64% | 0.100988 |
| C_behaviour_graph | historical_test | ACH | 139209 | 1653 | 508 | 299 | 209 | 58.86% | 18.09% | 0.202416 |
| C_behaviour_graph | historical_test | non-ACH | 876355 | 144 | 754 | 0 | 754 | 0.00% | 0.00% | 0.000369 |
| D_format_weighted | validation | overall | 1015920 | 1083 | 513 | 234 | 279 | 45.61% | 21.61% | 0.203935 |
| D_format_weighted | validation | ACH | 122934 | 925 | 312 | 231 | 81 | 74.04% | 24.97% | 0.383798 |
| D_format_weighted | validation | non-ACH | 892986 | 158 | 201 | 3 | 198 | 1.49% | 1.90% | 0.002243 |
| D_format_weighted | historical_test | overall | 1015564 | 1797 | 839 | 401 | 438 | 47.79% | 22.31% | 0.227452 |
| D_format_weighted | historical_test | ACH | 139209 | 1653 | 562 | 401 | 161 | 71.35% | 24.26% | 0.389669 |
| D_format_weighted | historical_test | non-ACH | 876355 | 144 | 277 | 0 | 277 | 0.00% | 0.00% | 0.001375 |
| E_format_router | validation | overall | 1015920 | 1083 | 47211 | 514 | 46697 | 1.09% | 47.46% | 0.462278 |
| E_format_router | validation | ACH | 122934 | 925 | 662 | 459 | 203 | 69.34% | 49.62% | 0.546557 |
| E_format_router | validation | non-ACH | 892986 | 158 | 46549 | 55 | 46494 | 0.12% | 34.81% | 0.001350 |
| E_format_router | historical_test | overall | 1015564 | 1797 | 37855 | 944 | 36911 | 2.49% | 52.53% | 0.549351 |
| E_format_router | historical_test | ACH | 139209 | 1653 | 1270 | 895 | 375 | 70.47% | 54.14% | 0.602685 |
| E_format_router | historical_test | non-ACH | 876355 | 144 | 36585 | 49 | 36536 | 0.13% | 34.03% | 0.000927 |


All thresholds maximize validation F1 with at least 50 candidates. This exploratory policy does not replace the existing release gate. The experiments have identical fixed hyperparameters and early-stopping policy; best iteration is validation-selected. No hyperparameter search or historical-test-driven revision was performed.

The 100/30 support floor is a pragmatic feasibility rule, not an assertion of statistical sufficiency. Format-specific validation and test counts remain small. AP is descriptive for the pooled router; evaluate its per-format AP separately.

See `experiment_plan.json`, `evaluation_lock.json`, per-fit `results/*.json`, and `model_comparison.json` for exact masks, configurations, hashes and measurements.


## Historical time segments

| Method | Segment | Rows | Positives | Alerts | Precision | Recall | AP |
|---|---|---|---|---|---|---|---|
| A_frozen | ordinary | 1014456 | 1142 | 900 | 53.33% | 42.03% | 0.418925 |
| A_frozen | sparse_tail | 1108 | 655 | 456 | 93.64% | 65.19% | 0.940940 |
| B_no_format | ordinary | 1014456 | 1142 | 1153 | 28.62% | 28.90% | 0.230191 |
| B_no_format | sparse_tail | 1108 | 655 | 304 | 95.39% | 44.27% | 0.920142 |
| C_behaviour_graph | ordinary | 1014456 | 1142 | 1048 | 9.83% | 9.02% | 0.032088 |
| C_behaviour_graph | sparse_tail | 1108 | 655 | 214 | 91.59% | 29.92% | 0.840551 |
| D_format_weighted | ordinary | 1014456 | 1142 | 657 | 34.86% | 20.05% | 0.168842 |
| D_format_weighted | sparse_tail | 1108 | 655 | 182 | 94.51% | 26.26% | 0.883453 |
| E_format_router | ordinary | 1014456 | 1142 | 37408 | 1.39% | 45.62% | 0.414219 |
| E_format_router | sparse_tail | 1108 | 655 | 447 | 94.63% | 64.58% | 0.947184 |
