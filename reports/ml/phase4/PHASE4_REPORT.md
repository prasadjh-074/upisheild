# UPIShield Phase 4 completed experiments

All corrected features were generated for **5,078,345 rows** and stored in verified Parquet (552,080,225 bytes). Training-only preprocessing produces a 148-column float32 matrix from 83 causal source features. Original validation/test populations were not rebalanced. Thirteen bounded candidate fits completed; model/feature/data hashes and costs are recorded. Model selection was locked on validation before historical-test scoring.

**Selected by validation: lgb_original**. At validation-only threshold 0.0953695301: validation precision/recall/F1 **64.54%/43.03%/51.63%**; historical diagnostic **66.89%/50.47%/57.53%**, AP **0.55396**. Test-only improvements are not independent generalization.

| Model | Training rows | Inputs | Validation AP | Val precision | Val recall | Val F1 | Diagnostic test AP | Test precision | Test recall | Test F1 | Test alerts | Test TP | Fit sec | Worker peak GiB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| logreg_weighted_under100 | 231997 | 148 | 0.15175 | 28.26% | 21.42% | 24.37% | 0.18467 | 29.62% | 22.37% | 25.49% | 1357 | 402 | 55.2 | 2.48 |
| rf_balanced_under100 | 231997 | 148 | 0.25062 | 58.69% | 25.58% | 35.63% | 0.29074 | 55.37% | 27.82% | 37.04% | 903 | 500 | 14.3 | 2.61 |
| xgb_original | 3046861 | 148 | 0.43774 | 59.31% | 44.14% | 50.61% | 0.51295 | 60.60% | 50.58% | 55.14% | 1500 | 909 | 186.9 | 3.38 |
| xgb_weight10 | 3046861 | 148 | 0.40660 | 56.49% | 41.00% | 47.51% | 0.47645 | 60.17% | 47.41% | 53.03% | 1416 | 852 | 180.9 | 3.55 |
| lgb_original | 3046861 | 148 | 0.46597 | 64.54% | 43.03% | 51.63% | 0.55396 | 66.89% | 50.47% | 57.53% | 1356 | 907 | 126.7 | 3.69 |
| lgb_weight10 | 3046861 | 148 | 0.43138 | 62.85% | 41.09% | 49.69% | 0.51116 | 65.64% | 47.52% | 55.13% | 1301 | 854 | 133.4 | 3.53 |
| lgb_under100 | 231997 | 148 | 0.42013 | 62.25% | 40.35% | 48.96% | 0.49580 | 64.15% | 46.41% | 53.86% | 1300 | 834 | 37.7 | 2.81 |
| logistic_sgd_original | 3046861 | 148 | 0.20549 | 44.04% | 23.55% | 30.69% | 0.25337 | 42.85% | 29.83% | 35.17% | 1251 | 536 | 13.5 | 2.55 |
| logistic_sgd_weighted_original | 3046861 | 148 | 0.01577 | 1.72% | 78.95% | 3.36% | 0.01429 | 1.46% | 88.70% | 2.86% | 109525 | 1594 | 51.7 | 2.50 |
| lgb_ablation_basic | 3046861 | 42 | 0.05004 | 10.39% | 21.98% | 14.11% | 0.09099 | 16.15% | 24.99% | 19.62% | 2781 | 449 | 6.7 | 3.76 |
| lgb_ablation_basic_temporal | 3046861 | 74 | 0.20873 | 28.11% | 28.62% | 28.36% | 0.28546 | 36.57% | 32.89% | 34.63% | 1616 | 591 | 69.8 | 4.05 |
| lgb_ablation_basic_graph | 3046861 | 74 | 0.30994 | 38.23% | 32.69% | 35.24% | 0.39524 | 41.64% | 39.23% | 40.40% | 1693 | 705 | 44.4 | 4.19 |
| lgb_ablation_basic_currency | 3046861 | 84 | 0.29538 | 40.98% | 33.98% | 37.15% | 0.35413 | 43.57% | 36.78% | 39.89% | 1517 | 661 | 48.1 | 4.13 |

Deliverables: `full_feature_generation_manifest.json`, `data_integrity_report.md`, `model_experiment_registry.json`, `baseline_comparison.md`/CSV, `figures/`, `threshold_analysis.md`, `feature_ablation_results.md`, `error_analysis.md`/JSON, `model_selection_report.md`, `independent_confirmation.md`, `reproduction_instructions.md`, `verification_evidence.json` and raw experiment/test logs.

Verification: 95 passing Go tests; 55 passing Python tests; Redis skips explicitly named in verification evidence; 29 protected hashes unchanged. Four release files remain manual-review-only, automated actions false. The working Go API/dashboard, models and saved threshold remain untouched. No review pilot, production deployment or GitHub push occurred.

Limitations: no compatible untouched confirmation window; synthetic generation/scenario artifacts remain possible; logistic saga hit its iteration cap; receiving-side features assume completed-ledger availability; most evaluation endpoints also occur in training; daily quotas are retrospective and distorted by sparse high-prevalence days; no encoded Phase4 model is integrated with production inference. These results improve development evidence, not production readiness.
