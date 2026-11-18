# Phase1B — Rule optimization study

All comparisons use the immutable 5,078,345-row synthetic ledger and original timestamp-group-preserving train/validation/historical boundaries. Configurations were chosen using train/validation only. The historical test was already examined in earlier phases and remains diagnostic, not independent confirmation. No production replacement or financial action is authorized.

| Profile | Historical records | Tx TP | Tx FP | Precision | Recall | Precision Wilson95% |
|---|---|---|---|---|---|---|
| baseline | 72167 | 118 | 71819 | 0.1640% | 6.5665% | 0.137%–0.196% |
| coverage | 52674 | 201 | 51424 | 0.3893% | 11.1853% | 0.339%–0.447% |
| workload | 960 | 7 | 952 | 0.7299% | 0.3895% | 0.354%–1.499% |

No profile met the joint validation goal of fewer FP with preserved precision/recall. Production remains unchanged. The coverage profile buys additional detections with workload; the workload profile sacrifices recall. Queue results are separately stratified for ordinary and sparse-tail periods. At100/day, all three profiles admitted zero ordinary-period historical true positives; the coverage profile admitted70 positives, all in the sparse tail.

- [detector_error_analysis.md](detector_error_analysis.md)
- [rule_threshold_experiments.md](rule_threshold_experiments.md)
- [multi_signal_evaluation.md](multi_signal_evaluation.md)
- [candidate_deduplication_analysis.md](candidate_deduplication_analysis.md)
- [timing_analysis.md](timing_analysis.md)
- [streaming_vs_batch.md](streaming_vs_batch.md)
- [review_capacity_results.md](review_capacity_results.md)
- [recommended_rule_configuration.md](recommended_rule_configuration.md)
- [reproduction_commands_and_tests.md](reproduction_commands_and_tests.md)
- [verification_evidence.json](verification_evidence.json)

Independent case precision is unavailable. Money exposure is a per-currency simulation proxy. All releases remain manual-review-only; no model or production rule was replaced.
