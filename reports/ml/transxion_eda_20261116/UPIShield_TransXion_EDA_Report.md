# UPIShield TransXion EDA

Date:16 November 2026. Scope:author-release acquisition and descriptive research only. No model fitting, frozen-model scoring, threshold change, review pilot, application change or deployment.

## 1. Executive summary and dataset choice

TransXion was selected for its account-to-account temporal structure, paid/received currency fields, published transaction labels and 365-day coverage. Compared with the already examined IBM histories, it offers new payment-format categories and account-profile context. This is a reasoned research choice, not a guarantee of higher model scores. [Publisher release](https://github.com/chaos-max/TransXion), [dataset paper](https://arxiv.org/html/2604.17420v2).

The downloaded release matches published headline counts. Its broader format coverage is useful, but the observed CNY-only positives, equal paid/received amounts and excess numerical precision create serious shortcut-learning risks. It is suitable for a controlled development study after schema and artifact controls; it is not an already validated replacement for UPIShield's model or independent real-UPI confirmation.

## 2. Source, access and reproducibility

Pinned publisher commit:`d178307da56f28066ce043963e78cecc2026c625`. Transaction SHA-256:`d6c345f07a8d8e26123dba5fe4f6572ef198e04fb94f9b53facb3fef6d197a35`. The 245159741-byte ledger matches its Git-LFS object hash and declared size. Person and merchant files were also downloaded; download_manifest.json lists every immutable URL/hash. No publisher scripts, generator, LLM, paid API or third-party executable was run.

The repository points to MIT licenses in its two software directories. No separate CSV-specific license was found; data reuse/redistribution scope therefore remains unverified. This task uses the author-published files for local academic EDA and does not redistribute the raw dataset or claim commercial permission. Paper licensing is not substituted for dataset licensing.

Raw files live under`raw/` and are ignored by Git. They are never sorted/repaired in place. All views and aggregate tables are separate. The existing completed academic submission and frozen artifacts are protected by hashes.

Full-label EDA explicitly exposes every temporal segment. No remaining portion of this file is described as a fresh independent confirmation set.

## 3. Dataset characteristics

| Observation | Measured value |
| --- | --- |
| Transaction rows | 3,029,170 |
| Raw columns | 11 |
| Benign labels | 3,024,529 |
| Laundering labels | 4,641 |
| Positive fraction | 0.153210% |
| Benign-to-positive ratio | 651.70:1 |
| Distinct bank-account keys | 47,526 |
| Timestamp groups | 2,840,274 |
| Recorded time span | 2025-01-01 00:00:29 to 2025-12-31 22:59:18 |

| Column | Analytical type / role | Unique values | Nulls | Blank strings |
| --- | --- | --- | --- | --- |
| Timestamp | parsed naive datetime | 2840274 | 0 | 0 |
| From Bank | categorical identifier | 30 | 0 | 0 |
| From Account | categorical identifier | 47057 | 0 | 0 |
| To Bank | categorical identifier | 30 | 0 | 0 |
| To Account | categorical identifier | 46897 | 0 | 0 |
| Amount Received | Float64, native currency units | 252020 | 0 | 0 |
| Receiving Currency | categorical string | 8 | 0 | 0 |
| Amount Paid | Float64, native currency units | 252467 | 0 | 0 |
| Payment Currency | categorical string | 8 | 0 | 0 |
| Payment Format | categorical string | 4 | 0 | 0 |
| Is Laundering | binary Int8 target | 2 | 0 | 0 |

Bank/account identifiers remain strings and are not continuous model features. Raw CSV fields were first read as strings for preservation, then timestamp, amount and binary-target fields were parsed explicitly. Account identity is the bank-account tuple; it is not an inferred global person identity. Person table:46400 rows; merchant table:1330 rows;47730 unique profile accounts, 204 unused by the ledger. Every observed account matches a profile; no person/merchant key overlap or duplicate profile key was found.

## 4. Class imbalance and format coverage

| Payment format | Transactions | Positive labels | Prevalence |
| --- | --- | --- | --- |
| Card | 792,619 | 1,245 | 0.1571% |
| Cash | 665,588 | 1,050 | 0.1578% |
| Mobile | 901,404 | 1,419 | 0.1574% |
| Transfer | 669,559 | 927 | 0.1384% |

The rare positive target has a 99.8468% majority class; this makes the label near-constant by a 99% rule but is not a reason to drop it. No input field is constant or exceeds 99% dominance. Positive labels appear in all four formats. These are Mobile/Card/Transfer/Cash categories, not proof that their meanings match IBM's ACH/Cheque/Credit Card/Wire categories.

![Class distribution](eda_figures/01_class_distribution.png)

![Payment formats](eda_figures/02_payment_formats.png)

## 5. Data quality and currency handling

Exact duplicate record excess:0. Feature-identical groups with conflicting labels:0. Null/blank counts:0 in every raw column. All timestamps/amounts/labels parse; target values are exactly 0/1. All paid/received values are finite and strictly positive. Source-adjacent timestamp inversions:0. There are 39 self-transfers, 18 positive; these are retained rather than removed to improve results.

| Payment currency | Transactions | Positive labels | Prevalence |
| --- | --- | --- | --- |
| AUD | 19,000 | 0 | 0.0000% |
| CAD | 19,002 | 0 | 0.0000% |
| CHF | 18,738 | 0 | 0.0000% |
| CNY | 2,896,897 | 4,641 | 0.1602% |
| EUR | 18,834 | 0 | 0.0000% |
| GBP | 18,819 | 0 | 0.0000% |
| JPY | 19,079 | 0 | 0.0000% |
| USD | 18,801 | 0 | 0.0000% |

All 4641 positives use CNY as both paid and received currency. Benign rows include 151119 cross-currency transfers; no positives are cross-currency. Amount means, quantiles, totals and outliers are calculated separately by side/currency. No exchange rate is invented and there is no pooled sum of heterogeneous money units. Full summaries cover all eight currencies in tables/native_amount_statistics.csv.

![Currency coverage](eda_figures/03_currency_coverage.png)

## 6. Numerical distributions and outliers

| CNY paid amount | Benign label | Laundering label |
| --- | --- | --- |
| n | 2,892,256 | 4,641 |
| mean | 1,450.9 | 2,502.4 |
| median | 53.72 | 52.714 |
| std_population | 9,710.4 | 73,376 |
| min | 0.082937 | 0.098601 |
| q 25 | 21.56 | 19.801 |
| q 75 | 128.55 | 134.16 |
| q 95 | 1,559.2 | 2,054.5 |
| q 99 | 40,684 | 39,359 |
| max | 6.0542 e+06 | 4.9673 e+06 |
| skewness | 164.57 | 66.762 |
| iqr_outliers | 310,772 | 530 |

Typical CNY amounts overlap strongly:benign median 53.72, positive median 52.71361. Means and standard deviations are sensitive to the long tails. IQR outlier flags are descriptive within each currency/class, not errors or laundering evidence. No outliers were removed or winsorized. Log axes are display transforms only; raw values are preserved.

![Native amount boxes](eda_figures/04_native_amount_boxplots.png)

![CNY distributions](eda_figures/05_CNY_amount_distributions.png)

## 7. Behaviour observable before the current timestamp group

Independent causal history summaries cover 1 h/24 h incoming/outgoing counts, 24 h unique peers, prior sender-receiver relationships, time since previous activity, currency-separated inflow/outflow and current paid amount relative to strictly prior inbound. All equal-time rows are derived before that group's transactions are applied. The left boundary is inclusive:`[t−window,t)`; current/future group members cannot contaminate history.

| Population / unit | N | No prior sender activity | No same-currency inbound 24 h | Prior pair seen 24 h |
| --- | --- | --- | --- | --- |
| first_labeled_sender_events | 3,110 | 517 (16.62%) | 2,425 (77.97%) | 1,486 (47.78%) |
| all_labeled_transactions | 4,641 | 517 (11.14%) | 3,371 (72.64%) | 2,330 (50.20%) |
| all_normal_transactions | 3,024,529 | 35,097 (1.16%) | 2,485,518 (82.18%) | 86,026 (2.84%) |

First labeled sender events are account-incident proxies (3110 accounts); transaction cohorts are different units. They must not be compared as equal-denominator rates. Recency uses−1 for missing history, distinctly from 0; counts use 0. Derived history buffers use float 32 for memory, while direct raw amount summaries use Float64; native prior-flow summaries are approximate EDA quantities, not financial reconciliation or a serving artifact.

A prior repeated pair within 24 h occurs for 50.20% of positive transactions versus 2.84% of benign transactions. This motivates a controlled behavioural hypothesis; it does not prove predictive generalization. High frequency and many peers can be normal. Structuring-like repeated transfers and rapid forwarding can be described from these fields, but intent, account ownership, regulatory avoidance thresholds and proven financial loss cannot be established. Exact laundering ring/type recall is unavailable without publisher scenario membership.

![Prior history](eda_figures/08_causal_prior_state.png)

## 8. Correlation, redundancy and potential shortcuts

Spearman/Pearson correlations use a seeded label-independent uniform sample without replacement (seed 20261116) (100,000 rows;151 positives). Mixed-currency native amounts are excluded. Recency's−1 missing sentinel remains and can affect rank correlations. Count/peer/recency correlations are descriptive, not a feature-selection rule; correlated variables may still carry different temporal information.

Within CNY, log paid/received amount Pearson correlation is 0.995972. They are strongly related and also encode fee/equality differences. The target correlations for CNY log paid and received amounts are-0.000567 and-0.000381; neither proves predictive value.

| Condition | Benign class fraction | Positive class fraction |
| --- | --- | --- |
| payment_currency_CNY | 95.6267% | 100.0000% |
| same_currency_paid_equals_received | 8.3967% | 100.0000% |
| source_second_equals_zero | 1.6657% | 1.4006% |
| paid_whole_native_unit | 0.9925% | 0.0215% |

Every positive CNY paid amount lies off a 0.01 native-unit grid (absolute comparison tolerance 1 e-8), versus 9280/2892256 benign CNY rows (0.32086%). The same count holds on the received side. This could arise from anomaly insertion/scaling or another generation step; the EDA cannot establish causation. Do not introduce decimal-length/equality/currency flags merely to obtain high benchmark metrics. Currency/payment metadata or precision preprocessing must be tested by predefined development ablations and must preserve source data.

| Endpoint | Profile kind | Transaction rows | Positive labels | Prevalence |
| --- | --- | --- | --- | --- |
| sender | merchant | 5,042 | 1,896 | 37.6041% |
| sender | person | 3,024,128 | 2,745 | 0.0908% |
| receiver | merchant | 2,263,386 | 1,283 | 0.0567% |
| receiver | person | 765,784 | 3,358 | 0.4385% |

A missing person-age join often denotes a merchant profile, not absent account information. Merchant-origin transactions are unusually label-enriched in this simulation. This may be a genuine generated role difference or another benchmark signature; it is not evidence that real merchants, age groups or genders are intrinsically suspicious. Profile fields have not been verified as available at prediction time and are not silently added to features.

![Correlations](eda_figures/09_correlation_heatmap.png)

![Generation signatures](eda_figures/10_generation_signatures.png)

## 9. Temporal distribution and evaluation design

The recorded data cover 365 calendar dates, with positive labels on all 365 dates and at most 43 positives on a day. Monthly positives range 223–662. There is no counterpart of the old isolated 655-positive sparse late cluster in the aggregate calendar counts, but this does not establish absence of drift. Format/currency and same-time isolation still require checks.

| Descriptive event-time segment | Rows | Positives | Prevalence | Recorded first / last time |
| --- | --- | --- | --- | --- |
| early 60 | 1,817,503 | 2,960 | 0.1629% | 2025-01-01 00:00:29 / 2025-08-10 14:52:01 |
| middle 20 | 605,833 | 779 | 0.1286% | 2025-08-10 14:52:32 / 2025-10-20 13:46:01 |
| late 20 | 605,834 | 902 | 0.1489% | 2025-10-20 13:46:02 / 2025-12-31 22:59:18 |

These boundaries preserve timestamp groups and are label-independent descriptive 60/20/20 segments. Their labels have all been examined here, so none is an untouched holdout. Future experiment selection must use designated development data and reserve a genuinely unexamined compatible population for confirmation. Any future daily review simulation must state timestamp timezone and use causal admission rather than retrospective top-K. The CSV does not declare timezone; plots use the recorded naive calendar and make no verified UTC claim.

![Daily counts](eda_figures/06_daily_activity.png)

![Temporal profiles](eda_figures/07_temporal_class_profiles.png)

## 10. Compatibility with the frozen UPIShield experiment

| Categorical field | Rows outside frozen literal vocabulary | Fraction | New literal values |
| --- | --- | --- | --- |
| PaymentFormat | 2,363,582 | 78.03% | Card, Mobile, Transfer |
| PaymentCurrency | 3,029,170 | 100.00% | AUD, CAD, CHF, CNY, EUR, GBP, JPY, USD |
| ReceivingCurrency | 3,029,170 | 100.00% | AUD, CAD, CHF, CNY, EUR, GBP, JPY, USD |

Although the 11 raw roles align structurally, header spelling, timestamp parsing, categorical taxonomy and currency spelling differ. New timestamps use ISO-style dates with seconds; the old raw loader expects slash-separated dates with minute precision. An explicit adapter must preserve the new seconds and timestamp groups. The frozen 83 raw/148 encoded pipeline was not modified, run or scored. Directly feeding current strings to its categorical encoder would yield the out-of-vocabulary rates shown above. Currency identity mapping needs source-backed code/name equivalence, not FX conversion. Card is not automatically Credit Card; Mobile/Transfer are not automatically ACH/Wire. An adapter must preserve true unknowns instead of inventing matches.

Recorded HI dates are 2022-09-01 00:00:00 through 2022-09-18 16:18:00; TransXion dates are 2025. Their disjoint recorded intervals rule out exact timestamped source-row identity. This does not exclude related injected motifs, shared generator assumptions or semantic contamination; scenario provenance remains unresolved. Synthetic labels are publisher simulation annotations, not reviewer opinions or regulator-confirmed real laundering.

## 11. Recommended next work

1. Keep the academic application, thresholds and four manual-only releases unchanged.
2. Specify an isolated raw-schema adapter with explicit category/currency semantics and unknown handling. Do not call the frozen model compatible until raw-to-encoded parity is verified.
3. Predefine development-only checks with and without fee/equality, currency identity and precision-derived information. Compare graph-only and contextual baselines on the same populations; representation effects must not be sold as behavioural improvement.
4. Use the existing repeated-pair/recency/currency-flow feature families as hypotheses rather than adding features indiscriminately. Any next fit needs a new approved protocol and clear development-versus-confirmation labels.
5. Test format-specific and ordinary-period precision/recall/AP at causal case budgets. Non-CNY positive and cross-currency positive performance are not identifiable from this release; obtain additional compatible labels to assess them.
6. Keep profiles optional until their prediction-time availability and synthetic role shortcuts are understood; never use target/scenario fields, account IDs, AI opinions or reviewer outcomes as predictors/labels.
7. Do not infer higher ML precision from this EDA. No model performance has been measured on TransXion.

## 12. Ten prioritized findings

1. **The released files are internally readable and consistent.** Both CSV parsers agree on 3,029,170 rows/4,641 positive labels; transaction bytes match the publisher's Git-LFS SHA. Missing values, invalid numeric fields and exact duplicate excess are zero. This validates file integrity, not real-world label correctness.

2. **Payment-format coverage is broader than the examined IBM patterns.** Positive counts are Mobile 1419, Card 1245, Cash 1050 and Transfer 927. Format prevalences are close (0.138–0.158%). This supports a cross-format research study; actual model performance is unmeasured.

3. **Positive-currency coverage is narrow.** All 4641 positives use CNY on both sides and none is cross-currency. Seven other paid currencies have only benign labels. Multi-currency laundering generalization remains unsupported.

4. **Equal paid/received amounts are a potential generation shortcut.** 100% of positives have same-currency equal amounts versus 8.397% of benign rows. This may reflect anomaly generation/embedding or fee mechanics. The cause is not established and this should not be advertised as a behavioural discovery.

5. **Amount precision is another strong artifact warning.** All 4641 positive CNY paid amounts fall off a 0.01 native-unit grid versus 9280/2892256 benign CNY rows (0.32086%). A future study must predefine representation/fee ablations using development data; learning this difference could produce misleading metrics.

6. **A new adapter is required.** The 11 raw fields are structurally close, but 78.03% of format values and 100% of currency literal values are unseen by frozen IBM preprocessing. Currency-code identity can be audited separately from FX conversion; Card/Mobile/Transfer must not be silently mapped to ACH or Wire.

7. **Prior repeated pairs provide a behavioural hypothesis.** A prior pair exists within 24 h for 2330/4641 positive transactions (50.20%) versus 86026/3024529 benign transactions (2.84%). It is a causal descriptive association, already represented in the old feature family, not proof of out-of-sample predictive gain.

8. **Receive-and-forward history is often absent.** 3371/4641 positive transactions (72.64%) have no same-currency inbound in the prior 24 h. A receive-and-forward-only rule would not describe most labeled events under this observation policy; this does not establish that the events are inherently undetectable.

9. **Profiles join completely but need scrutiny.** All 47526 observed account keys map to person/merchant profiles. Merchant-sender rows have 37.60% label prevalence versus 0.09077% for person senders. This is a synthetic cohort association, not a rule for judging merchants; metadata availability at prediction time is unverified.

10. **This is development evidence, not untouched confirmation.** The entire 2025 ledger is now label-aware EDA exposed. Disjoint recorded dates exclude exact timestamped HI-row identity but not inherited motif dependence or external validity. Preserve a genuinely new compatible dataset/window for confirmation; no model is trained, scored or promoted here.

## 13. Verification and limits

Two independent CSV parsers agree on exact row, positive and format-label counts. Eight focused causal-history tests passed (same-time isolation, expiration/boundary, FX-side currency separation, future noninterference, peers/pairs, ordering, determinism/no-label interface and schema/missing states). Raw-file hashes match their download manifest. New charts are aggregate-only; no full feature table or model weight is committed. Existing application code is unchanged, so this EDA does not claim a newly rerun Go/live-stack benchmark. All preservation results are in protected_hashes_after.json.

Official source:[TransXion](https://github.com/chaos-max/TransXion), [paper](https://arxiv.org/html/2604.17420v2). Numeric findings in this report come from the downloaded pinned files, not copied experimental scores from the paper. Correlations and class associations are observations; proposed causes and modeling benefits remain hypotheses.
