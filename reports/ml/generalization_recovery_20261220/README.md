# UPIShield’s main research model

XGBoost with account-history features is the model featured in UPIShield’s research results. The current application uses its existing manual-review-only pipeline.

## Offline SAML-D benchmark

The comparison used 2,132,926 previously examined SAML-D v2 transactions with 2,470 labelled positives across 73 UTC dates. Each policy admitted its first threshold-eligible alerts in event-time order, up to 100 per UTC day. Comparison outcomes were joined after scores and queue decisions were sealed for this run. This retrospective benchmark uses synthetic data from a single source.

| Model | Precision | Recall | F1 | Average precision | True positives | False alerts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| XGBoost with account history | 96.09% | 89.64% | 92.75% | 94.02% | 2,214 | 90 |
| LightGBM with account history | 83.22% | 76.68% | 79.81% | 86.26% | 1,894 | 382 |
| December 12 amount LightGBM baseline | 17.04% | 14.29% | 15.55% | 5.79% | 353 | 1,718 |

Average precision evaluates the full score ranking. Precision, recall and F1 in the table use the capped review queue.

XGBoost caught **249 of 274 labelled credit-card payments (90.88%)** and **216 of 246 labelled cheque payments (87.80%)**. The respective false-alert counts were 9 and 7.

## What changed

The history features compare activity over the last 24 hours with the preceding 28 days. They use information from earlier transactions, including account activity, repeat counterparties and same-currency amounts. In the matched LightGBM comparison, adding history raised precision from 17.62% to 83.22% and recall from 13.81% to 76.68%. XGBoost led the 14-method retrospective comparison.

## Decision and limitations

Keep the existing application pipeline in manual-review-only mode. The next validation would test the frozen XGBoost model and baseline on a fresh, compatible labelled dataset. The comparison contained zero positives with both endpoints unseen, so that cohort could not establish new-account recall. Account-level early warning is unmeasured and requires a trustworthy first flag and outcome follow-up.

[Full model comparison](model_comparison.md) · [Aggregate metrics](metrics.csv) · [By payment method](format_metrics.csv) · [Payment recall chart](figures/payment_recall.png) · [Precision-recall curves](figures/precision_recall.png)
