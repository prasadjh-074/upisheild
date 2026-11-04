# Source-order score drift and walk-forward threshold report

Generated: 2026-11-02T16:18:18.998479+00:00

This analysis reads the existing feature file in its original row order. It does not sort or rewrite features, retrain the model, or change the saved threshold. Blocks are contiguous source-order windows; they are not event-time-sorted windows.

## Inputs and hashes

- Feature file: `ml_features.csv`; rows: 5,078,345; bytes: 405,088,968
- Feature SHA-256: `e7468079940e1b1e1b1e14b1bf3a2ee5143d219da6a78fdaa726bd61191d97d0`
- Model: `lgbm_model.txt`; format `v4`; LightGBM 4.7.0; SHA-256 `d0e057fd13acd802d5c1f2dd9f6bb22ae86c9886f992e00e098b6689b7399084`
- Current threshold: `0.3778567393053992`; threshold-file SHA-256 `cf09116e46c8de159d4861ef2493c5018d131727df19ea4c4780b4b94b29fd2f`
- Model input columns are the 12 declared numeric features; timestamp and label are not model inputs.

## Source-order split and current operating point

The existing source-order split is train `[0, 3,047,007)`, validation `[3,047,007, 4,062,676)`, and final test `[4,062,676, 5,078,345)` (all ranges are zero-based and end-exclusive).

| Window | Rows | Positive prevalence | Average predicted score | Average precision | Precision at saved threshold | Recall | Alerts | Precision 95% Wilson CI | TP / FP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| validation `[3,047,007, 4,062,676)` | 1,015,669 | 0.10% | 0.000830 | 26.68% | 90.07% | 12.82% | 151 | [84.26%, 93.89%] | 136 / 15 |
| test `[4,062,676, 5,078,345)` | 1,015,669 | 0.12% | 0.001068 | 19.41% | 67.31% | 11.19% | 208 | [60.67%, 73.32%] | 140 / 68 |

The validation-to-test precision drop is accompanied by the following selected-threshold counts: validation 136 TP / 15 FP; test 140 TP / 68 FP. Compare the prevalence, mean score, and average precision columns to distinguish class-rate change from score-ranking change.

## Contiguous source-order blocks

Average precision is sklearn average precision (area under the stepwise precision-recall curve). Precision intervals use the 95% Wilson score interval over alerts.

| Block | Source-row positions | Rows | Positive prevalence | Average predicted score | Average precision | Precision at threshold | Recall | Alerts | Precision 95% Wilson CI |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | `[0, 507,834)` | 507,834 | 0.04% | 0.000500 | 12.39% | 69.23% | 4.59% | 13 | [42.37%, 87.32%] |
| 2 | `[507,834, 1,015,669)` | 507,835 | 0.08% | 0.000946 | 19.63% | 87.80% | 9.28% | 41 | [74.46%, 94.68%] |
| 3 | `[1,015,669, 1,523,503)` | 507,834 | 0.07% | 0.000999 | 16.49% | 58.93% | 9.68% | 56 | [45.88%, 70.83%] |
| 4 | `[1,523,503, 2,031,338)` | 507,835 | 0.12% | 0.001156 | 21.67% | 68.93% | 11.32% | 103 | [59.45%, 77.05%] |
| 5 | `[2,031,338, 2,539,172)` | 507,834 | 0.16% | 0.001132 | 32.12% | 89.72% | 12.17% | 107 | [82.52%, 94.16%] |
| 6 | `[2,539,172, 3,047,007)` | 507,835 | 0.10% | 0.000866 | 28.74% | 93.55% | 11.07% | 62 | [84.55%, 97.46%] |
| 7 | `[3,047,007, 3,554,841)` | 507,834 | 0.11% | 0.000845 | 29.68% | 94.05% | 13.93% | 84 | [86.81%, 97.43%] |
| 8 | `[3,554,841, 4,062,676)` | 507,835 | 0.10% | 0.000814 | 23.35% | 85.07% | 11.54% | 67 | [74.66%, 91.69%] |
| 9 | `[4,062,676, 4,570,510)` | 507,834 | 0.09% | 0.001001 | 18.24% | 66.23% | 10.67% | 77 | [55.12%, 75.80%] |
| 10 | `[4,570,510, 5,078,345)` | 507,835 | 0.15% | 0.001135 | 20.33% | 67.94% | 11.51% | 131 | [59.53%, 75.32%] |

## Walk-forward threshold study

Each candidate is the lowest threshold achieving at least 90% precision on its selection window, which maximizes recall on that earlier window. Final-test labels are excluded from every selection window. A later window is considered credible only when it has at least 25 alerts, point precision at least 90%, and a Wilson 95% lower bound at least 90%; the combined later window must also meet those conditions.

| Candidate | Selection rows | Selected threshold | Selection precision / recall / alerts | Evaluation window | Evaluation rows | Precision | Recall | Alerts | Precision 95% Wilson CI | Credible window? |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---|
| calibrate block 7, evaluate later blocks | `[3,047,007, 3,554,841)` | 0.286767014151 | 90.29% / 16.40% / 103 | block 8 | `[3,554,841, 4,062,676)` | 78.57% | 13.36% | 84 | [68.65%, 85.99%] | No |
| calibrate block 7, evaluate later blocks | `[3,047,007, 3,554,841)` | 0.286767014151 | 90.29% / 16.40% / 103 | block 9 | `[4,062,676, 4,570,510)` | 53.10% | 12.55% | 113 | [43.95%, 62.04%] | No |
| calibrate block 7, evaluate later blocks | `[3,047,007, 3,554,841)` | 0.286767014151 | 90.29% / 16.40% / 103 | block 10 | `[4,570,510, 5,078,345)` | 56.02% | 13.84% | 191 | [48.93%, 62.87%] | No |
| calibrate block 7, evaluate later blocks combined later | `[3,047,007, 3,554,841)` | 0.286767014151 | 90.29% / 16.40% / 103 | combined later | `[3,554,841, 5,078,345)` | 60.05% | 13.35% | 388 | [55.10%, 64.80%] | No |
| calibrate validation blocks 7–8, evaluate final test | `[3,047,007, 4,062,676)` | 0.377856739305 | 90.07% / 12.82% / 151 | block 9 | `[4,062,676, 4,570,510)` | 66.23% | 10.67% | 77 | [55.12%, 75.80%] | No |
| calibrate validation blocks 7–8, evaluate final test | `[3,047,007, 4,062,676)` | 0.377856739305 | 90.07% / 12.82% / 151 | block 10 | `[4,570,510, 5,078,345)` | 67.94% | 11.51% | 131 | [59.53%, 75.32%] | No |
| calibrate validation blocks 7–8, evaluate final test combined later | `[3,047,007, 4,062,676)` | 0.377856739305 | 90.07% / 12.82% / 151 | combined later | `[4,062,676, 5,078,345)` | 67.31% | 11.19% | 208 | [60.67%, 73.32%] | No |

## Assessment

No threshold policy selected from prior source-row windows credibly maintained at least 90% precision across all later windows while retaining the defined alert volume. Under the stated criterion, the model cannot meet the operating requirement with the available history.

No oracle threshold was selected from final-test labels. The final test partition appears only as an evaluation window for thresholds selected on rows ending before the final test begins.

These findings describe ingestion-order scoring of the existing feature sequence. They do not establish behavior under strict event-time ordering.
