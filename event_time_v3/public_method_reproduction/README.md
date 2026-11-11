# Public IBM AML method reproduction

This is an isolated development comparison inspired by public work on the Kaggle IBM Transactions for Anti Money Laundering HI-Small data. It uses the existing event-time-v3 feature table and split. It did not change the saved model, threshold, alerts, or release status.

## Public method reviewed

The public [IBM AML HI-Small dataset](https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml) has an independently authored [public notebook and repository](https://github.com/alexapostol095/ibm_aml_project). Its README reports XGBoost average precision of 0.272, Random Forest 0.101, and Logistic Regression 0.038. It describes account-to-entity resolution, account and entity graph aggregates, currency-normalized amount features, temporal splitting, and keeping every positive while sampling 20 negatives per positive. Its README also warns that the synthetic labels and generator signals can inflate benchmark performance.

Those headline scores are not a fair direct comparison to UPIShield: that public experiment includes entity and currency data unavailable in the local event-time-v3 table, and its split/evaluation setup differs. The repository is an individual public project using the Kaggle data, not an official Kaggle competition leaderboard.

## Local reproduction

The experiment applied the transferable class-sampling and model-comparison ideas to the existing 12 causal event-time-v3 features. It compared LightGBM, Random Forest, and Logistic Regression. Each fit retained every positive and sampled 20 negatives per positive, using a fixed random seed. Model family selection used an internal chronological split of the training partition. Metrics were then calculated on validation at natural prevalence and by top transaction scores per UTC day.

The validation interval contains 1,015,920 rows across three UTC days, with 1,083 positives (0.1066%). Validation had already been examined in prior project work, so these are development diagnostics rather than fresh confirmation. **The test partition was not loaded.**

| Model | Validation AP | ROC-AUC | Precision at 50/day | Recall at 50/day | Precision at 250/day | Recall at 250/day | Precision at 1,000/day | Recall at 1,000/day | Precision at 5,000/day | Recall at 5,000/day |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Saved event-time-v3 baseline | 0.02228 | 0.88037 | 13.33% | 1.85% | 6.67% | 4.62% | 3.77% | 10.43% | 1.83% | 25.39% |
| LightGBM, 20:1 sampled | 0.01612 | 0.88689 | 6.00% | 0.83% | 6.13% | 4.25% | 3.77% | 10.43% | 2.03% | 28.16% |
| Random Forest, 20:1 sampled | 0.01700 | 0.88595 | 11.33% | 1.57% | 4.93% | 3.42% | 3.53% | 9.79% | 1.69% | 23.45% |
| Logistic Regression, 20:1 sampled | 0.00134 | 0.53881 | 0.00% | 0.00% | 0.00% | 0.00% | 0.10% | 0.28% | 0.09% | 1.20% |

Random Forest won the **internal training-only selection slice** by a small margin over sampled LightGBM (AP 0.01694 vs 0.01643), but it did not beat the saved baseline on the examined validation interval. The 20:1 sampling change therefore did not improve overall ranking quality in this feature setup. LightGBM sampled at 20:1 recovers slightly more positives at 5,000 reviews/day but with lower AP and lower precision at the smaller capacities. This does not justify replacing the current scorer.

## What could not be reproduced

- `HI-Small_accounts.csv` is not present locally, and Kaggle credentials are not configured. Account-to-entity resolution and entity-level aggregates were not reproduced.
- Event-time-v3 does not retain currency. Currency-aware amount normalization was not reproduced.
- XGBoost is not installed in the project environment. LightGBM was used as the available boosted-tree comparison; the public notebook's Random Forest and Logistic Regression families were also evaluated.
- The tested public notebook's aggregate construction is not copied into event-time features because any full-window aggregate used for earlier transaction rows could reveal future activity. This experiment preserves the project’s existing causal feature table.

## Reproduction and artifacts

From the project root:

```bash
venv/bin/python ml/reproduce_public_aml_methods.py
```

The script refuses to overwrite `comparison_full.json`. It reads only event-time-v3 rows through the validation boundary, uses an internal chronological split to select a model family, reports validation as previously examined development evidence, and never reads test rows. The complete metrics, split ranges, parameters, hashes, and limitations are in [`comparison_full.json`](comparison_full.json). The reproducible script is [`reproduce_public_aml_methods.py`](../../../ml/reproduce_public_aml_methods.py).

The current saved v3 model, threshold, feature file, alert file, release status, and source CSV hashes were checked after the run and remain unchanged. Release status remains `manual_review_only`; no model or threshold was promoted.
