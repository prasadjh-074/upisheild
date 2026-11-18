# UPIShield Exploratory Data Analysis

**Analysis date:** 2026-11-11 (UTC)  
**Scope:** Read-only investigation of the existing transaction benchmark, event-time mapping, and saved event-time v1 features. No model was trained, no training or application code was edited, and no dataset/model/threshold/release artifact was changed. The analysis script and generated artifacts are confined to `reports/ml/`.

## 1. Executive summary

- The cleaned benchmark contains **5,078,345 transactions**, with **5,073,168 legitimate** and **5,177 laundering-labeled** rows. Positive prevalence is **0.1019%** (about **1 positive per 980 legitimate rows**).
- Labels are extremely imbalanced and increase over the chronological partitions: **0.0754%** train, **0.1066%** validation, **0.1769%** test. A further sparse late-period segment has 655 positives in 1,108 rows (59.1%); treat this as a possible benchmark regime boundary, not evidence of a stable real-world pattern.
- The source table has rich transaction fields (bank/account endpoints, two currency fields, received/paid amounts, payment format, timestamp), while the current v1 model uses twelve numeric features and discards those raw categorical fields.
- V1’s saved held-out result at threshold **0.776283** is **6.54% precision, 0.56% recall, 3.27% average precision, and 153 candidates** (10 true positives; Wilson precision 95% CI 3.59–11.61%). Average precision is above the test prevalence baseline (18.5× the prevalence baseline), indicating some ranking signal; at the saved threshold, however, recall is only 0.56%. This is context from the existing evaluation, **not a result of this EDA or feature selection**.
- **Feature-window naming discrepancy:** the v1 columns include names such as `Sender_InAmt24h`, but the saved run manifest records `graph_window_seconds = 604,800` (7 days). Treat these v1 features as **seven-day-window features for this run**, not 24-hour features. Confirm semantics from the run configuration before interpreting them or feeding them into a future model.
- Current release remains **`manual_review_only`**, with automated actions allowed = **false**.

## 2. Dataset and integrity

### Sources and dimensions

The original benchmark file is `HI-Small_Trans.csv` (11 data columns; the raw CSV contains a duplicate `Account` header, so this analysis reads it by column position and assigns explicit names). The project’s cleaned representation `HI-Small_Clean.csv` has five columns: `timestamp, from_id, to_id, amount, is_laundering`. The event-time mapping columns are `EventTimePosition, SourceRowPosition, Timestamp, FromID, ToID, Amount, Is_Laundering`; the v1 feature table contains `Timestamp`, the twelve named predictors in the next table, and `Is_Laundering`. Parsed logical types are epoch seconds/int64, integer account IDs, numeric amounts/features, and binary label. The mapping has 5,078,345 unique event positions and source positions, 15,018 unique timestamps, 496,999 sender IDs, 420,640 receiver IDs, 923,873 amount values, and 2 label values. `Is_Laundering` is an evaluation target, not a predictor.

| Raw column | Logical type | Unique values | Missing |
| --- | --- | --- | --- |
| Timestamp | timestamp string | 15,018 | 0 |
| From Bank | identifier/categorical string | 30,528 | 0 |
| From Account | identifier/categorical string | 496,995 | 0 |
| To Bank | identifier/categorical string | 15,850 | 0 |
| To Account | identifier/categorical string | 420,636 | 0 |
| Amount Received | numeric amount | 915,161 | 0 |
| Receiving Currency | categorical string | 15 | 0 |
| Amount Paid | numeric amount | 923,873 | 0 |
| Payment Currency | categorical string | 15 | 0 |
| Payment Format | categorical string | 7 | 0 |
| Is Laundering | binary target | 2 | 0 |

Banks/accounts are identifiers, not numeric magnitudes. The cleaned `from_id` / `to_id` values are arbitrary integer encodings for `(bank, account)` pairs assigned in first-seen order; their numeric order has no behavioral meaning.

### Quality checks

- Raw rows: **5,078,345**; clean rows: **5,078,345**; ordered mapping rows: **5,078,345**; feature rows: **5,078,345**.
- Exact duplicate rows: raw **9**, clean **12**. Duplicate candidates were hash-grouped and byte-compared.
- Missing/blank raw fields: **0** across all raw fields. Feature-table missing numeric values: **0**.
- Raw-to-clean alignment mismatches: timestamps **0**, amount paid **0**, labels **0**.
- Source-row positions form a complete unique permutation. Event-time features match mapping timestamps and labels row-for-row; `TxAmount` matches mapped transaction amounts within float32 serialization tolerance.
- Timestamp range: **2022-09-01T00:00:00+00:00** through **2022-09-18T16:18:00+00:00**. Raw source order has **2,418,736 adjacent timestamp inversions**; the event-time mapping is sorted by timestamp with source-row tie-break. Same-timestamp isolation is documented in the manifest.
- Raw numeric amounts are expressed in multiple currencies. Pooled amounts across currencies are **not economically comparable** without FX conversion; USD-only results are separately shown below. Among 5,006,175 rows where received and paid currency match, received and paid amounts differ by more than 0.01 in **0** rows (maximum observed absolute difference 0.00).

### Column types, cardinality, and constants

The raw timestamp is a minute-resolution string, four bank/account fields are identifiers, received and paid amounts are numeric, currency/payment-format fields are categorical, and the target is binary. In the v1 feature table, all twelve model inputs are numeric. No non-target v1 feature has a modal value share at or above 99.9% (the near-constant threshold used here), although all feature distributions are highly skewed and several have structural zeros. The target itself is intentionally near-constant because positives are only 0.102%.

## 3. Class distribution

| Class | Rows | Share |
| --- | ---: | ---: |
| Legitimate | 5,073,168 | 99.8981% |
| Laundering-labeled | 5,177 | 0.1019% |

The class ratio is **979.9:1 legitimate to laundering**. Always compare precision with prevalence and report precision/recall or PR-AUC; accuracy alone would look excellent for a classifier that predicts every row legitimate.

![Class distribution](eda_figures/01_class_distribution.png)

### Chronological split distribution

| Partition | Event-time positions | Rows | Positive | Negative | Prevalence | Start UTC | End UTC |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Train | [0, 3,046,861) | 3,046,861 | 2,297 | 3,044,564 | 0.0754% | 2022-09-01T00:00:00+00:00 | 2022-09-06T13:35:00+00:00 |
| Validation | [3,046,861, 4,062,781) | 1,015,920 | 1,083 | 1,014,837 | 0.1066% | 2022-09-06T13:36:00+00:00 | 2022-09-08T16:12:00+00:00 |
| Test | [4,062,781, 5,078,345) | 1,015,564 | 1,797 | 1,013,767 | 0.1769% | 2022-09-08T16:13:00+00:00 | 2022-09-18T16:18:00+00:00 |

The partition-level rate rises, and the full timeline contains a sharp sparse tail regime (quantified below). This can affect threshold transportability; it does not by itself identify the cause of poor scoring.

## 4. Numerical feature analysis

### Saved v1 model features (full-sample descriptive summaries)

The following table profiles the stored feature values only. It is descriptive, not feature selection. `Sender_HoldMins=999999` is a sentinel in this dataset and should not be interpreted as a real duration; class comparisons for holding time exclude that sentinel and report its prevalence separately in the JSON summary.

| Feature | Unique | Mean | Median | SD | Min | Q1 | Q3 | Max | Skew | IQR outliers | Modal share |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TxAmount | 887,747 | 4,509,273.4 | 1,414.54 | 869,772,842.0 | 0 | 184.4800 | 12,297.84 | 1.05e+12 | 858.7473 | 17.36% | 0.47% |
| Sender_InAmt24h | 905,922 | 38,727,521.3 | 56,990.79 | 3.41e+09 | 0 | 762.6100 | 466,881.3 | 1.49e+12 | 258.8776 | 18.00% | 16.60% |
| Sender_OutAmt24h | 3,449,647 | 2.67e+09 | 162,211.9 | 1.67e+10 | 0 | 6,590.46 | 3,020,473.5 | 1.51e+12 | 13.5407 | 19.94% | 11.13% |
| Sender_InDeg | 529 | 28.3846 | 7.0000 | 92.3506 | 0 | 1.0000 | 15.0000 | 554.0000 | 4.7961 | 7.45% | 16.50% |
| Sender_OutDeg | 34,432 | 3,709.99 | 15.0000 | 16,809.28 | 0 | 4.0000 | 37.0000 | 120,038.0 | 5.2539 | 10.87% | 11.05% |
| Sender_PassRatio | 510,311 | 3.84e+12 | 1.0450 | 1.08e+15 | 0 | 0.038 | 13.9000 | 7.05e+17 | 408.3450 | 20.02% | 18.76% |
| Sender_HoldMins | 10,082 | 166,386.7 | 954.0000 | 370,624.9 | 1.0000 | 319.0000 | 5,340.00 | 999,999.0 | 1.8045 | 16.50% | 16.50% |
| Receiver_InAmt24h | 3,688,949 | 62,342,773.1 | 65,311.11 | 4.91e+09 | 0 | 5,181.43 | 571,531.8 | 1.46e+12 | 185.6485 | 17.41% | 8.96% |
| Receiver_OutAmt24h | 951,051 | 63,748,324.2 | 14,855.83 | 3.58e+09 | 0 | 0.13 | 276,859.0 | 1.51e+12 | 204.3505 | 17.64% | 24.83% |
| Receiver_InDeg | 527 | 11.4445 | 10.0000 | 11.5769 | 0 | 4.0000 | 17.0000 | 553.0000 | 14.6650 | 1.51% | 8.88% |
| Receiver_OutDeg | 2,662 | 30.7669 | 2.0000 | 1,368.15 | 0 | 1.0000 | 9.0000 | 115,897.0 | 72.0817 | 10.66% | 24.64% |
| Rule_Hit | 2 | 0.369385 | 0 | 0.482638 | 0 | 0 | 1.0000 | 1.0000 | 0.541253 | 0.00% | 63.06% |

Means and skew can be dominated by a small tail; medians/quantiles are more representative. In particular, graph amounts and degrees are heavy-tailed, and ratio features may have boundary effects. Inspect the sentinel and zeros before using scaling or transformations.

### Development-only class comparison

All class-conditioned feature comparisons below use **train + validation only** (event-time positions `[0, 4,062,781)`). No held-out test labels were used to select or recommend features. Values for nonnegative amounts/degrees are compared by medians and IQR; a small Pearson correlation with the binary target is expected under extreme imbalance and does not establish usefulness.

| Feature | Legit median | Launder median | Legit Q1 | Legit Q3 | Launder Q1 | Launder Q3 | Pearson r with label |
| --- | --- | --- | --- | --- | --- | --- | --- |
| TxAmount | 1,455.82 | 7,528.17 | 179.1800 | 12,988.66 | 2,267.14 | 18,282.72 | 0.0016 |
| Sender_InAmt24h | 77,271.24 | 125,500.7 | 1,060.01 | 591,636.3 | 12,203.16 | 1,029,870.4 | -0.0002 |
| Sender_OutAmt24h | 169,411.5 | 300,509.6 | 5,230.26 | 2,946,469.8 | 10,572.21 | 9,856,534.0 | 0.0029 |
| Sender_InDeg | 6.0000 | 7.0000 | 1.0000 | 13.0000 | 2.0000 | 16.0000 | 0.0045 |
| Sender_OutDeg | 13.0000 | 5.0000 | 3.0000 | 32.0000 | 1.0000 | 22.0000 | 0.0041 |
| Sender_PassRatio | 1.0170 | 1.0000 | 0.05 | 9.9970 | 0.37425 | 10.0030 | -0.0000 |
| Sender_HoldMins | 721.0000 | 996.0000 | 252.0000 | 1,831.00 | 314.0000 | 3,288.00 | -0.0079 |
| Receiver_InAmt24h | 76,794.23 | 50,876.93 | 4,698.03 | 625,687.9 | 5,618.89 | 397,536.4 | -0.0002 |
| Receiver_OutAmt24h | 25,478.28 | 23,131.64 | 18.0100 | 349,708.1 | 814.5000 | 357,258.9 | -0.0002 |
| Receiver_InDeg | 8.0000 | 6.0000 | 3.0000 | 15.0000 | 2.0000 | 13.0000 | -0.0029 |
| Receiver_OutDeg | 2.0000 | 2.0000 | 1.0000 | 7.0000 | 1.0000 | 8.0000 | -0.0003 |
| Rule_Hit | 0 | 0 | 0 | 1.0000 | 0 | 1.0000 | -0.0006 |

Pooled raw amounts span multiple currencies and are shown only as nominal descriptive summaries. The USD rows are currency-comparable; outlier rate uses the 1.5×IQR rule and should be interpreted cautiously for heavy-tailed amounts.

| Amount summary | Rows | Mean | Median | SD | Min | Q1 | Q3 | Max | Skew | IQR outliers |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Amount Received (pooled nominal units; currencies mixed) | 5,078,345 | 5,988,726.1 | 1,411.01 | 1.04e+09 | 1e-06 | 183.3700 | 12,346.27 | 1.05e+12 | 649.3385 | 17.41% |
| Amount Paid (pooled nominal units; currencies mixed) | 5,078,345 | 4,509,273.4 | 1,414.54 | 869,772,830.9 | 1e-06 | 184.4800 | 12,297.84 | 1.05e+12 | 858.7473 | 17.36% |
| Amount Received in USD (all rows; descriptive) | 1,879,341 | 313,640.2 | 884.0400 | 17,454,909.5 | 0.01 | 157.9500 | 5,147.06 | 1.66e+10 | 560.5054 | 16.81% |
| Amount Paid in USD (all rows; descriptive) | 1,895,172 | 367,153.8 | 904.1300 | 21,249,581.7 | 0.01 | 160.4700 | 5,305.33 | 1.66e+10 | 408.7892 | 16.83% |

USD-only transaction amount comparison, development rows only (same numeric summary fields are also available in `eda_summary.json`):

| Amount field | Class | Rows | Mean | Median | SD | Min | Q1 | Q3 | Max | Skew | IQR outliers |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Received USD | Legitimate | 1,501,703 | 334,511.7 | 917.7500 | 19,183,318.2 | 0.01 | 153.4700 | 5,510.39 | 1.66e+10 | 526.7079 | 16.88% |
| Received USD | Laundering | 1,240 | 813,446.8 | 5,005.73 | 10,148,129.7 | 2.6000 | 1,867.84 | 13,113.89 | 275,426,029.9 | 20.5173 | 4.44% |
| Paid USD | Legitimate | 1,514,199 | 386,138.2 | 938.5600 | 22,437,616.0 | 0.01 | 155.8700 | 5,682.63 | 1.66e+10 | 402.4453 | 16.89% |
| Paid USD | Laundering | 1,240 | 813,446.8 | 5,005.73 | 10,148,129.7 | 2.6000 | 1,867.84 | 13,113.89 | 275,426,029.9 | 20.5173 | 4.44% |

![USD amount distributions](eda_figures/02_usd_amount_distribution_dev.png)

![Feature boxplots](eda_figures/04_feature_boxplots_dev.png)

![All feature distributions](eda_figures/09_all_feature_distributions_dev.png)

The boxplots display sampled points, log1p scales for nonnegative values, and 5th–95th percentile whiskers. They are for visual comparison, not significance testing.

## 5. Correlation and feature relationships

![Feature correlation heatmap](eda_figures/03_feature_correlation_dev.png)

Top linear feature/label associations on train + validation:

| Feature | Pearson r with Is_Laundering |
| --- | --- |
| Sender_HoldMins | -0.00790 |
| Sender_InDeg | 0.00446 |
| Sender_OutDeg | 0.00408 |
| Sender_OutAmt24h | 0.00294 |
| Receiver_InDeg | -0.00288 |
| TxAmount | 0.00156 |
| Rule_Hit | -0.00064 |
| Receiver_OutDeg | -0.00034 |
| Receiver_OutAmt24h | -0.00025 |
| Sender_InAmt24h | -0.00024 |
| Receiver_InAmt24h | -0.00022 |
| Sender_PassRatio | -0.00005 |

Pairs with absolute feature-feature correlation at least 0.90: **Sender_InDeg–Sender_OutDeg (r=0.956)**. Correlation is descriptive: it can reflect common construction (for example, amounts and ratios derived from amounts), temporal/split effects, or redundant columns. It does not establish out-of-time predictive value. The positive class is so sparse that even useful nonlinear interactions can have small marginal correlations.

## 6. Transaction behavior and raw categories

### Categories

The raw source has 7 payment formats, 15 receiving currencies, 15 payment currencies, 30528 source-bank values, and 15850 destination-bank values. Top full-dataset category frequencies:

| Field | Value | Rows | Share |
| --- | --- | --- | --- |
| From Bank | 070 | 449,859 | 8.858% |
| From Bank | 012 | 71,177 | 1.402% |
| From Bank | 010 | 64,791 | 1.276% |
| From Bank | 001 | 62,211 | 1.225% |
| From Bank | 020 | 41,008 | 0.808% |
| From Bank | 003 | 38,413 | 0.756% |
| From Bank | 007 | 31,086 | 0.612% |
| From Bank | 0211 | 30,451 | 0.600% |
| To Bank | 012 | 34,732 | 0.684% |
| To Bank | 001 | 30,115 | 0.593% |
| To Bank | 010 | 29,926 | 0.589% |
| To Bank | 003 | 25,627 | 0.505% |
| To Bank | 007 | 23,029 | 0.453% |
| To Bank | 015 | 22,730 | 0.448% |
| To Bank | 020 | 22,048 | 0.434% |
| To Bank | 028 | 21,160 | 0.417% |
| Receiving Currency | US Dollar | 1,879,341 | 37.007% |
| Receiving Currency | Euro | 1,172,017 | 23.079% |
| Receiving Currency | Swiss Franc | 237,884 | 4.684% |
| Receiving Currency | Yuan | 206,551 | 4.067% |
| Receiving Currency | Shekel | 194,988 | 3.840% |
| Receiving Currency | Rupee | 192,065 | 3.782% |
| Receiving Currency | UK Pound | 181,255 | 3.569% |
| Receiving Currency | Ruble | 157,361 | 3.099% |
| Payment Currency | US Dollar | 1,895,172 | 37.319% |
| Payment Currency | Euro | 1,168,297 | 23.005% |
| Payment Currency | Swiss Franc | 234,860 | 4.625% |
| Payment Currency | Yuan | 213,752 | 4.209% |
| Payment Currency | Shekel | 192,184 | 3.784% |
| Payment Currency | Rupee | 190,202 | 3.745% |
| Payment Currency | UK Pound | 180,738 | 3.559% |
| Payment Currency | Yen | 155,209 | 3.056% |
| Payment Format | Cheque | 1,864,331 | 36.711% |
| Payment Format | Credit Card | 1,323,324 | 26.058% |
| Payment Format | ACH | 600,797 | 11.831% |
| Payment Format | Cash | 490,891 | 9.666% |
| Payment Format | Reinvestment | 481,056 | 9.473% |
| Payment Format | Wire | 171,855 | 3.384% |
| Payment Format | Bitcoin | 146,091 | 2.877% |

Development-only payment-format label rates (categories with at least 100 rows):

| Payment format | Rows | Positive rows | Positive rate |
| --- | --- | --- | --- |
| Cheque | 1,453,042 | 253 | 0.0174% |
| Credit Card | 1,031,867 | 168 | 0.0163% |
| Reinvestment | 481,056 | 0 | 0.0000% |
| ACH | 461,588 | 2,830 | 0.6131% |
| Cash | 382,311 | 86 | 0.0225% |
| Wire | 135,605 | 0 | 0.0000% |
| Bitcoin | 117,312 | 43 | 0.0367% |

![Payment format rates](eda_figures/07_payment_format_rates_dev.png)

Development-only label rates for the most frequent raw categories (bank fields show the five most frequent categories; currencies and payment format show all categories with at least 100 rows):

| Field | Category | Development rows | Positive rows | Positive rate |
| --- | --- | --- | --- | --- |
| Payment Format | Cheque | 1,453,042 | 253 | 0.0174% |
| Payment Format | Credit Card | 1,031,867 | 168 | 0.0163% |
| Payment Format | Reinvestment | 481,056 | 0 | 0.0000% |
| Payment Format | ACH | 461,588 | 2,830 | 0.6131% |
| Payment Format | Cash | 382,311 | 86 | 0.0225% |
| Payment Format | Wire | 135,605 | 0 | 0.0000% |
| Payment Format | Bitcoin | 117,312 | 43 | 0.0367% |
| Receiving Currency | US Dollar | 1,502,943 | 1,240 | 0.0825% |
| Receiving Currency | Euro | 937,932 | 895 | 0.0954% |
| Receiving Currency | Swiss Franc | 190,507 | 126 | 0.0661% |
| Receiving Currency | Yuan | 165,553 | 131 | 0.0791% |
| Receiving Currency | Shekel | 155,955 | 72 | 0.0462% |
| Receiving Currency | Rupee | 153,599 | 124 | 0.0807% |
| Receiving Currency | UK Pound | 144,912 | 95 | 0.0656% |
| Receiving Currency | Ruble | 125,655 | 93 | 0.0740% |
| Receiving Currency | Yen | 125,120 | 78 | 0.0623% |
| Receiving Currency | Bitcoin | 118,905 | 43 | 0.0362% |
| Receiving Currency | Canadian Dollar | 112,795 | 95 | 0.0842% |
| Receiving Currency | Australian Dollar | 110,853 | 81 | 0.0731% |
| Receiving Currency | Mexican Peso | 89,046 | 54 | 0.0606% |
| Receiving Currency | Saudi Riyal | 71,892 | 214 | 0.2977% |
| Receiving Currency | Brazil Real | 57,114 | 39 | 0.0683% |
| Payment Currency | US Dollar | 1,515,439 | 1,240 | 0.0818% |
| Payment Currency | Euro | 935,029 | 895 | 0.0957% |
| Payment Currency | Swiss Franc | 188,164 | 126 | 0.0670% |
| Payment Currency | Yuan | 171,249 | 131 | 0.0765% |
| Payment Currency | Shekel | 153,760 | 72 | 0.0468% |
| Payment Currency | Rupee | 152,101 | 124 | 0.0815% |
| Payment Currency | UK Pound | 144,462 | 95 | 0.0658% |
| Payment Currency | Yen | 124,238 | 78 | 0.0628% |
| Payment Currency | Ruble | 123,915 | 93 | 0.0751% |
| Payment Currency | Bitcoin | 117,293 | 43 | 0.0367% |
| Payment Currency | Canadian Dollar | 111,742 | 95 | 0.0850% |
| Payment Currency | Australian Dollar | 109,484 | 81 | 0.0740% |
| Payment Currency | Mexican Peso | 88,326 | 54 | 0.0611% |
| Payment Currency | Saudi Riyal | 71,136 | 214 | 0.3008% |
| Payment Currency | Brazil Real | 56,443 | 39 | 0.0691% |
| From Bank | 070 | 353,818 | 504 | 0.1424% |
| From Bank | 012 | 56,596 | 44 | 0.0777% |
| From Bank | 010 | 51,542 | 33 | 0.0640% |
| From Bank | 001 | 49,361 | 24 | 0.0486% |
| From Bank | 020 | 32,592 | 33 | 0.1013% |
| To Bank | 012 | 27,692 | 56 | 0.2022% |
| To Bank | 001 | 23,928 | 33 | 0.1379% |
| To Bank | 010 | 23,826 | 22 | 0.0923% |
| To Bank | 003 | 20,532 | 6 | 0.0292% |
| To Bank | 007 | 18,282 | 9 | 0.0492% |

The category rate table is exploratory, not evidence that a category causes laundering. Categories can be correlated with the generator/scenario or time period. Any future encoding must be fitted on training data only, with rare/unknown values handled explicitly.

### Observable behavior

Available columns support source/destination activity counts, time gaps, repeated directed pairs, amount patterns by currency, and graph motifs. There is no customer profile, device/IP, merchant, geolocation, balance, ownership, exchange-rate table, or confirmed independent case adjudication in these inputs. Therefore device sharing, real account ownership, absolute cross-currency value, and real-world intent cannot be inferred.

Full-data graph description: **515,088 distinct account nodes**, **1,015,736 distinct directed pairs**, **561,575 pairs repeated at least twice** (covering **4,624,184 transactions**), and **591,212 self-transfer rows (11.6418%)**. These are dataset descriptions, not supervised model results.

| Account activity | Active account count | Median events/account | 95th percentile | Maximum |
| --- | --- | --- | --- | --- |
| Outgoing transactions per active sender | 496,999 | 2.0000 | 46.0000 | 168,672.0 |
| Incoming transactions per active receiver | 420,640 | 4.0000 | 37.0000 | 1,084.00 |

The cleaned representation has 12 exact duplicate rows versus 9 exact duplicates in the original file. Because preprocessing drops currency/payment-format/received-amount fields, some distinct raw records may collapse to the same cleaned five-field record; the raw file should remain the audit source and rows should not be deduplicated without checking it.

Strictly prior behavior, train + validation only; events at the same timestamp are excluded from “prior”:

| Prior signal | Legitimate with ≥1 | Laundering with ≥1 | Legit with ≥3 | Laundering with ≥3 |
| --- | --- | --- | --- | --- |
| Prior outgoing in 1h | 50.598% | 20.059% | 14.995% | 15.414% |
| Prior outgoing in 24h | 80.109% | 55.414% | 57.760% | 38.166% |
| Prior same directed pair | 75.734% | 19.793% | 57.636% | 12.959% |

![Prior behavior comparisons](eda_figures/08_prior_behavior_dev.png)

On the development portion, labeled transactions are less likely than legitimate transactions to have prior same-sender outgoing activity or a repeated sender→receiver pair. This counterintuitive pattern is consistent with labels occurring near behavior onset or with benchmark-generation structure; it does not establish either explanation. These descriptive rates show measurable behavioral differences, but they do not show that a signal will improve a model at a fixed review budget or on future data. Repeated counterparties and rapid activity can be examined because sender/receiver IDs and timestamps are available; monetary structuring can only be studied within a currency (or after a valid FX join), and the data lacks account balances to assess actual funds available.

## 7. Temporal analysis

The dataset spans **2022-09-01T00:00:00+00:00** to **2022-09-18T16:18:00+00:00**, with minute-granular timestamps and 15,018 distinct timestamp groups. The raw CSV is not chronological, so temporal plots use parsed timestamps rather than physical row order. The timestamp strings carry no timezone; UTC is the project’s conversion convention and should be treated as an assumption about source time.

A pronounced late-period label concentration appears in the raw timestamps. This is a descriptive full-dataset observation (including the already inspected test period), not feature-selection evidence:

| UTC window | Rows | Labeled laundering | Label rate | Share of rows | Share of all positive labels |
| --- | --- | --- | --- | --- | --- |
| 2022-09-01 – 2022-09-10 | 5,077,237 | 4,522 | 0.089% | 99.9782% | 87.35% |
| 2022-09-11 – 2022-09-18 | 1,108 | 655 | 59.116% | 0.0218% | 12.65% |

The late window is sparse relative to earlier periods but label-dense. This may reflect a regime/scenario boundary in the benchmark; the EDA cannot establish the cause. It should not be mistaken for a stable real-world time effect. Daily counts are plotted on a log scale so the sparse tail is visible.

![Daily temporal activity](eda_figures/05_temporal_daily_utc.png)

![Hourly temporal activity](eda_figures/06_temporal_hourly_utc.png)

![Weekday temporal activity](eda_figures/10_temporal_weekday_utc.png)

Hourly and daily positive-rate spikes can be unstable because there are few positive examples. The chronological train/validation/test split avoids random mixing of future rows into earlier training. Keep whole timestamp groups together, derive state only from strictly earlier timestamps, and apply the entire equal-time group after its features are computed. Never randomly split transactions for this dataset.

## 8. Leakage and data-integrity risks

1. **Labels and test leakage:** `Is_Laundering` is present in feature CSVs for evaluation. It must be excluded from predictors and any feature/ranking choice must be limited to train/validation. The test metrics in the manifest are cited only as historical context.
2. **Timestamp split and same-time isolation:** use the provided chronological split boundaries, preserve timestamp groups, and ensure no future graph events influence current features.
3. **Raw source order:** source order is not chronological (2,418,736 adjacent inversions); rolling-state features computed in source order are not valid strict event-time features.
4. **Identifier leakage/overfit:** numeric account IDs are arbitrary encodings. Do not feed them as continuous predictors. Bank/account categories can memorize synthetic entities and drift; any use needs train-only encoding and out-of-time validation.
5. **Window/schema mismatch:** v1 manifest states a **7-day** graph window (604,800 seconds) while several feature names say `24h`. Do not assume their values represent 24-hour history. The separately versioned corrected 24-hour feature schema must be kept distinct.
6. **Currency mismatch:** received and paid amounts may be denominated in different currencies. Pooled magnitudes and raw differences across unlike currencies are not comparable. Currency conversion requires an explicit FX source/time and consistent rate policy.
7. **Synthetic label semantics:** the provided target is a dataset label, not a bank-confirmed fraud adjudication. Scenario construction can create shortcuts; results on the same benchmark may overstate real-world transfer.
8. **Threshold uncertainty:** validation’s selected threshold used 11 alerts; a high point precision from so few alerts has wide uncertainty. Do not infer an approved operational threshold.

## 9. Feature usefulness and engineering recommendations

### Potentially useful (hypotheses only)

- Strictly prior sender/receiver velocity and amount totals at separately versioned 1-hour, 24-hour, and 7-day windows; the current data can support these causally.
- Repeated directed-pair count and elapsed time since prior transfer, computed without same-time leakage.
- Inbound-to-outbound lag, pass-through fraction, and balance/amount conservation within compatible currency units.
- Robust amount transforms (`log1p`, currency-specific normalization, quantile/robust scaling) and outlier flags; preserve raw amounts and currency codes.
- Sender/receiver distinct-peer counts, reciprocity, fan-in/fan-out, and bounded chain/cycle motifs using only pre-event state.
- Timestamp features (hour/day) only if they improve out-of-time validation and are not a synthetic scenario shortcut.
- Payment format/currency/bank category encodings with train-only vocabulary, unknown handling, and rare-category controls.

### Weak, redundant, or risky

- Raw numeric account IDs and bank IDs treated as magnitudes: meaningless ordering and high memorization risk.
- `Rule_Hit` alone or low-cardinality activity flags: easy to interpret but insufficient to recover most positives.
- Highly correlated amount/ratio/degree features can be redundant; the reported correlation pairs should guide ablation planning, not automatic deletion.
- `Sender_HoldMins=999999` is a missing-history sentinel; replace only through a new versioned feature schema with an explicit no-prior-inbound indicator and a documented numeric value.
- V1’s `*24h` names conflict with the actual seven-day window in the run manifest; resolve semantics before any downstream experiment.
- Pooled nominal amounts across currencies, account IDs, source-row positions, model scores, reviewer status/outcomes, or labels must not leak into predictive inputs.

## 10. Recommended next ML experiments (no training performed here)

1. **First fix semantics and freeze a versioned causal feature contract.** Explicitly name windows (1h/24h/7d), verify strict-prior and equal-time behavior, represent unavailable history separately, and add train/validation-only integrity checks.
2. **Establish a development-only baseline comparison** using chronological train/validation and fixed review capacity. Compare the existing v1 score, rule-only ranking, currency-aware amount/context features, and a small prespecified set of causal graph features. Select on train/validation only; do not inspect confirmation/test to choose features or thresholds.
3. **Use PR-AUC plus workload metrics**, precision/recall at fixed daily review capacities, top-k capture, Wilson intervals, and calibration/reliability diagnostics. Report number of candidates and uncertainty; do not optimize accuracy or threshold precision from a tiny alert count.
4. **Run ablations for raw category context** (Payment Format/currencies/banks) with train-only encoding and unknown-category handling. Compare performance by time block and category; explicitly test for entity memorization and drift.
5. **Reserve a fresh later labelled window or independent compatible dataset** as confirmation before stating that performance improved. The already inspected temporal test period is development evidence for future work, not a fresh untouched holdout.
6. **Keep manual review only.** Existing held-out v1 metrics are weak; no model, threshold, or automated action is endorsed by this EDA.

## 11. Prioritized 10 findings for the next phase

1. **Resolve the v1 feature-window mismatch:** feature columns named `24h` were generated with a recorded 7-day graph window; publish an unambiguous versioned schema before any retraining.
2. **Treat class imbalance and low recall as primary:** only 0.1019% of rows are positive; the current held-out threshold captures 0.56% of positives.
3. **Do not trust the validation precision point estimate alone:** only 11 validation alerts supported its 90.91% point precision and the Wilson lower bound was 62.26%.
4. **Investigate the sparse late label regime:** Sep 11–18 contains 655 positives in 1,108 rows, a 59.1% rate. Verify benchmark construction and avoid treating this tiny tail as a generalizable population shift.
5. **Use the raw fields currently discarded by v1 carefully:** payment format and currencies are available; test their added value with train-only encoding and out-of-time checks.
6. **Handle money by currency:** do not pool nominal amounts across currencies; normalize within currency or use a defensible timestamped FX conversion.
7. **Strengthen strictly causal behavior signals:** prior velocity, elapsed gaps, repeated counterparties, and motifs are observable and merit prespecified development-only comparison.
8. **Control entity memorization:** bank/account IDs are identifiers and can overfit synthetic account patterns; test categoricals separately and assess unseen entities/time windows.
9. **Keep strict temporal integrity:** source order is not chronological; equal-timestamp rows must share pre-group state and splits must keep timestamp groups intact.
10. **Treat current model scores as manual-review evidence only:** 6.54% precision and 0.56% recall are not fit for automated decisions; require independent future confirmation for any performance claim.

## Reproducibility and artifacts

- Machine-readable calculations: [`eda_summary.json`](eda_summary.json)
- Reproducible read-only analysis: [`eda_analysis.py`](eda_analysis.py)
- Figures: [`eda_figures/`](eda_figures/)
- Input SHA-256 values are in `eda_summary.json`. The analysis computes hashes again after completion and fails if an input changed during the run.
