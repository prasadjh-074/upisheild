# Causal review workload

Historical data and pattern labels were previously examined. These are development diagnostics, not independent confirmation. The prediction is a transaction-label risk score attached to the sender at event time; it is not an adjudicated account probability. Case budgets count new connected-case admission slots, while precision/recall use original transaction labels. No adjudicated case precision is available.

A case starts on a threshold-qualified transaction and connects same-UTC-day candidate rows through shared endpoints. First eligible new cases take slots; no retrospective top-K. Cases merge transitively; spent slots are not refunded. Previously rejected rows remain rejected even if later linked to an admitted case. IDs, scores and timestamp/source order determine admission; labels are evaluated afterwards. Same-time source order deterministically resolves admission, without leaking same-time feature state. No actual human review completion or service-time queue is simulated.

| Method | Cases/day | TP / FP | Transaction P / R | Ordinary TP / FP | Oversize warning |
| --- | --- | --- | --- | --- | --- |
| A_corrected_context | 25 | 434 / 49 | 89.86% / 24.15% | 112 / 33 | False |
| A_corrected_context | 50 | 594 / 106 | 84.86% / 33.06% | 180 / 78 | False |
| A_corrected_context | 100 | 744 / 195 | 79.23% / 41.40% | 317 / 166 | False |
| A_corrected_context | 200 | 866 / 292 | 74.78% / 48.19% | 439 / 263 | False |
| B_behavior_only | 25 | 304 / 64 | 82.61% / 16.92% | 61 / 52 | False |
| B_behavior_only | 50 | 388 / 122 | 76.08% / 21.59% | 117 / 109 | False |
| B_behavior_only | 100 | 459 / 231 | 66.52% / 25.54% | 188 / 218 | False |
| B_behavior_only | 200 | 509 / 405 | 55.69% / 28.32% | 238 / 392 | False |
| C_motif_regularized | 25 | 305 / 61 | 83.33% / 16.97% | 69 / 48 | False |
| C_motif_regularized | 50 | 377 / 112 | 77.10% / 20.98% | 124 / 99 | False |
| C_motif_regularized | 100 | 459 / 216 | 68.00% / 25.54% | 206 / 203 | False |
| C_motif_regularized | 200 | 503 / 327 | 60.60% / 27.99% | 250 / 314 | False |
| C_motif_weight3 | 25 | 296 / 62 | 82.68% / 16.47% | 56 / 51 | False |
| C_motif_weight3 | 50 | 377 / 127 | 74.80% / 20.98% | 103 / 113 | False |
| C_motif_weight3 | 100 | 439 / 246 | 64.09% / 24.43% | 165 / 232 | False |
| C_motif_weight3 | 200 | 519 / 448 | 53.67% / 28.88% | 245 / 434 | False |
| Frozen_Phase4 | 25 | 434 / 49 | 89.86% / 24.15% | 112 / 33 | False |
| Frozen_Phase4 | 50 | 594 / 106 | 84.86% / 33.06% | 180 / 78 | False |
| Frozen_Phase4 | 100 | 744 / 195 | 79.23% / 41.40% | 317 / 166 | False |
| Frozen_Phase4 | 200 | 866 / 292 | 74.78% / 48.19% | 439 / 263 | False |
| Frozen_NoFormat_Phase6 | 25 | 316 / 59 | 84.27% / 17.58% | 66 / 49 | False |
| Frozen_NoFormat_Phase6 | 50 | 410 / 121 | 77.21% / 22.82% | 120 / 107 | False |
| Frozen_NoFormat_Phase6 | 100 | 493 / 230 | 68.19% / 27.43% | 203 / 216 | False |
| Frozen_NoFormat_Phase6 | 200 | 554 / 428 | 56.42% / 30.83% | 264 / 414 | False |
| Rules | 25 | 63 / 40513 | 0.16% / 3.51% | 63 / 40513 | True |
| Rules | 50 | 80 / 50149 | 0.16% / 4.45% | 80 / 50149 | True |
| Rules | 100 | 86 / 56571 | 0.15% / 4.79% | 86 / 56571 | True |
| Rules | 200 | 90 / 59324 | 0.15% / 5.01% | 90 / 59324 | True |

## Units and ordinary-period guard

A at100cases/day: 317 ordinary TP, 166 ordinary FP, precision 65.63%, recall 27.76%. At100 **transactions**/day with exactly the same A model/threshold: ordinary TP 168, FP 132; all-period TP 536, FP 156. The difference comes from aggregation/capacity units, not an improved classifier. Rechecking the preserved Phase6 review_capacity_analysis.json, A_frozen/historical_test/capacity100 already records 168 ordinary TP and132FP, matching this recomputation exactly. Thus the task premise of zero ordinary TP at100alerts/day is not supported for this frozen model and cohort; it must not be repeated or presented as a new repair. Historical evidence is preserved unchanged.

Daily records include admission slots, final connected components, admitted and observed evidence transactions, maximum members, repeat-account new cases, merges, population positives and TP/FP. Rule cases can be enormous (>100 evidence rows); equal case counts do not guarantee equal reviewer effort. No adjudicated case precision or human review time is available.

Ordinary/tail boundary is fixed at 2022-09-11T00:00:00Z. Historical ordinary 1,014,456 rows/1142 positives; tail 1,108/655. Tail prevalence is not a normal daily operational workload.

Detection delay is first labeled sender onset to first admitted sender candidate at/after onset, incident senders in the evaluation window only. Pre-label flags receive no credit. Medians/p90 are detected-only and accompanied by right-censored account counts in queue_results.json. This is an account-label proxy, not fraud onset, loss prevention or processing latency. Full causal evidence rows are private in work/selected_100case_queue_audit.jsonl.
