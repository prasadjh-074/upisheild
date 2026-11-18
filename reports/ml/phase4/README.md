# Phase 4 deliverable index

Start with [PHASE4_REPORT.md](PHASE4_REPORT.md). These are completed experimental measurements; no production model was replaced. Experiment ID `lgb_original` denotes the new LightGBM trained on original-distribution corrected features.

1. [Full feature-generation manifest](full_feature_generation_manifest.json)
2. [Data integrity and account-overlap report](data_integrity_report.md)
3. [Model experiment registry](model_experiment_registry.json), [fixed plan](experiment_plan.json), [environment](environment.json)
4. [Baseline comparison](baseline_comparison.md), [fair legacy threshold-policy comparison](legacy_policy_comparison.md)
5. [Precision-recall figures](figures/), [complete metrics](metric_details.md)
6. [Threshold and ranking-capacity analysis](threshold_analysis.md), [causal versus retrospective capped queues](manual_review_capacity.md)
7. [Measured feature ablations](feature_ablation_results.md), [imbalance strategy results](imbalance_strategy_report.md)
8. [Error and scenario-segment analysis](error_analysis.md)
9. [Locked model selection](model_selection_report.md), [independent confirmation limitations](independent_confirmation.md)
10. [Reproduction instructions](reproduction_instructions.md), [pinned requirements](requirements.txt), [runtime/memory/latency](runtime_memory_latency.md), [verification evidence](verification_evidence.json)

Large data, model weights and predictions are under ignored `work/`. The full 5,078,345-row Parquet exists there; the 526-row Phase3 sample was used only as a cross-check. Both dataset and fitted-artifact checksums are recorded. The four released configurations remain manual-review-only.

All historical-test outcomes are diagnostic. Synthetic scenario construction, payment-format associations and heavy account overlap limit claims about unseen real-world traffic. No new compatible untouched confirmation dataset was evaluated. No model fitting was repeated after historical test outcomes became visible.
