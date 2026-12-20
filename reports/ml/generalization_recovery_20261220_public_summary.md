# UPIShield ML research update · December 20, 2026

## Scope

This is an aggregate summary of retrospective development analysis on the previously examined synthetic SAML-D v2 ledger. It is not independent or real-world confirmation. The scored comparison used 2,132,926 transactions, 2,470 positive transaction labels, and 73 UTC dates. A common first-eligible queue policy allowed at most 100 alerts per UTC day. The maximum was not reached on every day, so the cap is not the observed daily alert count.

## Results at the shared queue policy

| Research method | Alerts | True positives | False alerts | Precision | Recall | F1 | Average precision | Credit-card recall | Cheque recall | Mean alerts/day |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Matched graph and same-currency amount LightGBM | 1,935 | 341 | 1,594 | 17.62% | 13.81% | 15.48% | 0.0697 | 10.58% | 10.57% | 26.51 |
| LightGBM with personal history | 2,276 | 1,894 | 382 | 83.22% | 76.68% | 79.81% | 0.8626 | 81.02% | 73.17% | 31.18 |
| XGBoost with history | 2,304 | 2,214 | 90 | 96.09% | 89.64% | 92.75% | 0.9402 | 90.88% | 87.80% | 31.56 |

The registered primary comparison was the personal-history LightGBM against the matched graph-and-amount refit. The retrospective comparison reported 1,553 more true positives and 1,212 fewer false alerts for the personal-history method. The XGBoost result is an additional retrospective comparison. It did not have a prespecified promotion test.

## Interpretation and limits

- The complete SAML-D v2 history was previously examined, and the new results remain retrospective development evidence.
- The dataset is synthetic. Scenario, payment-format, and generator-specific shortcuts remain possible. Customer and scenario-instance linkage is insufficient to establish robust unseen-customer or unseen-scenario performance.
- Independent validation of the new models is unavailable. Account-level early-warning performance is also unmeasured because trustworthy first-flag timing and mature follow-up are unavailable.
- Do not infer real-world expected precision from these results.
- Keep the existing application model and threshold unchanged. Research candidates are not deployed. UPIShield remains manual-review-only with automated actions disabled.

## Source

The figures are summarized from `reports/ml/generalization_recovery_20261220/decision.json`, `format_metrics.csv`, `model_comparison.md`, and `final_recommendation.md`. Private model weights, row-level scores, account identifiers, and feature tables are not included in this public summary.
