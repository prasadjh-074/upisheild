# Causal review-capacity evaluation

| Profile | Detection population | Alerts/day | Admitted records | Unique tx TP | Unique tx FP | Tx precision | Recall | Final admitted groups |
|---|---|---|---|---|---|---|---|---|
| baseline | validation | 25 | 50 | 1 | 49 | 2.0000% | 0.0923% | 46 |
| baseline | historical_test | 25 | 50 | 0 | 50 | 0.0000% | 0.0000% | 38 |
| baseline | historical_ordinary | 25 | 50 | 0 | 50 | 0.0000% | 0.0000% | 38 |
| baseline | historical_sparse_tail | 25 | 0 | 0 | 0 | undefined | 0.0000% | 0 |
| baseline | validation | 50 | 100 | 1 | 99 | 1.0000% | 0.0923% | 93 |
| baseline | historical_test | 50 | 100 | 0 | 100 | 0.0000% | 0.0000% | 65 |
| baseline | historical_ordinary | 50 | 100 | 0 | 100 | 0.0000% | 0.0000% | 65 |
| baseline | historical_sparse_tail | 50 | 0 | 0 | 0 | undefined | 0.0000% | 0 |
| baseline | validation | 100 | 200 | 1 | 199 | 0.5000% | 0.0923% | 169 |
| baseline | historical_test | 100 | 200 | 0 | 199 | 0.0000% | 0.0000% | 104 |
| baseline | historical_ordinary | 100 | 200 | 0 | 199 | 0.0000% | 0.0000% | 104 |
| baseline | historical_sparse_tail | 100 | 0 | 0 | 0 | undefined | 0.0000% | 0 |
| baseline | validation | 200 | 400 | 1 | 399 | 0.2500% | 0.0923% | 291 |
| baseline | historical_test | 200 | 400 | 0 | 397 | 0.0000% | 0.0000% | 153 |
| baseline | historical_ordinary | 200 | 400 | 0 | 397 | 0.0000% | 0.0000% | 153 |
| baseline | historical_sparse_tail | 200 | 0 | 0 | 0 | undefined | 0.0000% | 0 |
| coverage | validation | 25 | 50 | 0 | 50 | 0.0000% | 0.0000% | 50 |
| coverage | historical_test | 25 | 124 | 70 | 49 | 58.8235% | 3.8954% | 114 |
| coverage | historical_ordinary | 25 | 50 | 0 | 47 | 0.0000% | 0.0000% | 47 |
| coverage | historical_sparse_tail | 25 | 74 | 70 | 2 | 97.2222% | 10.6870% | 67 |
| coverage | validation | 50 | 100 | 0 | 99 | 0.0000% | 0.0000% | 99 |
| coverage | historical_test | 50 | 174 | 70 | 98 | 41.6667% | 3.8954% | 163 |
| coverage | historical_ordinary | 50 | 100 | 0 | 96 | 0.0000% | 0.0000% | 96 |
| coverage | historical_sparse_tail | 50 | 74 | 70 | 2 | 97.2222% | 10.6870% | 67 |
| coverage | validation | 100 | 200 | 0 | 198 | 0.0000% | 0.0000% | 198 |
| coverage | historical_test | 100 | 274 | 70 | 196 | 26.3158% | 3.8954% | 261 |
| coverage | historical_ordinary | 100 | 200 | 0 | 194 | 0.0000% | 0.0000% | 194 |
| coverage | historical_sparse_tail | 100 | 74 | 70 | 2 | 97.2222% | 10.6870% | 67 |
| coverage | validation | 200 | 400 | 0 | 396 | 0.0000% | 0.0000% | 393 |
| coverage | historical_test | 200 | 474 | 70 | 389 | 15.2505% | 3.8954% | 453 |
| coverage | historical_ordinary | 200 | 400 | 0 | 387 | 0.0000% | 0.0000% | 386 |
| coverage | historical_sparse_tail | 200 | 74 | 70 | 2 | 97.2222% | 10.6870% | 67 |
| workload | validation | 25 | 50 | 1 | 49 | 2.0000% | 0.0923% | 50 |
| workload | historical_test | 25 | 50 | 0 | 50 | 0.0000% | 0.0000% | 50 |
| workload | historical_ordinary | 25 | 50 | 0 | 50 | 0.0000% | 0.0000% | 50 |
| workload | historical_sparse_tail | 25 | 0 | 0 | 0 | undefined | 0.0000% | 0 |
| workload | validation | 50 | 100 | 1 | 99 | 1.0000% | 0.0923% | 100 |
| workload | historical_test | 50 | 100 | 0 | 100 | 0.0000% | 0.0000% | 100 |
| workload | historical_ordinary | 50 | 100 | 0 | 100 | 0.0000% | 0.0000% | 100 |
| workload | historical_sparse_tail | 50 | 0 | 0 | 0 | undefined | 0.0000% | 0 |
| workload | validation | 100 | 200 | 1 | 199 | 0.5000% | 0.0923% | 170 |
| workload | historical_test | 100 | 200 | 0 | 200 | 0.0000% | 0.0000% | 199 |
| workload | historical_ordinary | 100 | 200 | 0 | 200 | 0.0000% | 0.0000% | 199 |
| workload | historical_sparse_tail | 100 | 0 | 0 | 0 | undefined | 0.0000% | 0 |
| workload | validation | 200 | 330 | 8 | 322 | 2.4242% | 0.7387% | 223 |
| workload | historical_test | 200 | 403 | 1 | 402 | 0.2481% | 0.0556% | 284 |
| workload | historical_ordinary | 200 | 403 | 1 | 402 | 0.2481% | 0.0876% | 284 |
| workload | historical_sparse_tail | 200 | 0 | 0 | 0 | undefined | 0.0000% | 0 |

Full streaming/daily/weekly results and daily counts are in `review_capacity_results.json`. Quotas are global per **availability UTC day**, not per account, currency, detector or partition. The first eligible arrivals are admitted in deterministic event/source/endpoint order; no future score or label ranks them. Queues and cooldowns are warmed from the full beginning, with no artificial mid-day reset at validation/test boundaries. There is no modeled backlog; excess arrivals are dropped. Daily/weekly batch candidates enter only at actual batch-close availability; final closures can occur beyond the observed ledger.

Ordinary and sparse-tail results must be read separately. The tail contains1,108 rows and655 positives, versus1,014,456 ordinary historical rows and1,142 positives. High tail precision is not a representative staffing estimate for dense ordinary days. Any capacity success concentrated in that tail is development evidence, not an operational guarantee. Capacities25/50/100/200 are study points, not approved production staffing.

Transaction metrics deduplicate source rows; the capacity consumes candidate records, so TP+FP transaction counts may be lower than admitted record count. Cases are connected components of admitted candidate endpoints per availability day. Online new-case creations and later-merged final components are reported separately. Later merges do not influence admission. There are no adjudicated case labels: `adjudicated_case_precision=null`. The separately named positive-alert-group rate is a descriptive proxy and can be inflated by giant connected groups; largest-group sizes are retained. It must not be called fraud-case precision.
