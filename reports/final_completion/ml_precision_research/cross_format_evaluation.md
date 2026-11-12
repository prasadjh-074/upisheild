# Cross-format and pattern evaluation

| Method | Non-ACH TP / FP | Recall | ACH P / R |
| --- | --- | --- | --- |
| A_corrected_context | 0 / 0 | 0.00% | 66.89% / 54.87% |
| B_behavior_only | 0 / 659 | 0.00% | 82.03% / 34.24% |
| C_motif_regularized | 0 / 405 | 0.00% | 84.50% / 32.00% |
| C_motif_weight3 | 0 / 716 | 0.00% | 78.05% / 35.27% |
| Frozen_Phase4 | 0 / 0 | 0.00% | 66.89% / 54.87% |
| Frozen_NoFormat_Phase6 | 0 / 702 | 0.00% | 82.12% / 37.51% |
| Rules | 88 / 70868 | 61.11% | 3.06% / 1.81% |

Historical non-ACH: 876,355 rows, 144 positives. Selected A makes no alerts; precision is undefined (not zero), recall0%. Lowering a cut using these outcomes would invalidate the locked comparison. B/C remove categorical format and currency identity but still detect zero non-ACH positives at selected cuts, while adding non-ACH false positives. Removing a category does not remove synthetic generation dependence.

All 3,209 uniquely joined supplied pattern transactions are ACH. pattern_recall.json reports positive-only listed-row recall by pattern; no pattern precision or adjudicated ring/case accuracy is invented. Incomplete supplied scenario coverage prevents an independent unseen-pattern claim. No new leave-pattern-out fit was conducted in this finite comparison. See official dataset audit and prospective external-validation protocol.

ACH is strongly associated with how these supplied synthetic patterns appear; it cannot simply be declared a spurious field. Equally, strong ACH metrics cannot establish cross-format robustness.
