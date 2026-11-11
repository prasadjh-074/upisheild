# Connected-case workload and pattern-coverage comparison

Exploratory retrospective analysis. The temporal test split is reported for context only; it has already been examined and was not used to select ranking logic.

Cases are grouped within each UTC day and chronological split. Links are transitive across equal sender IDs or equal receiver IDs; sender and receiver roles remain separate. Case score is the maximum member transaction score.

## Train split

| Ranker | Cases/day | Selected transactions | Mean tx/case | P90 tx/case | Precision | Recall | Pattern recall | Rings any | Fully covered rings | Repeat cases |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| two_signal_rules | 50 | 193,493 | 645.0 | 224 | 0.131% | 11.06% | 5.10% | 31/199 (15.58%) | 5/104 (4.81%) | 179 (59.7%) |
| two_signal_rules | 100 | 196,614 | 327.7 | 48 | 0.138% | 11.80% | 6.54% | 37/199 (18.59%) | 5/104 (4.81%) | 360 (60.0%) |
| two_signal_rules | 250 | 205,096 | 136.7 | 25 | 0.141% | 12.63% | 8.16% | 48/199 (24.12%) | 5/104 (4.81%) | 874 (58.3%) |
| two_signal_rules | 500 | 214,949 | 77.8 | 21 | 0.142% | 13.32% | 9.52% | 56/199 (28.14%) | 5/104 (4.81%) | 1,602 (58.0%) |
| one_signal_rules | 50 | 1,037,650 | 3458.8 | 688 | 0.076% | 34.26% | 27.61% | 98/199 (49.25%) | 15/104 (14.42%) | 206 (68.7%) |
| one_signal_rules | 100 | 1,045,007 | 1741.7 | 100 | 0.077% | 34.87% | 28.21% | 98/199 (49.25%) | 15/104 (14.42%) | 418 (69.7%) |
| one_signal_rules | 250 | 1,062,242 | 708.2 | 58 | 0.079% | 36.31% | 29.57% | 103/199 (51.76%) | 15/104 (14.42%) | 1,067 (71.1%) |
| one_signal_rules | 500 | 1,083,166 | 361.1 | 44 | 0.085% | 40.18% | 34.83% | 112/199 (56.28%) | 20/104 (19.23%) | 2,184 (72.8%) |
| motif_focused | 50 | 1,019,100 | 3397.0 | 455 | 0.077% | 34.22% | 28.89% | 101/199 (50.75%) | 17/104 (16.35%) | 241 (80.3%) |
| motif_focused | 100 | 1,029,983 | 1716.6 | 46 | 0.079% | 35.39% | 30.93% | 104/199 (52.26%) | 17/104 (16.35%) | 479 (79.8%) |
| motif_focused | 250 | 1,041,408 | 694.3 | 29 | 0.081% | 36.57% | 32.80% | 107/199 (53.77%) | 17/104 (16.35%) | 1,206 (80.4%) |
| motif_focused | 500 | 1,062,224 | 354.1 | 26 | 0.083% | 38.27% | 35.43% | 115/199 (57.79%) | 19/104 (18.27%) | 2,373 (79.1%) |
| ml_v1_score | 50 | 1,566,294 | 5221.0 | 38 | 0.076% | 51.89% | 54.55% | 148/199 (74.37%) | 33/104 (31.73%) | 227 (75.7%) |
| ml_v1_score | 100 | 1,570,185 | 2617.0 | 28 | 0.081% | 55.33% | 58.71% | 155/199 (77.89%) | 35/104 (33.65%) | 453 (75.5%) |
| ml_v1_score | 250 | 1,597,692 | 1065.1 | 25 | 0.089% | 62.21% | 65.93% | 166/199 (83.42%) | 37/104 (35.58%) | 1,107 (73.8%) |
| ml_v1_score | 500 | 1,614,919 | 538.3 | 22 | 0.100% | 70.18% | 74.09% | 175/199 (87.94%) | 46/104 (44.23%) | 2,223 (74.1%) |
| ml_v3_score | 50 | 1,565,230 | 5217.4 | 46 | 0.067% | 45.41% | 44.01% | 127/199 (63.82%) | 17/104 (16.35%) | 230 (76.7%) |
| ml_v3_score | 100 | 1,579,616 | 2632.7 | 39 | 0.071% | 48.54% | 47.32% | 132/199 (66.33%) | 17/104 (16.35%) | 439 (73.2%) |
| ml_v3_score | 250 | 1,609,374 | 1072.9 | 33 | 0.080% | 55.94% | 56.07% | 139/199 (69.85%) | 23/104 (22.12%) | 1,139 (75.9%) |
| ml_v3_score | 500 | 1,629,440 | 543.1 | 30 | 0.086% | 61.04% | 60.24% | 151/199 (75.88%) | 29/104 (27.88%) | 2,289 (76.3%) |

## Validation split

| Ranker | Cases/day | Selected transactions | Mean tx/case | P90 tx/case | Precision | Recall | Pattern recall | Rings any | Fully covered rings | Repeat cases |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| two_signal_rules | 50 | 2,936 | 19.6 | 25 | 0.988% | 2.68% | 4.18% | 11/168 (6.55%) | 0/16 (0.00%) | 34 (22.7%) |
| two_signal_rules | 100 | 4,028 | 13.4 | 19 | 0.919% | 3.42% | 5.34% | 15/168 (8.93%) | 0/16 (0.00%) | 80 (26.7%) |
| two_signal_rules | 250 | 6,684 | 8.9 | 15 | 0.823% | 5.08% | 7.94% | 21/168 (12.50%) | 0/16 (0.00%) | 231 (30.8%) |
| two_signal_rules | 500 | 10,040 | 6.7 | 13 | 0.608% | 5.63% | 8.80% | 23/168 (13.69%) | 0/16 (0.00%) | 478 (31.9%) |
| one_signal_rules | 50 | 204,433 | 1362.9 | 911 | 0.168% | 31.67% | 27.71% | 69/168 (41.07%) | 5/16 (31.25%) | 49 (32.7%) |
| one_signal_rules | 100 | 209,044 | 696.8 | 93 | 0.174% | 33.52% | 30.45% | 70/168 (41.67%) | 5/16 (31.25%) | 91 (30.3%) |
| one_signal_rules | 250 | 219,771 | 293.0 | 64 | 0.174% | 35.36% | 32.90% | 73/168 (43.45%) | 5/16 (31.25%) | 237 (31.6%) |
| one_signal_rules | 500 | 233,692 | 155.8 | 51 | 0.174% | 37.58% | 35.79% | 81/168 (48.21%) | 7/16 (43.75%) | 523 (34.9%) |
| motif_focused | 50 | 187,408 | 1249.4 | 81 | 0.169% | 29.18% | 26.41% | 63/168 (37.50%) | 4/16 (25.00%) | 32 (21.3%) |
| motif_focused | 100 | 199,191 | 664.0 | 54 | 0.174% | 32.04% | 29.87% | 69/168 (41.07%) | 4/16 (25.00%) | 77 (25.7%) |
| motif_focused | 250 | 206,217 | 275.0 | 40 | 0.183% | 34.90% | 34.20% | 81/168 (48.21%) | 6/16 (37.50%) | 231 (30.8%) |
| motif_focused | 500 | 222,593 | 148.4 | 38 | 0.184% | 37.86% | 37.23% | 89/168 (52.98%) | 9/16 (56.25%) | 452 (30.1%) |
| ml_v1_score | 50 | 249,335 | 1662.2 | 44 | 0.191% | 44.04% | 47.91% | 104/168 (61.90%) | 4/16 (25.00%) | 22 (14.7%) |
| ml_v1_score | 100 | 250,471 | 834.9 | 26 | 0.206% | 47.65% | 52.24% | 108/168 (64.29%) | 4/16 (25.00%) | 35 (11.7%) |
| ml_v1_score | 250 | 260,182 | 346.9 | 24 | 0.231% | 55.40% | 60.61% | 119/168 (70.83%) | 7/16 (43.75%) | 88 (11.7%) |
| ml_v1_score | 500 | 272,847 | 181.9 | 22 | 0.257% | 64.64% | 69.41% | 125/168 (74.40%) | 8/16 (50.00%) | 181 (12.1%) |
| ml_v3_score | 50 | 250,683 | 1671.2 | 40 | 0.178% | 41.18% | 42.71% | 89/168 (52.98%) | 4/16 (25.00%) | 19 (12.7%) |
| ml_v3_score | 100 | 255,634 | 852.1 | 37 | 0.182% | 43.03% | 44.01% | 93/168 (55.36%) | 4/16 (25.00%) | 35 (11.7%) |
| ml_v3_score | 250 | 265,666 | 354.2 | 34 | 0.191% | 46.91% | 47.76% | 99/168 (58.93%) | 4/16 (25.00%) | 92 (12.3%) |
| ml_v3_score | 500 | 281,026 | 187.4 | 30 | 0.204% | 52.91% | 53.10% | 112/168 (66.67%) | 7/16 (43.75%) | 168 (11.2%) |

## Test split

| Ranker | Cases/day | Selected transactions | Mean tx/case | P90 tx/case | Precision | Recall | Pattern recall | Rings any | Fully covered rings | Repeat cases |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| two_signal_rules | 50 | 86,004 | 494.3 | 494 | 0.241% | 11.52% | 7.39% | 31/192 (16.15%) | 4/95 (4.21%) | 52 (29.9%) |
| two_signal_rules | 100 | 87,001 | 268.5 | 42 | 0.245% | 11.85% | 7.84% | 35/192 (18.23%) | 4/95 (4.21%) | 98 (30.2%) |
| two_signal_rules | 250 | 89,356 | 115.4 | 19 | 0.260% | 12.91% | 9.26% | 36/192 (18.75%) | 5/95 (5.26%) | 225 (29.1%) |
| two_signal_rules | 500 | 92,460 | 60.7 | 13 | 0.269% | 13.86% | 10.53% | 41/192 (21.35%) | 5/95 (5.26%) | 455 (29.9%) |
| one_signal_rules | 50 | 278,119 | 832.7 | 120 | 0.259% | 40.12% | 43.39% | 108/192 (56.25%) | 4/95 (4.21%) | 181 (54.2%) |
| one_signal_rules | 100 | 280,994 | 524.2 | 56 | 0.272% | 42.57% | 46.53% | 112/192 (58.33%) | 4/95 (4.21%) | 255 (47.6%) |
| one_signal_rules | 250 | 288,476 | 292.6 | 48 | 0.275% | 44.13% | 47.95% | 117/192 (60.94%) | 7/95 (7.37%) | 398 (40.4%) |
| one_signal_rules | 500 | 298,070 | 171.7 | 38 | 0.280% | 46.47% | 50.26% | 120/192 (62.50%) | 8/95 (8.42%) | 635 (36.6%) |
| motif_focused | 50 | 273,319 | 818.3 | 30 | 0.238% | 36.23% | 38.61% | 108/192 (56.25%) | 7/95 (7.37%) | 172 (51.5%) |
| motif_focused | 100 | 276,713 | 515.3 | 28 | 0.275% | 42.40% | 46.68% | 116/192 (60.42%) | 7/95 (7.37%) | 257 (47.9%) |
| motif_focused | 250 | 280,806 | 284.5 | 24 | 0.276% | 43.18% | 47.65% | 118/192 (61.46%) | 7/95 (7.37%) | 405 (41.0%) |
| motif_focused | 500 | 288,915 | 166.3 | 21 | 0.286% | 46.02% | 51.31% | 121/192 (63.02%) | 8/95 (8.42%) | 642 (37.0%) |
| ml_v1_score | 50 | 388,257 | 1109.3 | 13 | 0.236% | 50.97% | 58.18% | 142/192 (73.96%) | 9/95 (9.47%) | 197 (56.3%) |
| ml_v1_score | 100 | 401,971 | 690.7 | 13 | 0.269% | 60.21% | 69.16% | 150/192 (78.12%) | 21/95 (22.11%) | 287 (49.3%) |
| ml_v1_score | 250 | 406,037 | 385.2 | 14 | 0.295% | 66.72% | 77.00% | 159/192 (82.81%) | 29/95 (30.53%) | 373 (35.4%) |
| ml_v1_score | 500 | 411,366 | 228.0 | 14 | 0.306% | 70.01% | 79.84% | 160/192 (83.33%) | 32/95 (33.68%) | 480 (26.6%) |
| ml_v3_score | 50 | 393,297 | 1123.7 | 22 | 0.236% | 51.64% | 58.63% | 139/192 (72.40%) | 8/95 (8.42%) | 198 (56.6%) |
| ml_v3_score | 100 | 395,666 | 679.8 | 24 | 0.265% | 58.43% | 66.99% | 149/192 (77.60%) | 16/95 (16.84%) | 281 (48.3%) |
| ml_v3_score | 250 | 402,811 | 382.2 | 24 | 0.283% | 63.49% | 72.37% | 152/192 (79.17%) | 20/95 (21.05%) | 366 (34.7%) |
| ml_v3_score | 500 | 420,034 | 232.8 | 24 | 0.295% | 69.00% | 76.03% | 157/192 (81.77%) | 26/95 (27.37%) | 489 (27.1%) |

## Validation pattern recall by pattern type

Values are selected labeled pattern transactions divided by listed pattern transactions of that type in validation.

### two_signal_rules

| Pattern type | 50 cases/day | 100 cases/day | 250 cases/day | 500 cases/day |
|---|---:|---:|---:|---:|
| BIPARTITE | 2.00% | 4.00% | 4.00% | 4.00% |
| CYCLE | 0.00% | 0.00% | 3.08% | 6.15% |
| FAN-IN | 0.00% | 0.00% | 0.00% | 0.00% |
| FAN-OUT | 23.08% | 24.62% | 35.38% | 35.38% |
| GATHER-SCATTER | 12.00% | 12.00% | 19.00% | 21.00% |
| RANDOM | 0.00% | 4.44% | 4.44% | 4.44% |
| SCATTER-GATHER | 0.00% | 1.36% | 1.36% | 2.04% |
| STACK | 0.64% | 1.91% | 3.18% | 3.82% |

### one_signal_rules

| Pattern type | 50 cases/day | 100 cases/day | 250 cases/day | 500 cases/day |
|---|---:|---:|---:|---:|
| BIPARTITE | 22.00% | 22.00% | 22.00% | 22.00% |
| CYCLE | 15.38% | 15.38% | 15.38% | 21.54% |
| FAN-IN | 18.75% | 18.75% | 18.75% | 23.44% |
| FAN-OUT | 53.85% | 53.85% | 60.00% | 64.62% |
| GATHER-SCATTER | 23.00% | 25.00% | 28.00% | 34.00% |
| RANDOM | 20.00% | 20.00% | 22.22% | 22.22% |
| SCATTER-GATHER | 37.41% | 47.62% | 51.70% | 51.70% |
| STACK | 23.57% | 24.84% | 26.75% | 29.30% |

### motif_focused

| Pattern type | 50 cases/day | 100 cases/day | 250 cases/day | 500 cases/day |
|---|---:|---:|---:|---:|
| BIPARTITE | 20.00% | 22.00% | 22.00% | 22.00% |
| CYCLE | 12.31% | 13.85% | 20.00% | 26.15% |
| FAN-IN | 14.06% | 14.06% | 17.19% | 25.00% |
| FAN-OUT | 44.62% | 58.46% | 63.08% | 64.62% |
| GATHER-SCATTER | 21.00% | 28.00% | 43.00% | 43.00% |
| RANDOM | 20.00% | 20.00% | 24.44% | 26.67% |
| SCATTER-GATHER | 40.14% | 42.86% | 42.86% | 48.98% |
| STACK | 24.20% | 25.48% | 28.03% | 28.66% |

### ml_v1_score

| Pattern type | 50 cases/day | 100 cases/day | 250 cases/day | 500 cases/day |
|---|---:|---:|---:|---:|
| BIPARTITE | 38.00% | 38.00% | 52.00% | 62.00% |
| CYCLE | 49.23% | 52.31% | 58.46% | 61.54% |
| FAN-IN | 28.12% | 28.12% | 35.94% | 56.25% |
| FAN-OUT | 53.85% | 56.92% | 73.85% | 76.92% |
| GATHER-SCATTER | 49.00% | 56.00% | 66.00% | 79.00% |
| RANDOM | 51.11% | 57.78% | 64.44% | 71.11% |
| SCATTER-GATHER | 67.35% | 75.51% | 80.27% | 85.71% |
| STACK | 36.31% | 38.85% | 45.86% | 55.41% |

### ml_v3_score

| Pattern type | 50 cases/day | 100 cases/day | 250 cases/day | 500 cases/day |
|---|---:|---:|---:|---:|
| BIPARTITE | 30.00% | 32.00% | 32.00% | 36.00% |
| CYCLE | 35.38% | 38.46% | 38.46% | 46.15% |
| FAN-IN | 43.75% | 43.75% | 59.38% | 62.50% |
| FAN-OUT | 50.77% | 50.77% | 53.85% | 70.77% |
| GATHER-SCATTER | 35.00% | 38.00% | 41.00% | 46.00% |
| RANDOM | 40.00% | 40.00% | 44.44% | 51.11% |
| SCATTER-GATHER | 65.99% | 67.35% | 72.79% | 78.91% |
| STACK | 29.94% | 30.57% | 31.21% | 31.21% |

## Validation comparison to the two-signal baseline

No tested method improved pattern-transaction recall or ring coverage over the two-signal baseline at the same configured case budget while maintaining labeled transaction precision on validation.
The comparison is descriptive development evidence. It does not establish independent confirmation or authorize changing a release threshold.

## Scope and caveats

- The rule and motif candidate pools are based on the isolated event-time v3 one/two-signal replay and the existing production M6 streaming flags. The v1/v3 model rankers use all transactions as candidate cases.
- `motif_focused` ranks existing motif/rule outputs with a fixed label-free code priority; it does not add a dedicated detector for every supplied pattern class.
- Pattern coverage is conditional on the 3,209 exact-joined transactions listed in `HI-Small_Patterns.txt`; it is not full-population AML recall.
- Existing train/validation/test labels and pattern rows have been examined. Test values are retrospective and cannot confirm generalization.
- Model and detector outputs remain manual-review-only. This comparison does not promote a model or threshold.
- Full per-pattern-type metrics, hashes, and split details are in `case_workload_metrics.json`.
