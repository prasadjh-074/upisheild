# Phase 6 — Causal review-capacity simulation

All results are controlled within-dataset development diagnostics. Historical test labels were already examined before this study. No independent confirmation or production promotion is claimed. Thresholds of new models were chosen on validation only; frozen A retains exactly 0.09536953007773108. Model variants share the original chronological populations; the router fits supported formats separately and retains all other rows through B.

**First above-threshold arrivals per UTC day**, at capacities 25/50/100/200. Admission uses no label and no later scores. Same-time events retain source-row order. Each model has one global capacity across formats, not a fresh budget per format. State and feature histories continue independently of admission. The queue starts at each evaluation boundary and drops excess daily arrivals; no backlog or analyst-completion model is claimed. This is not retrospective daily top-score ranking.

| Model | Daily cap | Group | Alerts | TP | FP | Precision | Recall |
|---|---|---|---|---|---|---|---|
| A_frozen | 25 | overall | 237 | 205 | 32 | 86.50% | 11.41% |
| A_frozen | 25 | ACH | 237 | 205 | 32 | 86.50% | 12.40% |
| A_frozen | 25 | non-ACH | 0 | 0 | 0 | undefined | 0.00% |
| A_frozen | 50 | overall | 412 | 339 | 73 | 82.28% | 18.86% |
| A_frozen | 50 | ACH | 412 | 339 | 73 | 82.28% | 20.51% |
| A_frozen | 50 | non-ACH | 0 | 0 | 0 | undefined | 0.00% |
| A_frozen | 100 | overall | 692 | 536 | 156 | 77.46% | 29.83% |
| A_frozen | 100 | ACH | 692 | 536 | 156 | 77.46% | 32.43% |
| A_frozen | 100 | non-ACH | 0 | 0 | 0 | undefined | 0.00% |
| A_frozen | 200 | overall | 972 | 731 | 241 | 75.21% | 40.68% |
| A_frozen | 200 | ACH | 972 | 731 | 241 | 75.21% | 44.22% |
| A_frozen | 200 | non-ACH | 0 | 0 | 0 | undefined | 0.00% |
| B_no_format | 25 | overall | 218 | 165 | 53 | 75.69% | 9.18% |
| B_no_format | 25 | ACH | 179 | 165 | 14 | 92.18% | 9.98% |
| B_no_format | 25 | non-ACH | 39 | 0 | 39 | 0.00% | 0.00% |
| B_no_format | 50 | overall | 379 | 277 | 102 | 73.09% | 15.41% |
| B_no_format | 50 | ACH | 300 | 277 | 23 | 92.33% | 16.76% |
| B_no_format | 50 | non-ACH | 79 | 0 | 79 | 0.00% | 0.00% |
| B_no_format | 100 | overall | 604 | 401 | 203 | 66.39% | 22.31% |
| B_no_format | 100 | ACH | 441 | 401 | 40 | 90.93% | 24.26% |
| B_no_format | 100 | non-ACH | 163 | 0 | 163 | 0.00% | 0.00% |
| B_no_format | 200 | overall | 878 | 500 | 378 | 56.95% | 27.82% |
| B_no_format | 200 | ACH | 570 | 500 | 70 | 87.72% | 30.25% |
| B_no_format | 200 | non-ACH | 308 | 0 | 308 | 0.00% | 0.00% |
| C_behaviour_graph | 25 | overall | 206 | 131 | 75 | 63.59% | 7.29% |
| C_behaviour_graph | 25 | ACH | 142 | 131 | 11 | 92.25% | 7.92% |
| C_behaviour_graph | 25 | non-ACH | 64 | 0 | 64 | 0.00% | 0.00% |
| C_behaviour_graph | 50 | overall | 349 | 193 | 156 | 55.30% | 10.74% |
| C_behaviour_graph | 50 | ACH | 215 | 193 | 22 | 89.77% | 11.68% |
| C_behaviour_graph | 50 | non-ACH | 134 | 0 | 134 | 0.00% | 0.00% |
| C_behaviour_graph | 100 | overall | 502 | 210 | 292 | 41.83% | 11.69% |
| C_behaviour_graph | 100 | ACH | 252 | 210 | 42 | 83.33% | 12.70% |
| C_behaviour_graph | 100 | non-ACH | 250 | 0 | 250 | 0.00% | 0.00% |
| C_behaviour_graph | 200 | overall | 702 | 262 | 440 | 37.32% | 14.58% |
| C_behaviour_graph | 200 | ACH | 355 | 262 | 93 | 73.80% | 15.85% |
| C_behaviour_graph | 200 | non-ACH | 347 | 0 | 347 | 0.00% | 0.00% |
| D_format_weighted | 25 | overall | 195 | 143 | 52 | 73.33% | 7.96% |
| D_format_weighted | 25 | ACH | 159 | 143 | 16 | 89.94% | 8.65% |
| D_format_weighted | 25 | non-ACH | 36 | 0 | 36 | 0.00% | 0.00% |
| D_format_weighted | 50 | overall | 323 | 218 | 105 | 67.49% | 12.13% |
| D_format_weighted | 50 | ACH | 252 | 218 | 34 | 86.51% | 13.19% |
| D_format_weighted | 50 | non-ACH | 71 | 0 | 71 | 0.00% | 0.00% |
| D_format_weighted | 100 | overall | 468 | 258 | 210 | 55.13% | 14.36% |
| D_format_weighted | 100 | ACH | 331 | 258 | 73 | 77.95% | 15.61% |
| D_format_weighted | 100 | non-ACH | 137 | 0 | 137 | 0.00% | 0.00% |
| D_format_weighted | 200 | overall | 668 | 351 | 317 | 52.54% | 19.53% |
| D_format_weighted | 200 | ACH | 449 | 351 | 98 | 78.17% | 21.23% |
| D_format_weighted | 200 | non-ACH | 219 | 0 | 219 | 0.00% | 0.00% |
| E_format_router | 25 | overall | 235 | 156 | 79 | 66.38% | 8.68% |
| E_format_router | 25 | ACH | 163 | 156 | 7 | 95.71% | 9.44% |
| E_format_router | 25 | non-ACH | 72 | 0 | 72 | 0.00% | 0.00% |
| E_format_router | 50 | overall | 410 | 251 | 159 | 61.22% | 13.97% |
| E_format_router | 50 | ACH | 264 | 251 | 13 | 95.08% | 15.18% |
| E_format_router | 50 | non-ACH | 146 | 0 | 146 | 0.00% | 0.00% |
| E_format_router | 100 | overall | 692 | 374 | 318 | 54.05% | 20.81% |
| E_format_router | 100 | ACH | 398 | 374 | 24 | 93.97% | 22.63% |
| E_format_router | 100 | non-ACH | 294 | 0 | 294 | 0.00% | 0.00% |
| E_format_router | 200 | overall | 1047 | 432 | 615 | 41.26% | 24.04% |
| E_format_router | 200 | ACH | 460 | 431 | 29 | 93.70% | 26.07% |
| E_format_router | 200 | non-ACH | 587 | 1 | 586 | 0.17% | 0.69% |


Full validation/test tables, actual daily volumes, ordinary/sparse-tail strata and individual formats are in `review_capacity_analysis.json`. Sparse-tail days contain very few transactions and high prevalence; a daily quota is a feasibility comparison, not an approved staffing limit. Capacity selection was not optimized on historical labels. No serving, network, browser, settlement or human-review delay was measured.
