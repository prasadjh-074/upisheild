# Temporal graph-window sensitivity study

This is a validation-only development analysis. It is not a new independent confirmation and does not change any saved model, threshold, feature, alert, or release artifact.

Validation rows: 1,015,920; positives: 1,083; UTC days: 3; exact-joined validation pattern transactions: 693.

## Results at connected review-case budgets

Precision/recall are transaction-level within the transactions contained in selected connected cases. Pattern/ring metrics use only exact-joined pattern transactions in the validation interval.

| Window | Method | Cases/day | Selected cases | Transactions reviewed | Precision | Recall | Pattern-row recall | Rings any | Rings fully covered (validation-visible) | Case size p90 | Repeat cases |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 24h | two_signal_rules | 50 | 150 | 2,936 | 0.99% | 2.68% | 4.18% | 11/168 (6.55%) | 0 (0.00%) | 25.0 | 34 |
| 24h | two_signal_rules | 100 | 300 | 4,028 | 0.92% | 3.42% | 5.34% | 15/168 (8.93%) | 0 (0.00%) | 19.0 | 80 |
| 24h | two_signal_rules | 250 | 750 | 6,684 | 0.82% | 5.08% | 7.94% | 21/168 (12.50%) | 1 (0.60%) | 15.0 | 231 |
| 24h | two_signal_rules | 500 | 1,500 | 10,040 | 0.61% | 5.63% | 8.80% | 23/168 (13.69%) | 1 (0.60%) | 13.0 | 478 |
| 24h | one_signal_rules | 50 | 150 | 204,433 | 0.17% | 31.67% | 27.71% | 69/168 (41.07%) | 16 (9.52%) | 911.0 | 49 |
| 24h | one_signal_rules | 100 | 300 | 209,044 | 0.17% | 33.52% | 30.45% | 70/168 (41.67%) | 17 (10.12%) | 92.50000000000011 | 91 |
| 24h | one_signal_rules | 250 | 750 | 219,771 | 0.17% | 35.36% | 32.90% | 73/168 (43.45%) | 19 (11.31%) | 64.0 | 237 |
| 24h | one_signal_rules | 500 | 1,500 | 233,692 | 0.17% | 37.58% | 35.79% | 81/168 (48.21%) | 23 (13.69%) | 51.0 | 523 |
| 24h | motif_focused | 50 | 150 | 189,617 | 0.17% | 29.18% | 26.26% | 63/168 (37.50%) | 11 (6.55%) | 97.59999999999997 | 32 |
| 24h | motif_focused | 100 | 300 | 201,398 | 0.17% | 31.86% | 29.44% | 68/168 (40.48%) | 13 (7.74%) | 55.10000000000002 | 77 |
| 24h | motif_focused | 250 | 750 | 208,433 | 0.18% | 34.90% | 34.05% | 81/168 (48.21%) | 20 (11.90%) | 40.0 | 228 |
| 24h | motif_focused | 500 | 1,500 | 222,377 | 0.18% | 37.49% | 36.65% | 87/168 (51.79%) | 28 (16.67%) | 38.0 | 449 |
| 24h | ml_v1_score | 50 | 150 | 249,335 | 0.19% | 44.04% | 47.91% | 104/168 (61.90%) | 27 (16.07%) | 44.39999999999998 | 22 |
| 24h | ml_v1_score | 100 | 300 | 250,471 | 0.21% | 47.65% | 52.24% | 108/168 (64.29%) | 35 (20.83%) | 26.0 | 35 |
| 24h | ml_v1_score | 250 | 750 | 260,182 | 0.23% | 55.40% | 60.61% | 119/168 (70.83%) | 49 (29.17%) | 24.100000000000023 | 88 |
| 24h | ml_v1_score | 500 | 1,500 | 272,847 | 0.26% | 64.64% | 69.41% | 125/168 (74.40%) | 61 (36.31%) | 22.0 | 181 |
| 24h | ml_v3_score | 50 | 150 | 250,683 | 0.18% | 41.18% | 42.71% | 89/168 (52.98%) | 26 (15.48%) | 39.89999999999995 | 19 |
| 24h | ml_v3_score | 100 | 300 | 255,634 | 0.18% | 43.03% | 44.01% | 93/168 (55.36%) | 27 (16.07%) | 37.0 | 35 |
| 24h | ml_v3_score | 250 | 750 | 265,666 | 0.19% | 46.91% | 47.76% | 99/168 (58.93%) | 31 (18.45%) | 34.0 | 92 |
| 24h | ml_v3_score | 500 | 1,500 | 281,026 | 0.20% | 52.91% | 53.10% | 112/168 (66.67%) | 43 (25.60%) | 30.100000000000136 | 168 |
| 7d | two_signal_rules | 50 | 150 | 197,646 | 0.16% | 29.82% | 24.82% | 63/168 (37.50%) | 14 (8.33%) | 956.0999999999999 | 57 |
| 7d | two_signal_rules | 100 | 300 | 200,251 | 0.17% | 31.39% | 27.27% | 68/168 (40.48%) | 14 (8.33%) | 81.30000000000007 | 111 |
| 7d | two_signal_rules | 250 | 750 | 207,090 | 0.17% | 32.23% | 28.43% | 69/168 (41.07%) | 15 (8.93%) | 41.0 | 308 |
| 7d | two_signal_rules | 500 | 1,500 | 217,143 | 0.18% | 35.83% | 33.62% | 84/168 (50.00%) | 28 (16.67%) | 35.0 | 599 |
| 7d | one_signal_rules | 50 | 150 | 269,886 | 0.16% | 40.35% | 39.39% | 90/168 (53.57%) | 27 (16.07%) | 853.0 | 53 |
| 7d | one_signal_rules | 100 | 300 | 273,388 | 0.16% | 41.37% | 40.98% | 95/168 (56.55%) | 28 (16.67%) | 83.70000000000016 | 109 |
| 7d | one_signal_rules | 250 | 750 | 281,872 | 0.17% | 43.49% | 44.30% | 99/168 (58.93%) | 30 (17.86%) | 55.0 | 319 |
| 7d | one_signal_rules | 500 | 1,500 | 294,497 | 0.17% | 45.61% | 47.19% | 105/168 (62.50%) | 36 (21.43%) | 47.100000000000136 | 621 |
| 7d | motif_focused | 50 | 150 | 251,841 | 0.16% | 36.66% | 36.65% | 88/168 (52.38%) | 20 (11.90%) | 37.19999999999999 | 50 |
| 7d | motif_focused | 100 | 300 | 255,402 | 0.16% | 36.84% | 36.80% | 88/168 (52.38%) | 20 (11.90%) | 34.0 | 94 |
| 7d | motif_focused | 250 | 750 | 265,729 | 0.16% | 39.24% | 39.39% | 89/168 (52.98%) | 24 (14.29%) | 25.0 | 222 |
| 7d | motif_focused | 500 | 1,500 | 275,519 | 0.16% | 40.81% | 41.27% | 90/168 (53.57%) | 26 (15.48%) | 25.0 | 495 |
| 7d | ml_v1_score | 50 | 150 | 249,335 | 0.19% | 44.04% | 47.91% | 104/168 (61.90%) | 27 (16.07%) | 44.39999999999998 | 22 |
| 7d | ml_v1_score | 100 | 300 | 250,471 | 0.21% | 47.65% | 52.24% | 108/168 (64.29%) | 35 (20.83%) | 26.0 | 35 |
| 7d | ml_v1_score | 250 | 750 | 260,182 | 0.23% | 55.40% | 60.61% | 119/168 (70.83%) | 49 (29.17%) | 24.100000000000023 | 88 |
| 7d | ml_v1_score | 500 | 1,500 | 272,847 | 0.26% | 64.64% | 69.41% | 125/168 (74.40%) | 61 (36.31%) | 22.0 | 181 |
| 7d | ml_v3_score | 50 | 150 | 250,683 | 0.18% | 41.18% | 42.71% | 89/168 (52.98%) | 26 (15.48%) | 39.89999999999995 | 19 |
| 7d | ml_v3_score | 100 | 300 | 255,634 | 0.18% | 43.03% | 44.01% | 93/168 (55.36%) | 27 (16.07%) | 37.0 | 35 |
| 7d | ml_v3_score | 250 | 750 | 265,666 | 0.19% | 46.91% | 47.76% | 99/168 (58.93%) | 31 (18.45%) | 34.0 | 92 |
| 7d | ml_v3_score | 500 | 1,500 | 281,026 | 0.20% | 52.91% | 53.10% | 112/168 (66.67%) | 43 (25.60%) | 30.100000000000136 | 168 |
| 30d | two_signal_rules | 50 | 150 | 206,589 | 0.16% | 30.93% | 26.70% | 67/168 (39.88%) | 21 (12.50%) | 935.0999999999999 | 61 |
| 30d | two_signal_rules | 100 | 300 | 209,171 | 0.17% | 32.32% | 28.86% | 71/168 (42.26%) | 22 (13.10%) | 79.10000000000002 | 125 |
| 30d | two_signal_rules | 250 | 750 | 216,207 | 0.17% | 33.24% | 30.16% | 72/168 (42.86%) | 22 (13.10%) | 41.10000000000002 | 334 |
| 30d | two_signal_rules | 500 | 1,500 | 226,718 | 0.18% | 37.03% | 35.79% | 84/168 (50.00%) | 30 (17.86%) | 36.0 | 687 |
| 30d | one_signal_rules | 50 | 150 | 271,291 | 0.16% | 40.63% | 39.68% | 91/168 (54.17%) | 27 (16.07%) | 853.0 | 58 |
| 30d | one_signal_rules | 100 | 300 | 274,433 | 0.16% | 41.37% | 40.84% | 94/168 (55.95%) | 28 (16.67%) | 82.10000000000002 | 118 |
| 30d | one_signal_rules | 250 | 750 | 282,598 | 0.16% | 42.84% | 43.15% | 97/168 (57.74%) | 29 (17.26%) | 54.0 | 334 |
| 30d | one_signal_rules | 500 | 1,500 | 295,423 | 0.17% | 46.26% | 48.20% | 104/168 (61.90%) | 37 (22.02%) | 46.0 | 669 |
| 30d | motif_focused | 50 | 150 | 251,162 | 0.16% | 36.47% | 36.22% | 86/168 (51.19%) | 19 (11.31%) | 32.19999999999999 | 64 |
| 30d | motif_focused | 100 | 300 | 254,781 | 0.16% | 37.03% | 36.94% | 87/168 (51.79%) | 19 (11.31%) | 32.0 | 129 |
| 30d | motif_focused | 250 | 750 | 261,463 | 0.16% | 38.04% | 38.38% | 90/168 (53.57%) | 21 (12.50%) | 25.0 | 319 |
| 30d | motif_focused | 500 | 1,500 | 274,675 | 0.16% | 40.44% | 40.84% | 91/168 (54.17%) | 25 (14.88%) | 23.0 | 654 |
| 30d | ml_v1_score | 50 | 150 | 249,335 | 0.19% | 44.04% | 47.91% | 104/168 (61.90%) | 27 (16.07%) | 44.39999999999998 | 22 |
| 30d | ml_v1_score | 100 | 300 | 250,471 | 0.21% | 47.65% | 52.24% | 108/168 (64.29%) | 35 (20.83%) | 26.0 | 35 |
| 30d | ml_v1_score | 250 | 750 | 260,182 | 0.23% | 55.40% | 60.61% | 119/168 (70.83%) | 49 (29.17%) | 24.100000000000023 | 88 |
| 30d | ml_v1_score | 500 | 1,500 | 272,847 | 0.26% | 64.64% | 69.41% | 125/168 (74.40%) | 61 (36.31%) | 22.0 | 181 |
| 30d | ml_v3_score | 50 | 150 | 250,683 | 0.18% | 41.18% | 42.71% | 89/168 (52.98%) | 26 (15.48%) | 39.89999999999995 | 19 |
| 30d | ml_v3_score | 100 | 300 | 255,634 | 0.18% | 43.03% | 44.01% | 93/168 (55.36%) | 27 (16.07%) | 37.0 | 35 |
| 30d | ml_v3_score | 250 | 750 | 265,666 | 0.19% | 46.91% | 47.76% | 99/168 (58.93%) | 31 (18.45%) | 34.0 | 92 |
| 30d | ml_v3_score | 500 | 1,500 | 281,026 | 0.20% | 52.91% | 53.10% | 112/168 (66.67%) | 43 (25.60%) | 30.100000000000136 | 168 |

## Candidate pools and search bounds

| Window | One-signal rows | Two-signal rows | Temporal cycle/chain rows | Motif-union rows | Branching-cap hits | Work-budget exhaustions |
|---|---:|---:|---:|---:|---:|---:|
| 24h | 530,033 | 26,442 | 224 | 530,184 | 144 | 0 |
| 7d | 977,237 | 672,843 | 1,159 | 977,316 | 914,691 | 17 |
| 30d | 1,000,438 | 751,561 | 1,170 | 1,000,468 | 978,800 | 19 |

## Frozen ML ranking scores

The frozen v1 score average precision on validation was 0.10941; v3 was 0.02228. Validation positive prevalence was 0.107%. These are exploratory ranking metrics, not confirmation and not threshold selection.

## Comparison against the current 24-hour baseline

No method/window/budget combination improved validation pattern or ring coverage while maintaining or improving labeled precision versus the current 24-hour two-signal baseline.

Same-window comparisons are separately available in `report.json` to isolate the effect of ranking method within each graph window.

## Guardrails and interpretation

- The saved v1/v3 model scores and thresholds are frozen. Thresholds are not used for the capacity ranking, and no threshold was selected from validation.
- The validation labels were opened only after candidate membership, case grouping, ranking, and daily-budget selections had been frozen.
- Mapping and feature readers stop exactly at validation-end-exclusive; they do not request the first confirmation/test row. Validation findings are development evidence only.
- The 7-day and 30-day detector variants keep the original five-hop maximum, branching cap, per-transaction work budget, and amount-conservation tolerances.
- Ring completeness means all pattern transactions for that ring that are visible inside validation; it does not claim full-ring coverage across split boundaries.
- Every release remains `manual_review_only`; automated actions remain disabled.

## Reproducibility

Machine-readable metrics, exact joins, and input hashes are in `report.json`; the compact budget table is in `budget_summary.csv`. Signal files and their counters are stored next to this report in the separate `signals/` run directory.

### Input SHA-256

| File | SHA-256 |
|---|---|
| `HI-Small_Clean.csv` | `6b1a5d229a353bfeb0303a684c9688322052e4c2111cf1aa95c12af774e090cc` |
| `HI-Small_Patterns.txt` | `2c546b5ce6009e73851f0139af053cf845f08bf92f3bc82fe1eb937dec2ef39b` |
| `HI-Small_Trans.csv` | `b19d39f515523373f991b689c07e11e7b0b95c17a2c27a87d91584ae16c5b040` |
| `event_time/lgbm_model.txt` | `23cbb6e6a6bed72585716d14674baa529c625cc235261d954fa0b686f362f7e5` |
| `event_time/lgbm_threshold.txt` | `f79554f6af3494f8eac241a18cf82609e57aa9dabbe112ef7bfd39d5ec23e3b5` |
| `event_time/ml_features.csv` | `a12733c1ec86d8cc7adb20e843e1ecc88ab9970fb3f8272e1b54b7739d73bc36` |
| `event_time/release_status.json` | `bbe59a67fd7252a9bab0b3cec0441411ae9431eea4e92131be026b9cd750f428` |
| `event_time_v2/release_status.json` | `b2cbeaa2c40ad5c049dcafb154cb5e7679b54aa01df51f66bfb5c1a6084b4ead` |
| `event_time_v3/lgbm_model.txt` | `0db12d00a455c26785c2df439a8cea6babea0b2ca64a19b9942f34f141b2f9bc` |
| `event_time_v3/lgbm_threshold.txt` | `4355a46b19d348dc2f57c046f8ef63d4538ebb936000f3c9ee954a27460dd865` |
| `event_time_v3/ml_features.csv` | `93254b29311de9fb7f2120ad6c347cdf455b6ce0fe3c17056e06f360e36d774f` |
| `event_time_v3/ordered_transactions.csv` | `4a784da1097993ec917d74862113cb3a67f3a147bd757ec3432ed4cc25635606` |
| `event_time_v3/release_status.json` | `a561434ec6555a7b09dcfb65b55da6128e76d00602b61dc8c8e2d97f536796db` |
| `event_time_v3/split_manifest.json` | `2d592268ccd9fd936f6be75ed61e61b4fa7f661e655aad86d7538ba2584ede9e` |
| `ml/release_status.json` | `b25ddad7eb9202cd00c65cfe76f858a9f0ce6086c92e4cdf57faa2132c527a13` |
