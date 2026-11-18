# Measured imbalance comparisons

| Model | Training strategy | Training rows | Training positives | Training prevalence | Validation AP |
| --- | --- | --- | --- | --- | --- |
| logreg_weighted_under100 | under100 | 231997 | 2297 | 0.99% | 0.151754 |
| rf_balanced_under100 | under100 | 231997 | 2297 | 0.99% | 0.250617 |
| xgb_original | original | 3046861 | 2297 | 0.08% | 0.437739 |
| xgb_weight10 | original | 3046861 | 2297 | 0.08% | 0.406599 |
| lgb_original | original | 3046861 | 2297 | 0.08% | 0.465966 |
| lgb_weight10 | original | 3046861 | 2297 | 0.08% | 0.431381 |
| lgb_under100 | under100 | 231997 | 2297 | 0.99% | 0.420126 |
| logistic_sgd_original | original | 3046861 | 2297 | 0.08% | 0.205492 |
| logistic_sgd_weighted_original | original | 3046861 | 2297 | 0.08% | 0.015774 |
| lgb_ablation_basic | original | 3046861 | 2297 | 0.08% | 0.050037 |
| lgb_ablation_basic_temporal | original | 3046861 | 2297 | 0.08% | 0.208734 |
| lgb_ablation_basic_graph | original | 3046861 | 2297 | 0.08% | 0.309938 |
| lgb_ablation_basic_currency | original | 3046861 | 2297 | 0.08% | 0.295383 |

Original train population: 3,046,861 rows, 2,297 positives. Controlled 100:1 undersampling keeps every positive and randomly samples only training negatives with seed 42: 231,997 rows. Saga/RF additionally use balanced class weights. Full-population SGD compares unweighted and balanced objectives. XGBoost/LightGBM compare positive weights 1 and 10; LightGBM also compares controlled undersampling. Validation/test distributions are unchanged. Sampling and weights alter score calibration, so outputs are uncalibrated risk scores and thresholds are selected on original validation prevalence. No SMOTE was used.
