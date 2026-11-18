# Validation-only thresholds and review workload

| Candidate | Validation threshold | Val alerts | Val precision | Val recall | Val F1 | Val 20/20/20 goal |
| --- | --- | --- | --- | --- | --- | --- |
| logreg_weighted_under100 | 0.987313330173 | 821 | 28.26% | 21.42% | 24.37% | True |
| rf_balanced_under100 | 0.960059691203 | 472 | 58.69% | 25.58% | 35.63% | True |
| xgb_original | 0.0640954747796 | 806 | 59.31% | 44.14% | 50.61% | True |
| xgb_weight10 | 0.331571608782 | 786 | 56.49% | 41.00% | 47.51% | True |
| lgb_original | 0.0953695300777 | 722 | 64.54% | 43.03% | 51.63% | True |
| lgb_weight10 | 0.431272262381 | 708 | 62.85% | 41.09% | 49.69% | True |
| lgb_under100 | 0.521558608266 | 702 | 62.25% | 40.35% | 48.96% | True |
| logistic_sgd_original | 0.116162665188 | 579 | 44.04% | 23.55% | 30.69% | True |
| logistic_sgd_weighted_original | 1 | 49741 | 1.72% | 78.95% | 3.36% | False |
| lgb_ablation_basic | 0.0184512954684 | 2291 | 10.39% | 21.98% | 14.11% | False |
| lgb_ablation_basic_temporal | 0.071191236755 | 1103 | 28.11% | 28.62% | 28.36% | True |
| lgb_ablation_basic_graph | 0.0696299202136 | 926 | 38.23% | 32.69% | 35.24% | True |
| lgb_ablation_basic_currency | 0.0773359158416 | 898 | 40.98% | 33.98% | 37.15% | True |

Threshold policy was fixed before fitting: maximize validation F1 among thresholds with at least 50 candidates, then prefer higher recall/lower threshold on ties. Test labels never select or adjust a threshold. Aspirational goals are reported separately and are not a replacement production promotion policy. Class-weighted/undersampled probability outputs are uncalibrated scores; they must not be shown as verified laundering probabilities.

Selected validation candidate workload:

| Population | Budget unit | K | Selected | TP | Precision | Recall | Random/day expected precision |
| --- | --- | --- | --- | --- | --- | --- | --- |
| validation | whole split | 50 | 50 | 50 | 100.00% | 4.62% | — |
| validation | whole split | 100 | 100 | 96 | 96.00% | 8.86% | — |
| validation | whole split | 500 | 500 | 385 | 77.00% | 35.55% | — |
| validation | whole split | 1000 | 1000 | 504 | 50.40% | 46.54% | — |
| validation | day-close quota | 50 | 150 | 139 | 92.67% | 12.83% | 0.11% |
| validation | day-close quota | 100 | 300 | 260 | 86.67% | 24.01% | 0.11% |
| validation | day-close quota | 500 | 1500 | 542 | 36.13% | 50.05% | 0.11% |
| validation | day-close quota | 1000 | 3000 | 626 | 20.87% | 57.80% | 0.11% |
| historical_test | whole split | 50 | 50 | 50 | 100.00% | 2.78% | — |
| historical_test | whole split | 100 | 100 | 99 | 99.00% | 5.51% | — |
| historical_test | whole split | 500 | 500 | 468 | 93.60% | 26.04% | — |
| historical_test | whole split | 1000 | 1000 | 770 | 77.00% | 42.85% | — |
| historical_test | day-close quota | 50 | 476 | 404 | 84.87% | 22.48% | 40.86% |
| historical_test | day-close quota | 100 | 826 | 672 | 81.36% | 37.40% | 37.77% |
| historical_test | day-close quota | 500 | 2608 | 1189 | 45.59% | 66.17% | 25.19% |
| historical_test | day-close quota | 1000 | 4108 | 1251 | 30.45% | 69.62% | 16.05% |

Ranking-only @K tables select from all rows and can include scores below the alert threshold. Fixed-threshold causal queue/cap results are reported separately in `manual_review_capacity.md`. Whole-split top-K and per-day top-K are different populations. Daily ranking is retrospective day-close triage; it is not a causal live admission policy. Sparse label-dense tail days can increase daily precision even under random selection, hence the random-within-day expectation. No quota result is advertised as independent model improvement or live time-to-flag evidence. Transaction quotas do not measure connected review-case workload.
