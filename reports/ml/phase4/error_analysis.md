# Selected-model diagnostic error analysis

| Segment | Rows | Positives | Prevalence | Alerts | TP | FP | Precision | Recall | AP |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ordinary | 1014456 | 1142 | 0.11% | 900 | 480 | 420 | 53.33% | 42.03% | 0.418925 |
| sparse_tail | 1108 | 655 | 59.12% | 456 | 427 | 29 | 93.64% | 65.19% | 0.940940 |

The full original test remains the primary diagnostic population. Neither segment was removed or used to choose a model/threshold. The 1,108-row sparse tail has 655 positives and is tied to supplied pattern scenarios; its high prevalence is not representative of ordinary traffic. Source identity and exact pattern trace were established in Phase3.

| Endpoint-history group | Rows | Positives | TP | FP | FN | Precision | Recall |
| --- | --- | --- | --- | --- | --- | --- | --- |
| both_endpoints_seen_in_train | 1013445 | 1727 | 872 | 446 | 855 | 66.16% | 50.49% |
| at_least_one_endpoint_unseen_in_train | 2119 | 70 | 35 | 3 | 35 | 92.11% | 50.00% |

Currency/payment-format breakdowns, prevalence, sample counts and labeled FP/FN examples are in `error_analysis.json`. These post-selection diagnostics are not a license to tune again on historical test. Scores do not prove intent, and feature importance does not establish causality.
