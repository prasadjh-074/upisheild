# Phase 4 measured comparison

| Model | Training rows | Inputs | Validation AP | Val precision | Val recall | Val F1 | Diagnostic test AP | Test precision | Test recall | Test F1 | Test alerts | Test TP | Fit sec | Worker peak GiB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| logreg_weighted_under100 | 231997 | 148 | 0.15175 | 28.26% | 21.42% | 24.37% | 0.18467 | 29.62% | 22.37% | 25.49% | 1357 | 402 | 55.2 | 2.48 |
| rf_balanced_under100 | 231997 | 148 | 0.25062 | 58.69% | 25.58% | 35.63% | 0.29074 | 55.37% | 27.82% | 37.04% | 903 | 500 | 14.3 | 2.61 |
| xgb_original | 3046861 | 148 | 0.43774 | 59.31% | 44.14% | 50.61% | 0.51295 | 60.60% | 50.58% | 55.14% | 1500 | 909 | 186.9 | 3.38 |
| xgb_weight10 | 3046861 | 148 | 0.40660 | 56.49% | 41.00% | 47.51% | 0.47645 | 60.17% | 47.41% | 53.03% | 1416 | 852 | 180.9 | 3.55 |
| lgb_original | 3046861 | 148 | 0.46597 | 64.54% | 43.03% | 51.63% | 0.55396 | 66.89% | 50.47% | 57.53% | 1356 | 907 | 126.7 | 3.69 |
| lgb_weight10 | 3046861 | 148 | 0.43138 | 62.85% | 41.09% | 49.69% | 0.51116 | 65.64% | 47.52% | 55.13% | 1301 | 854 | 133.4 | 3.53 |
| lgb_under100 | 231997 | 148 | 0.42013 | 62.25% | 40.35% | 48.96% | 0.49580 | 64.15% | 46.41% | 53.86% | 1300 | 834 | 37.7 | 2.81 |
| logistic_sgd_original | 3046861 | 148 | 0.20549 | 44.04% | 23.55% | 30.69% | 0.25337 | 42.85% | 29.83% | 35.17% | 1251 | 536 | 13.5 | 2.55 |
| logistic_sgd_weighted_original | 3046861 | 148 | 0.01577 | 1.72% | 78.95% | 3.36% | 0.01429 | 1.46% | 88.70% | 2.86% | 109525 | 1594 | 51.7 | 2.50 |
| lgb_ablation_basic | 3046861 | 42 | 0.05004 | 10.39% | 21.98% | 14.11% | 0.09099 | 16.15% | 24.99% | 19.62% | 2781 | 449 | 6.7 | 3.76 |
| lgb_ablation_basic_temporal | 3046861 | 74 | 0.20873 | 28.11% | 28.62% | 28.36% | 0.28546 | 36.57% | 32.89% | 34.63% | 1616 | 591 | 69.8 | 4.05 |
| lgb_ablation_basic_graph | 3046861 | 74 | 0.30994 | 38.23% | 32.69% | 35.24% | 0.39524 | 41.64% | 39.23% | 40.40% | 1693 | 705 | 44.4 | 4.19 |
| lgb_ablation_basic_currency | 3046861 | 84 | 0.29538 | 40.98% | 33.98% | 37.15% | 0.35413 | 43.57% | 36.78% | 39.89% | 1517 | 661 | 48.1 | 4.13 |

Saved v1 historical reference: AP 0.03273; precision 6.54%; recall 0.56%; F1 1.03%; 153 alerts / 10 TP. This reference uses the identical historical test row population but different features and a different validation threshold objective (historical precision target versus Phase4 maximum F1 with minimum 50 validation alerts). AP comparisons concern ranking; operating-point gains cannot be attributed solely to pipeline repair. No results establish independent generalization.

Warnings: {
  "logreg_weighted_under100": [
    "The max_iter was reached which means the coef_ did not converge"
  ],
  "lgb_original": [
    "The argument 'eval_set' is deprecated, use 'eval_X' and 'eval_y' instead."
  ],
  "lgb_weight10": [
    "The argument 'eval_set' is deprecated, use 'eval_X' and 'eval_y' instead."
  ],
  "lgb_under100": [
    "The argument 'eval_set' is deprecated, use 'eval_X' and 'eval_y' instead."
  ],
  "logistic_sgd_weighted_original": [
    "Maximum number of iteration reached before convergence. Consider increasing max_iter to improve the fit."
  ],
  "lgb_ablation_basic": [
    "The argument 'eval_set' is deprecated, use 'eval_X' and 'eval_y' instead."
  ],
  "lgb_ablation_basic_temporal": [
    "The argument 'eval_set' is deprecated, use 'eval_X' and 'eval_y' instead."
  ],
  "lgb_ablation_basic_graph": [
    "The argument 'eval_set' is deprecated, use 'eval_X' and 'eval_y' instead."
  ],
  "lgb_ablation_basic_currency": [
    "The argument 'eval_set' is deprecated, use 'eval_X' and 'eval_y' instead."
  ]
}

Logistic saga reached its bounded iteration budget. The two SGD log-loss models are explicitly linear logistic objectives trained by SGD, not disguised tree baselines. Random forest and saga use controlled training-only 100:1 negative/positive samples; full-population SGD and boosting runs preserve the original training distribution.
