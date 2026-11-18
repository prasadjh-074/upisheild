# UPIShield targeted non-ACH recovery — completed

**Final outcome: REJECT** the tested nonACH recovery candidates at the fixed100-alert/day workload. No nonACH true positives entered any tested10/25-slot reservation.

Read in order:

1. [Cheque/Card score audit](01_cheque_card_score_audit.md)
2. [Behavioral shift](02_non_ach_behavior_shift.md)
3. [Pre-fit training decision](03_training_decision.md)
4. [Model comparison](04_non_ach_model_comparison.md)
5. [Review allocation](05_review_allocation_comparison.md)
6. [Final decision](06_final_decision.md)

Machine-readable evidence: experiment_manifest.json, training_plan.json, threshold_lock.json, targeted_threshold_lock.json, allocation_lock.json, metrics.json, model_comparison.json, pattern_provenance_check.json, bitcoin_pattern_raw_check.json and verification_evidence.json. Exact reproduction: reproduction_commands.md.

History, weights, prediction arrays, raw source traces and temporary logs are under ignored work/. No large feature table or model weight is included in the public report set. No application, frozen release or academic submission changes.

Important correction:3208 supplied pattern rows are ACH and one is Bitcoin. The original pre-fit behavior_shift.json retains inherited metadata as frozen evidence; pattern_provenance_check.json supersedes that textual claim. The correction did not change any cohort label, feature, model or selection.

