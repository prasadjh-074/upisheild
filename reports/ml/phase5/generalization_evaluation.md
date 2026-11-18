# Generalization evaluation status

**Independent generalization: not established. No independent-data evaluation was performed.** The measurements below reproduce the frozen model on already known development/history at the unchanged threshold.

| Known population | Rows | Positives | Prevalence | Alerts | Precision | Recall | F1 | AP | Alert rate | FP / 1000 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| validation | 1015920 | 1083 | 0.10660% | 722 | 64.54% | 43.03% | 51.63% | 0.465966 | 0.07% | 0.251988 |
| validation_ordinary | 1015920 | 1083 | 0.10660% | 722 | 64.54% | 43.03% | 51.63% | 0.465966 | 0.07% | 0.251988 |
| validation_sparse_tail | 0 | 0 | — | 0 | — | — | — | — | — | — |
| historical_test | 1015564 | 1797 | 0.17695% | 1356 | 66.89% | 50.47% | 57.53% | 0.553963 | 0.13% | 0.442119 |
| historical_test_ordinary | 1014456 | 1142 | 0.11257% | 900 | 53.33% | 42.03% | 47.01% | 0.418925 | 0.09% | 0.414015 |
| historical_test_sparse_tail | 1108 | 655 | 59.11552% | 456 | 93.64% | 65.19% | 76.87% | 0.940940 | 41.16% | 26.173285 |

| Known supplied pattern type | Type occurs in training | Listed test positives | Detected | Conditional recall |
| --- | --- | --- | --- | --- |
| BIPARTITE | True | 74 | 33 | 44.59% |
| CYCLE | True | 109 | 60 | 55.05% |
| FAN-IN | True | 137 | 92 | 67.15% |
| FAN-OUT | True | 140 | 109 | 77.86% |
| GATHER-SCATTER | True | 401 | 302 | 75.31% |
| RANDOM | True | 86 | 53 | 61.63% |
| SCATTER-GATHER | True | 252 | 194 | 76.98% |
| STACK | True | 140 | 62 | 44.29% |

All 8 test pattern types also occur in training; there is no unseen-type test. There are 155 test attempt IDs without listed training rows, but these same-source scenario records were already examined and cannot establish independent pattern generalization. Attempt coverage is in `known_pattern_diagnostics.json`.

Exact joins cover 3,209 listed pattern transactions, not all 5,177 labels. Pattern membership enumerates positives only: precision/AP by pattern are not identifiable without an assigned negative population, so they are intentionally null. Conditional recall is legitimate within the listed positive denominator. An attempt with all its listed test rows flagged is not necessarily a fully detected ring across its whole history.

Currency, receiving currency, payment format and per-day metrics with counts/prevalence appear in `generalization_diagnostic_metrics.json`; they remain diagnostics, not independent confirmation. The selected artifact reproduced 200 saved prediction rows within absolute tolerance 1e-12. The model was not fitted, altered or retuned.
