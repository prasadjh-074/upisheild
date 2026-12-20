# Transaction model comparison

All policies see 2,132,926 identical chronological transactions with 2,470 positives across 73 UTC dates. A shared cap of 100/day fixes the maximum workload. Actual alert volume varies by policy. AP scores the complete ranking before a cutoff. Precision, recall and F1 refer to alert decisions.

| Model | Dataset | Precision | Recall | F1 | AP | FP/day | Card recall | Cheque recall | Validation |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| XGBoost with history | SAML-D v2 | 96.09% | 89.64% | 92.75% | 94.02% | 1.23 | 90.88% | 87.80% | Retrospective |
| Format-specific LightGBM | SAML-D v2 | 94.84% | 89.31% | 91.99% | 92.33% | 1.64 | 84.31% | 83.74% | Retrospective |
| History plus payment format LightGBM | SAML-D v2 | 83.24% | 82.47% | 82.86% | 88.95% | 5.62 | 87.96% | 82.52% | Retrospective |
| History and motifs LightGBM | SAML-D v2 | 83.22% | 76.68% | 79.81% | 86.26% | 5.23 | 81.02% | 73.17% | Retrospective |
| LightGBM with personal history | SAML-D v2 | 83.22% | 76.68% | 79.81% | 86.26% | 5.23 | 81.02% | 73.17% | Retrospective |
| Logistic regression with history | SAML-D v2 | 88.93% | 69.60% | 78.08% | 78.82% | 2.93 | 85.40% | 80.89% | Retrospective |
| Dec 12 amount LightGBM | SAML-D v2 | 17.04% | 14.29% | 15.55% | 5.79% | 23.53 | 12.04% | 10.16% | Retrospective |
| Graph and amount LightGBM | SAML-D v2 | 17.62% | 13.81% | 15.48% | 6.97% | 21.84 | 10.58% | 10.57% | Retrospective |
| Graph LightGBM | SAML-D v2 | 3.97% | 9.88% | 5.66% | 0.92% | 80.88 | 14.23% | 14.23% | Retrospective |
| IBM with SAML-D cutoff | SAML-D v2 | 0.21% | 0.61% | 0.31% | 0.30% | 99.79 | 1.09% | 0.81% | Retrospective |
| Isolation Forest | SAML-D v2 | 0.19% | 0.57% | 0.29% | 0.21% | 99.81 | 0.36% | 0.00% | Retrospective |
| 24-hour volume | SAML-D v2 | 0.08% | 0.24% | 0.12% | 0.09% | 99.92 | 0.00% | 0.41% | Retrospective |
| Frozen IBM LightGBM | SAML-D v2 | 0.00% | 0.00% | 0.00% | 0.30% | 36.04 | 0.00% | 0.00% | Retrospective |
| Graph rules | SAML-D v2 | — | 0.00% | 0.00% | 0.11% | 0.00 | 0.00% | 0.00% | Retrospective |

The highest retrospective F1 is 92.75% for **XGBoost with history**. The prespecified challenger versus matched refit changes precision by +65.59 pp, recall by +62.87 pp, AP by +79.29 pp and false alerts by -1,212. Its higher or lower rank under another operating policy does not change the registered comparison.

The training set retains every positive and selects at most 300,000 negatives only in training. Sample weights preserve class proportions for loss weighting before the explicit square-root positive cost. LightGBM and XGBoost stop on early data. Logistic regression learns its imputation and scaling in training. Isolation Forest uses an unlabelled random training draw. The supervised and anomaly blend was gated on earlier AP, more capped positives and no extra false positives. The blend did not qualify on validation. [All metrics](metrics.csv) · [Precision-recall curves](figures/precision_recall.png)
