# Review-case segmentation sensitivity

Validation-only exploratory comparison. Candidate pools, labels-independent scores, grouping, ranking, and budget selections are frozen before validation labels are opened. No saved model, threshold, alert, or production review case is changed.

Validation: 1,015,920 rows, 1,083 positives, 3 UTC days; exact-joined pattern rows: 693 across 168 validation-visible rings.

## Budget results

Precision and recall are transaction-level across transactions contained in selected cases. Transactions reviewed is shown because a case budget can hide very large case sizes.

| Grouping | Ranker | Cases/day | Cases selected | Transactions reviewed | Precision | Recall | Pattern-row recall | Rings any | Full visible rings | Case size p90 / max | Duration p90 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| current_24h_connected | two_signal_rules | 50 | 150 | 2,936 | 0.99% | 2.68% | 4.18% | 11/168 (6.55%) | 0 (0.00%) | 25.0 / 631 | 76,914s |
| current_24h_connected | two_signal_rules | 100 | 300 | 4,028 | 0.92% | 3.42% | 5.34% | 15/168 (8.93%) | 0 (0.00%) | 19.0 / 631 | 74,478s |
| current_24h_connected | two_signal_rules | 250 | 750 | 6,684 | 0.82% | 5.08% | 7.94% | 21/168 (12.50%) | 1 (0.60%) | 15.0 / 631 | 69,246s |
| current_24h_connected | two_signal_rules | 500 | 1,500 | 10,040 | 0.61% | 5.63% | 8.80% | 23/168 (13.69%) | 1 (0.60%) | 13.0 / 631 | 63,984s |
| current_24h_connected | one_signal_rules | 50 | 150 | 204,433 | 0.17% | 31.67% | 27.71% | 69/168 (41.07%) | 16 (9.52%) | 911.0 / 119118 | 83,406s |
| current_24h_connected | one_signal_rules | 100 | 300 | 209,044 | 0.17% | 33.52% | 30.45% | 70/168 (41.67%) | 17 (10.12%) | 92.5 / 119118 | 83,292s |
| current_24h_connected | one_signal_rules | 250 | 750 | 219,771 | 0.17% | 35.36% | 32.90% | 73/168 (43.45%) | 19 (11.31%) | 64.0 / 119118 | 82,440s |
| current_24h_connected | one_signal_rules | 500 | 1,500 | 233,692 | 0.17% | 37.58% | 35.79% | 81/168 (48.21%) | 23 (13.69%) | 51.0 / 119118 | 81,900s |
| current_24h_connected | motif_focused | 50 | 150 | 189,617 | 0.17% | 29.18% | 26.26% | 63/168 (37.50%) | 11 (6.55%) | 97.6 / 119119 | 81,192s |
| current_24h_connected | motif_focused | 100 | 300 | 201,398 | 0.17% | 31.86% | 29.44% | 68/168 (40.48%) | 13 (7.74%) | 55.1 / 119119 | 81,906s |
| current_24h_connected | motif_focused | 250 | 750 | 208,433 | 0.18% | 34.90% | 34.05% | 81/168 (48.21%) | 20 (11.90%) | 40.0 / 119119 | 80,820s |
| current_24h_connected | motif_focused | 500 | 1,500 | 222,377 | 0.18% | 37.49% | 36.65% | 87/168 (51.79%) | 28 (16.67%) | 38.0 / 119119 | 80,346s |
| current_24h_connected | ml_v1_score | 50 | 150 | 249,335 | 0.19% | 44.04% | 47.91% | 104/168 (61.90%) | 27 (16.07%) | 44.4 / 175585 | 67,608s |
| current_24h_connected | ml_v1_score | 100 | 300 | 250,471 | 0.21% | 47.65% | 52.24% | 108/168 (64.29%) | 35 (20.83%) | 26.0 / 175585 | 57,600s |
| current_24h_connected | ml_v1_score | 250 | 750 | 260,182 | 0.23% | 55.40% | 60.61% | 119/168 (70.83%) | 49 (29.17%) | 24.1 / 175585 | 55,872s |
| current_24h_connected | ml_v1_score | 500 | 1,500 | 272,847 | 0.26% | 64.64% | 69.41% | 125/168 (74.40%) | 61 (36.31%) | 22.0 / 175585 | 56,208s |
| current_24h_connected | ml_v3_score | 50 | 150 | 250,683 | 0.18% | 41.18% | 42.71% | 89/168 (52.98%) | 26 (15.48%) | 39.9 / 175585 | 57,618s |
| current_24h_connected | ml_v3_score | 100 | 300 | 255,634 | 0.18% | 43.03% | 44.01% | 93/168 (55.36%) | 27 (16.07%) | 37.0 / 175585 | 56,268s |
| current_24h_connected | ml_v3_score | 250 | 750 | 265,666 | 0.19% | 46.91% | 47.76% | 99/168 (58.93%) | 31 (18.45%) | 34.0 / 175585 | 62,412s |
| current_24h_connected | ml_v3_score | 500 | 1,500 | 281,026 | 0.20% | 52.91% | 53.10% | 112/168 (66.67%) | 43 (25.60%) | 30.1 / 175585 | 58,320s |
| 6h_time_buckets | two_signal_rules | 50 | 150 | 893 | 1.79% | 1.48% | 2.31% | 6/168 (3.57%) | 0 (0.00%) | 11.0 / 76 | 17,094s |
| 6h_time_buckets | two_signal_rules | 100 | 300 | 1,568 | 1.34% | 1.94% | 3.03% | 9/168 (5.36%) | 0 (0.00%) | 10.0 / 76 | 15,678s |
| 6h_time_buckets | two_signal_rules | 250 | 750 | 3,219 | 0.87% | 2.59% | 4.04% | 14/168 (8.33%) | 0 (0.00%) | 7.0 / 76 | 14,472s |
| 6h_time_buckets | two_signal_rules | 500 | 1,500 | 5,705 | 0.75% | 3.97% | 6.20% | 22/168 (13.10%) | 0 (0.00%) | 7.0 / 76 | 13,740s |
| 6h_time_buckets | one_signal_rules | 50 | 150 | 109,569 | 0.15% | 15.05% | 3.17% | 14/168 (8.33%) | 1 (0.60%) | 2163.0 / 8132 | 21,540s |
| 6h_time_buckets | one_signal_rules | 100 | 300 | 115,407 | 0.15% | 16.25% | 4.33% | 17/168 (10.12%) | 1 (0.60%) | 561.1 / 8132 | 21,540s |
| 6h_time_buckets | one_signal_rules | 250 | 750 | 119,656 | 0.15% | 16.99% | 5.34% | 21/168 (12.50%) | 1 (0.60%) | 375.8 / 8132 | 21,480s |
| 6h_time_buckets | one_signal_rules | 500 | 1,500 | 126,315 | 0.16% | 19.11% | 8.23% | 31/168 (18.45%) | 1 (0.60%) | 68.1 / 8132 | 20,460s |
| 6h_time_buckets | motif_focused | 50 | 150 | 48,155 | 0.17% | 7.76% | 2.45% | 11/168 (6.55%) | 0 (0.00%) | 445.1 / 8132 | 21,480s |
| 6h_time_buckets | motif_focused | 100 | 300 | 63,093 | 0.16% | 9.23% | 3.03% | 13/168 (7.74%) | 0 (0.00%) | 423.4 / 8132 | 21,420s |
| 6h_time_buckets | motif_focused | 250 | 750 | 97,708 | 0.17% | 15.05% | 6.35% | 23/168 (13.69%) | 1 (0.60%) | 149.5 / 8132 | 20,586s |
| 6h_time_buckets | motif_focused | 500 | 1,500 | 105,663 | 0.18% | 17.54% | 8.80% | 35/168 (20.83%) | 4 (2.38%) | 13.0 / 8132 | 18,966s |
| 6h_time_buckets | ml_v1_score | 50 | 150 | 922 | 9.87% | 8.40% | 12.27% | 45/168 (26.79%) | 3 (1.79%) | 12.1 / 71 | 12,672s |
| 6h_time_buckets | ml_v1_score | 100 | 300 | 2,077 | 6.84% | 13.11% | 18.18% | 58/168 (34.52%) | 4 (2.38%) | 12.0 / 465 | 12,780s |
| 6h_time_buckets | ml_v1_score | 250 | 750 | 8,779 | 2.61% | 21.14% | 27.71% | 79/168 (47.02%) | 15 (8.93%) | 12.1 / 3231 | 10,392s |
| 6h_time_buckets | ml_v1_score | 500 | 1,500 | 53,990 | 0.74% | 36.66% | 38.53% | 94/168 (55.95%) | 19 (11.31%) | 13.1 / 8585 | 10,620s |
| 6h_time_buckets | ml_v3_score | 50 | 150 | 2,018 | 2.48% | 4.62% | 6.06% | 14/168 (8.33%) | 1 (0.60%) | 21.2 / 332 | 11,874s |
| 6h_time_buckets | ml_v3_score | 100 | 300 | 4,118 | 1.89% | 7.20% | 8.51% | 18/168 (10.71%) | 2 (1.19%) | 23.1 / 387 | 11,646s |
| 6h_time_buckets | ml_v3_score | 250 | 750 | 19,520 | 0.76% | 13.67% | 14.14% | 35/168 (20.83%) | 3 (1.79%) | 21.0 / 8585 | 11,856s |
| 6h_time_buckets | ml_v3_score | 500 | 1,500 | 38,393 | 0.56% | 19.85% | 19.62% | 46/168 (27.38%) | 5 (2.98%) | 20.1 / 8585 | 11,700s |
| 1h_time_buckets | two_signal_rules | 50 | 150 | 377 | 3.18% | 1.11% | 1.73% | 6/168 (3.57%) | 0 (0.00%) | 4.0 / 7 | 1,386s |
| 1h_time_buckets | two_signal_rules | 100 | 300 | 747 | 2.01% | 1.39% | 2.16% | 7/168 (4.17%) | 0 (0.00%) | 4.0 / 8 | 1,440s |
| 1h_time_buckets | two_signal_rules | 250 | 750 | 1,813 | 1.21% | 2.03% | 3.17% | 9/168 (5.36%) | 0 (0.00%) | 4.0 / 12 | 1,440s |
| 1h_time_buckets | two_signal_rules | 500 | 1,500 | 3,570 | 0.87% | 2.86% | 4.47% | 13/168 (7.74%) | 0 (0.00%) | 4.0 / 19 | 1,440s |
| 1h_time_buckets | one_signal_rules | 50 | 150 | 50,517 | 0.14% | 6.37% | 0.29% | 2/168 (1.19%) | 0 (0.00%) | 797.1 / 838 | 3,540s |
| 1h_time_buckets | one_signal_rules | 100 | 300 | 75,345 | 0.14% | 9.70% | 0.43% | 2/168 (1.19%) | 0 (0.00%) | 781.1 / 838 | 3,540s |
| 1h_time_buckets | one_signal_rules | 250 | 750 | 99,860 | 0.15% | 13.48% | 1.01% | 5/168 (2.98%) | 0 (0.00%) | 477.0 / 838 | 3,540s |
| 1h_time_buckets | one_signal_rules | 500 | 1,500 | 109,820 | 0.15% | 15.05% | 2.45% | 11/168 (6.55%) | 0 (0.00%) | 98.0 / 838 | 3,540s |
| 1h_time_buckets | motif_focused | 50 | 150 | 10,645 | 0.10% | 1.02% | 0.29% | 2/168 (1.19%) | 0 (0.00%) | 101.5 / 816 | 3,540s |
| 1h_time_buckets | motif_focused | 100 | 300 | 26,527 | 0.13% | 3.23% | 0.58% | 4/168 (2.38%) | 0 (0.00%) | 440.4 / 828 | 3,540s |
| 1h_time_buckets | motif_focused | 250 | 750 | 52,766 | 0.15% | 7.39% | 1.88% | 10/168 (5.95%) | 0 (0.00%) | 102.3 / 838 | 3,540s |
| 1h_time_buckets | motif_focused | 500 | 1,500 | 61,262 | 0.18% | 10.06% | 4.62% | 21/168 (12.50%) | 2 (1.19%) | 72.0 / 838 | 3,480s |
| 1h_time_buckets | ml_v1_score | 50 | 150 | 711 | 9.56% | 6.28% | 8.95% | 45/168 (26.79%) | 2 (1.19%) | 7.0 / 71 | 1,560s |
| 1h_time_buckets | ml_v1_score | 100 | 300 | 1,269 | 8.43% | 9.88% | 13.28% | 58/168 (34.52%) | 3 (1.79%) | 8.0 / 71 | 1,560s |
| 1h_time_buckets | ml_v1_score | 250 | 750 | 3,405 | 5.26% | 16.53% | 21.65% | 77/168 (45.83%) | 10 (5.95%) | 9.0 / 88 | 1,560s |
| 1h_time_buckets | ml_v1_score | 500 | 1,500 | 7,406 | 3.81% | 26.04% | 31.46% | 92/168 (54.76%) | 14 (8.33%) | 10.1 / 474 | 1,620s |
| 1h_time_buckets | ml_v3_score | 50 | 150 | 1,580 | 2.28% | 3.32% | 4.18% | 14/168 (8.33%) | 1 (0.60%) | 21.2 / 65 | 1,740s |
| 1h_time_buckets | ml_v3_score | 100 | 300 | 3,233 | 1.86% | 5.54% | 6.06% | 18/168 (10.71%) | 1 (0.60%) | 23.1 / 73 | 1,740s |
| 1h_time_buckets | ml_v3_score | 250 | 750 | 7,652 | 1.36% | 9.60% | 10.53% | 33/168 (19.64%) | 1 (0.60%) | 20.0 / 794 | 1,740s |
| 1h_time_buckets | ml_v3_score | 500 | 1,500 | 13,553 | 1.10% | 13.76% | 14.57% | 43/168 (25.60%) | 5 (2.98%) | 19.0 / 794 | 1,680s |
| 15m_time_buckets | two_signal_rules | 50 | 150 | 252 | 3.17% | 0.74% | 1.15% | 5/168 (2.98%) | 0 (0.00%) | 3.0 / 6 | 600s |
| 15m_time_buckets | two_signal_rules | 100 | 300 | 489 | 2.66% | 1.20% | 1.88% | 6/168 (3.57%) | 0 (0.00%) | 3.0 / 6 | 540s |
| 15m_time_buckets | two_signal_rules | 250 | 750 | 1,202 | 1.58% | 1.75% | 2.74% | 8/168 (4.76%) | 0 (0.00%) | 3.0 / 6 | 540s |
| 15m_time_buckets | two_signal_rules | 500 | 1,500 | 2,407 | 0.96% | 2.12% | 3.32% | 10/168 (5.95%) | 0 (0.00%) | 3.0 / 8 | 540s |
| 15m_time_buckets | one_signal_rules | 50 | 150 | 17,047 | 0.13% | 2.03% | 0.14% | 1/168 (0.60%) | 0 (0.00%) | 206.1 / 224 | 840s |
| 15m_time_buckets | one_signal_rules | 100 | 300 | 31,672 | 0.13% | 3.69% | 0.14% | 1/168 (0.60%) | 0 (0.00%) | 205.0 / 224 | 840s |
| 15m_time_buckets | one_signal_rules | 250 | 750 | 60,988 | 0.14% | 7.94% | 0.14% | 1/168 (0.60%) | 0 (0.00%) | 198.1 / 235 | 840s |
| 15m_time_buckets | one_signal_rules | 500 | 1,500 | 80,535 | 0.14% | 10.43% | 0.14% | 1/168 (0.60%) | 0 (0.00%) | 184.1 / 235 | 840s |
| 15m_time_buckets | motif_focused | 50 | 150 | 2,628 | 0.15% | 0.37% | 0.14% | 1/168 (0.60%) | 0 (0.00%) | 24.2 / 210 | 780s |
| 15m_time_buckets | motif_focused | 100 | 300 | 7,067 | 0.14% | 0.92% | 0.43% | 3/168 (1.79%) | 0 (0.00%) | 111.1 / 224 | 840s |
| 15m_time_buckets | motif_focused | 250 | 750 | 22,357 | 0.16% | 3.23% | 1.15% | 7/168 (4.17%) | 0 (0.00%) | 133.0 / 224 | 840s |
| 15m_time_buckets | motif_focused | 500 | 1,500 | 23,640 | 0.22% | 4.89% | 3.75% | 18/168 (10.71%) | 2 (1.19%) | 23.0 / 224 | 840s |
| 15m_time_buckets | ml_v1_score | 50 | 150 | 447 | 14.54% | 6.00% | 8.66% | 45/168 (26.79%) | 2 (1.19%) | 3.0 / 32 | 546s |
| 15m_time_buckets | ml_v1_score | 100 | 300 | 809 | 12.48% | 9.33% | 12.70% | 57/168 (33.93%) | 3 (1.79%) | 4.0 / 32 | 600s |
| 15m_time_buckets | ml_v1_score | 250 | 750 | 2,127 | 8.09% | 15.88% | 20.92% | 77/168 (45.83%) | 10 (5.95%) | 5.1 / 49 | 660s |
| 15m_time_buckets | ml_v1_score | 500 | 1,500 | 4,502 | 5.91% | 24.56% | 30.01% | 91/168 (54.17%) | 13 (7.74%) | 6.0 / 132 | 720s |
| 15m_time_buckets | ml_v3_score | 50 | 150 | 845 | 3.31% | 2.59% | 3.75% | 14/168 (8.33%) | 1 (0.60%) | 12.0 / 35 | 780s |
| 15m_time_buckets | ml_v3_score | 100 | 300 | 1,724 | 2.84% | 4.52% | 5.48% | 17/168 (10.12%) | 1 (0.60%) | 12.0 / 35 | 780s |
| 15m_time_buckets | ml_v3_score | 250 | 750 | 3,694 | 2.17% | 7.39% | 9.24% | 30/168 (17.86%) | 1 (0.60%) | 10.0 / 36 | 780s |
| 15m_time_buckets | ml_v3_score | 500 | 1,500 | 7,079 | 1.68% | 10.99% | 13.13% | 41/168 (24.40%) | 3 (1.79%) | 10.0 / 40 | 780s |

## Does segmentation reduce workload without losing quality?

No bucket policy reduced transaction workload while preserving precision and all measured validation pattern/ring coverage at the same method and daily case budget.

## Candidate-pool case-size diagnostics

| Grouping | Ranker | Available cases | Candidate transactions | Case size p90 | Case size p99 | Largest case | Cases >500 rows | Cases >1,000 rows |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| current_24h_connected | two_signal_rules | 7,396 | 26,442 | 7.0 | 18.0 | 631 | 1 | 0 |
| current_24h_connected | one_signal_rules | 63,826 | 530,033 | 11.0 | 30.0 | 119,118 | 23 | 13 |
| current_24h_connected | motif_focused | 63,906 | 530,184 | 11.0 | 30.0 | 119,119 | 23 | 13 |
| current_24h_connected | ml_v1_score | 181,996 | 1,015,920 | 8.0 | 24.0 | 175,585 | 19 | 12 |
| current_24h_connected | ml_v3_score | 181,996 | 1,015,920 | 8.0 | 24.0 | 175,585 | 19 | 12 |
| 6h_time_buckets | two_signal_rules | 10,764 | 26,442 | 5.0 | 10.0 | 76 | 0 | 0 |
| 6h_time_buckets | one_signal_rules | 139,913 | 530,033 | 6.0 | 11.0 | 8,132 | 46 | 17 |
| 6h_time_buckets | motif_focused | 140,006 | 530,184 | 6.0 | 11.0 | 8,132 | 46 | 17 |
| 6h_time_buckets | ml_v1_score | 326,934 | 1,015,920 | 5.0 | 10.0 | 8,585 | 51 | 17 |
| 6h_time_buckets | ml_v3_score | 326,934 | 1,015,920 | 5.0 | 10.0 | 8,585 | 51 | 17 |
| 1h_time_buckets | two_signal_rules | 12,990 | 26,442 | 4.0 | 7.0 | 19 | 0 | 0 |
| 1h_time_buckets | one_signal_rules | 191,104 | 530,033 | 4.0 | 7.0 | 838 | 59 | 0 |
| 1h_time_buckets | motif_focused | 191,205 | 530,184 | 4.0 | 7.0 | 838 | 59 | 0 |
| 1h_time_buckets | ml_v1_score | 406,718 | 1,015,920 | 4.0 | 6.0 | 852 | 63 | 0 |
| 1h_time_buckets | ml_v3_score | 406,718 | 1,015,920 | 4.0 | 6.0 | 852 | 63 | 0 |
| 15m_time_buckets | two_signal_rules | 18,008 | 26,442 | 2.0 | 4.0 | 10 | 0 | 0 |
| 15m_time_buckets | one_signal_rules | 284,442 | 530,033 | 2.0 | 10.0 | 235 | 0 | 0 |
| 15m_time_buckets | motif_focused | 284,571 | 530,184 | 2.0 | 10.0 | 235 | 0 | 0 |
| 15m_time_buckets | ml_v1_score | 609,861 | 1,015,920 | 2.0 | 4.0 | 235 | 0 | 0 |
| 15m_time_buckets | ml_v3_score | 609,861 | 1,015,920 | 2.0 | 4.0 | 235 | 0 | 0 |

## Interpretation limits

- Time buckets intentionally split connections at fixed UTC boundaries. The 6h/1h/15m comparisons are candidate case definitions for study only.
- Validation labels were not used to pick a grouping policy. No independent confirmation is available in this experiment.
- The current 24-hour connected grouping is preserved as the baseline; all saved release statuses remain `manual_review_only`.
- A lower case count or smaller p90 does not by itself prove a better analyst workflow. Inspect transactions reviewed, maximum case size, precision, and pattern coverage together.

Protected artifacts are recorded in `hash_ledger.json`; machine-readable details are in `report.json` and `budget_summary.csv`.
