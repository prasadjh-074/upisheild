# Fixed-threshold manual-review queue analysis

| Population | Policy | Daily K | Selected transactions | TP | FP | Precision | Recall |
| --- | --- | --- | --- | --- | --- | --- | --- |
| validation | causal_first_K_above_threshold | 50 | 150 | 99 | 51 | 66.00% | 9.14% |
| validation | retrospective_best_K_above_threshold | 50 | 150 | 139 | 11 | 92.67% | 12.83% |
| validation | causal_first_K_above_threshold | 100 | 300 | 197 | 103 | 65.67% | 18.19% |
| validation | retrospective_best_K_above_threshold | 100 | 300 | 260 | 40 | 86.67% | 24.01% |
| validation | causal_first_K_above_threshold | 500 | 722 | 466 | 256 | 64.54% | 43.03% |
| validation | retrospective_best_K_above_threshold | 500 | 722 | 466 | 256 | 64.54% | 43.03% |
| validation | causal_first_K_above_threshold | 1000 | 722 | 466 | 256 | 64.54% | 43.03% |
| validation | retrospective_best_K_above_threshold | 1000 | 722 | 466 | 256 | 64.54% | 43.03% |
| historical_test | causal_first_K_above_threshold | 50 | 412 | 339 | 73 | 82.28% | 18.86% |
| historical_test | retrospective_best_K_above_threshold | 50 | 412 | 388 | 24 | 94.17% | 21.59% |
| historical_test | causal_first_K_above_threshold | 100 | 692 | 536 | 156 | 77.46% | 29.83% |
| historical_test | retrospective_best_K_above_threshold | 100 | 692 | 616 | 76 | 89.02% | 34.28% |
| historical_test | causal_first_K_above_threshold | 500 | 1351 | 906 | 445 | 67.06% | 50.42% |
| historical_test | retrospective_best_K_above_threshold | 500 | 1351 | 907 | 444 | 67.14% | 50.47% |
| historical_test | causal_first_K_above_threshold | 1000 | 1356 | 907 | 449 | 66.89% | 50.47% |
| historical_test | retrospective_best_K_above_threshold | 1000 | 1356 | 907 | 449 | 66.89% | 50.47% |

These are offline evaluations of the locked validation threshold. Causal first-K admits the first K above-threshold transactions in timestamp/source order per UTC day; it never looks at later scores. Retrospective best-K uses the full day of scores and is explicitly day-close triage. Neither policy approves, rejects or blocks money; the unit is individual review candidates, not connected cases. All four budgets were predefined comparison points, not selected using test results. Recall uses every positive in the original complete population, including the sparse tail. Boundary days can be partial. The ranking-only @K tables elsewhere may fill slots below threshold; this table does not.

| Population | UTC epoch day | Rows | Positives | Above-threshold alerts | TP | FP |
| --- | --- | --- | --- | --- | --- | --- |
| validation | 19241 | 202060 | 233 | 169 | 97 | 72 |
| validation | 19242 | 482751 | 497 | 331 | 209 | 122 |
| validation | 19243 | 331109 | 353 | 222 | 160 | 62 |
| historical_test | 19243 | 151664 | 186 | 116 | 61 | 55 |
| historical_test | 19244 | 654467 | 514 | 505 | 211 | 294 |
| historical_test | 19245 | 208325 | 442 | 279 | 208 | 71 |
| historical_test | 19246 | 396 | 232 | 148 | 138 | 10 |
| historical_test | 19247 | 281 | 170 | 116 | 110 | 6 |
| historical_test | 19248 | 184 | 106 | 80 | 72 | 8 |
| historical_test | 19249 | 121 | 70 | 50 | 46 | 4 |
| historical_test | 19250 | 46 | 28 | 22 | 21 | 1 |
| historical_test | 19251 | 46 | 26 | 25 | 25 | 0 |
| historical_test | 19252 | 23 | 15 | 7 | 7 | 0 |
| historical_test | 19253 | 11 | 8 | 8 | 8 | 0 |
