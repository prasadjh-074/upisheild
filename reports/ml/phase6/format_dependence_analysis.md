# Phase 6 — Format dependence

All results are controlled within-dataset development diagnostics. Historical test labels were already examined before this study. No independent confirmation or production promotion is claimed. Thresholds of new models were chosen on validation only; frozen A retains exactly 0.09536953007773108. Model variants share the original chronological populations; the router fits supported formats separately and retains all other rows through B.

| Split | Format | Rows | Positives | Prevalence |
|---|---|---|---|---|
| train | ACH | 338654 | 1905 | 0.56% |
| train | Bitcoin | 87186 | 28 | 0.03% |
| train | Cash | 273461 | 59 | 0.02% |
| train | Cheque | 1034265 | 194 | 0.02% |
| train | Credit Card | 735295 | 111 | 0.02% |
| train | Reinvestment | 481056 | 0 | 0.00% |
| train | Wire | 96944 | 0 | 0.00% |
| validation | ACH | 122934 | 925 | 0.75% |
| validation | Bitcoin | 30126 | 15 | 0.05% |
| validation | Cash | 108850 | 27 | 0.02% |
| validation | Cheque | 418777 | 59 | 0.01% |
| validation | Credit Card | 296572 | 57 | 0.02% |
| validation | Reinvestment | 0 | 0 | undefined |
| validation | Wire | 38661 | 0 | 0.00% |
| historical_test | ACH | 139209 | 1653 | 1.19% |
| historical_test | Bitcoin | 28779 | 13 | 0.05% |
| historical_test | Cash | 108580 | 22 | 0.02% |
| historical_test | Cheque | 411289 | 71 | 0.02% |
| historical_test | Credit Card | 291457 | 38 | 0.01% |
| historical_test | Reinvestment | 0 | 0 | undefined |
| historical_test | Wire | 36250 | 0 | 0.00% |

## Frozen-model historical diagnostic

| Format/group | Rows | Positives | Prevalence | TP | FP | FN | Precision | Recall | AP | Score p99 |
|---|---|---|---|---|---|---|---|---|---|---|
| ACH | 139209 | 1653 | 1.19% | 907 | 449 | 746 | 66.89% | 54.87% | 0.601030 | 0.090813 |
| non-ACH | 876355 | 144 | 0.02% | 0 | 0 | 144 | undefined | 0.00% | 0.001310 | 0.002317 |
| Bitcoin | 28779 | 13 | 0.05% | 0 | 0 | 13 | undefined | 0.00% | 0.001296 | 0.002903 |
| Cash | 108580 | 22 | 0.02% | 0 | 0 | 22 | undefined | 0.00% | 0.001217 | 0.002239 |
| Cheque | 411289 | 71 | 0.02% | 0 | 0 | 71 | undefined | 0.00% | 0.001341 | 0.002407 |
| Credit Card | 291457 | 38 | 0.01% | 0 | 0 | 38 | undefined | 0.00% | 0.001673 | 0.002246 |
| Wire | 36250 | 0 | 0.00% | 0 | 0 | 0 | undefined | undefined | — | 0.000085 |

## Generator interpretation

All 3,209 supplied structured-pattern records are ACH after exact 11-field joins; there are 5,177 total positive labels. None of the 694 total non-ACH positives has a supplied pattern assignment. ACH therefore carries real information about the composition of this synthetic benchmark. That association alone does not prove an implementation leak or make ACH inherently spurious.

The original [IBM AMLworld paper](https://papers.neurips.cc/paper_files/paper/2023/file/5f38404edff6f3f642d6fa5892479c42-Paper-Datasets_and_Benchmarks.pdf), Section 3.2 and Appendix Table 8, distinguishes structured laundering patterns from other illicit integration activity, such as payments disguised as ordinary expenses. This is consistent with incomplete structured-pattern membership among positive labels. It does not establish the mechanism of each unassigned row or prove that the generator restricts every laundering pattern to ACH.

A model that uses ACH can be accurate on this generator and fail on other payment rails. Removing format may also remove a legitimate benchmark signal without recovering a new behavioral signal. We compare this empirically rather than deciding from importance alone.

`model_comparison.json` includes exact confusion counts, Wilson precision/recall intervals, score quantiles by class and all formats for validation/test. `frozen_false_negative_samples.json` contains top-score false-negative examples for ACH/non-ACH, with exact source positions. `feature_distributions.json` compares every numeric input by class and format group; `feature_distributions_by_format.json` additionally covers each individual format in train/validation/historical test. Monetary-value distributions are stratified by the relevant currency; currencies are never summed or converted. Graph count ratios and times retain their units. Mean/range comparisons do not prove predictive value.
