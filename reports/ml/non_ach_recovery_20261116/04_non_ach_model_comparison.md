# Non-ACH model and threshold comparison

All cutoffs were selected on validation with at least 20 candidates, prior to new-model historical scoring. ACH uses frozen Phase4 at0.09536953007773108 throughout. These are unconstrained eligibility results; section05 applies the actual daily review budget. Historical labels have already been examined. No new independent confirmation is claimed.

## Bounded fits

| Candidate | Training rows | Positive labels | Best iteration | Fit + validation seconds | Conditional nonACH validation AP |
|---|---:|---:|---:|---:|---:|
| A_nonACH | 2708207 | 392 | 148 | 100.18 | 0.002697 |
| B_nonACH_weight3 | 2708207 | 392 | 12 | 35.47 | 0.001655 |

A uses unit weight, B differs only by positive weight 3. Both reuse the148-column train-fitted preprocessing and all legitimate nonACH rows; no sampling or new model features. Training plan, decision and input hashes were recorded first. The frozen ACH scorer and November16 ensemble are reference controls.

## Eligibility confusion counts

| Method | Period | Group | Rows | Positives | TP | FP | FN | TN | Precision | Recall | F1 | AP | FP/TP |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| frozen_Phase4 | validation | Cheque | 418777 | 59 | 36 | 29314 | 23 | 389404 | 0.123% | 61.017% | 0.245% | 0.001000 | 814.277778 |
| frozen_Phase4 | validation | Credit Card | 296572 | 57 | 3 | 1263 | 54 | 295252 | 0.237% | 5.263% | 0.454% | 0.001711 | 421.000000 |
| frozen_Phase4 | validation | nonACH | 892986 | 158 | 43 | 30951 | 115 | 861877 | 0.139% | 27.215% | 0.276% | 0.001373 | 719.790698 |
| frozen_Phase4 | validation | ACH | 122934 | 925 | 466 | 256 | 459 | 121753 | 64.543% | 50.378% | 56.588% | 0.543789 | 0.549356 |
| frozen_Phase4 | validation | all | 1015920 | 1083 | 509 | 31207 | 574 | 983630 | 1.605% | 46.999% | 3.104% | 0.465966 | 61.310413 |
| frozen_Phase4 | validation | ordinary | 1015920 | 1083 | 509 | 31207 | 574 | 983630 | 1.605% | 46.999% | 3.104% | 0.465966 | 61.310413 |
| frozen_Phase4 | validation | late | 0 | — | — | — | — | — | undefined | undefined | undefined | undefined | undefined |
| November16_ensemble | validation | Cheque | 418777 | 59 | 1 | 449 | 58 | 418269 | 0.222% | 1.695% | 0.393% | 0.001092 | 449.000000 |
| November16_ensemble | validation | Credit Card | 296572 | 57 | 3 | 1079 | 54 | 295436 | 0.277% | 5.263% | 0.527% | 0.001725 | 359.666667 |
| November16_ensemble | validation | nonACH | 892986 | 158 | 11 | 3728 | 147 | 889100 | 0.294% | 6.962% | 0.565% | 0.001507 | 338.909091 |
| November16_ensemble | validation | ACH | 122934 | 925 | 466 | 256 | 459 | 121753 | 64.543% | 50.378% | 56.588% | 0.543789 | 0.549356 |
| November16_ensemble | validation | all | 1015920 | 1083 | 477 | 3984 | 606 | 1010853 | 10.693% | 44.044% | 17.208% | 0.465994 | 8.352201 |
| November16_ensemble | validation | ordinary | 1015920 | 1083 | 477 | 3984 | 606 | 1010853 | 10.693% | 44.044% | 17.208% | 0.465994 | 8.352201 |
| November16_ensemble | validation | late | 0 | — | — | — | — | — | undefined | undefined | undefined | undefined | undefined |
| A_nonACH | validation | Cheque | 418777 | 59 | 46 | 38117 | 13 | 380601 | 0.121% | 77.966% | 0.241% | 0.000957 | 828.630435 |
| A_nonACH | validation | Credit Card | 296572 | 57 | 17 | 7757 | 40 | 288758 | 0.219% | 29.825% | 0.434% | 0.001826 | 456.294118 |
| A_nonACH | validation | nonACH | 892986 | 158 | 92 | 65409 | 66 | 827419 | 0.140% | 58.228% | 0.280% | 0.002697 | 710.967391 |
| A_nonACH | validation | ACH | 122934 | 925 | 466 | 256 | 459 | 121753 | 64.543% | 50.378% | 56.588% | 0.543789 | 0.549356 |
| A_nonACH | validation | all | 1015920 | 1083 | 558 | 65665 | 525 | 949172 | 0.843% | 51.524% | 1.658% | 0.466031 | 117.679211 |
| A_nonACH | validation | ordinary | 1015920 | 1083 | 558 | 65665 | 525 | 949172 | 0.843% | 51.524% | 1.658% | 0.466031 | 117.679211 |
| A_nonACH | validation | late | 0 | — | — | — | — | — | undefined | undefined | undefined | undefined | undefined |
| B_nonACH_weight3 | validation | Cheque | 418777 | 59 | 1 | 98 | 58 | 418620 | 1.010% | 1.695% | 1.266% | 0.001160 | 98.000000 |
| B_nonACH_weight3 | validation | Credit Card | 296572 | 57 | 3 | 185 | 54 | 296330 | 1.596% | 5.263% | 2.449% | 0.002678 | 61.666667 |
| B_nonACH_weight3 | validation | nonACH | 892986 | 158 | 41 | 21240 | 117 | 871588 | 0.193% | 25.949% | 0.382% | 0.001655 | 518.048780 |
| B_nonACH_weight3 | validation | ACH | 122934 | 925 | 466 | 256 | 459 | 121753 | 64.543% | 50.378% | 56.588% | 0.543789 | 0.549356 |
| B_nonACH_weight3 | validation | all | 1015920 | 1083 | 507 | 21496 | 576 | 993341 | 2.304% | 46.814% | 4.392% | 0.465913 | 42.398422 |
| B_nonACH_weight3 | validation | ordinary | 1015920 | 1083 | 507 | 21496 | 576 | 993341 | 2.304% | 46.814% | 4.392% | 0.465913 | 42.398422 |
| B_nonACH_weight3 | validation | late | 0 | — | — | — | — | — | undefined | undefined | undefined | undefined | undefined |
| frozen_Phase4 | historical | Cheque | 411289 | 71 | 32 | 22542 | 39 | 388676 | 0.142% | 45.070% | 0.283% | 0.001341 | 704.437500 |
| frozen_Phase4 | historical | Credit Card | 291457 | 38 | 5 | 2060 | 33 | 289359 | 0.242% | 13.158% | 0.476% | 0.001673 | 412.000000 |
| frozen_Phase4 | historical | nonACH | 876355 | 144 | 38 | 25543 | 106 | 850668 | 0.149% | 26.389% | 0.295% | 0.001310 | 672.184211 |
| frozen_Phase4 | historical | ACH | 139209 | 1653 | 907 | 449 | 746 | 137107 | 66.888% | 54.870% | 60.286% | 0.601030 | 0.495039 |
| frozen_Phase4 | historical | all | 1015564 | 1797 | 945 | 25992 | 852 | 987775 | 3.508% | 52.588% | 6.578% | 0.553963 | 27.504762 |
| frozen_Phase4 | historical | ordinary | 1014456 | 1142 | 518 | 25963 | 624 | 987351 | 1.956% | 45.359% | 3.750% | 0.418925 | 50.121622 |
| frozen_Phase4 | historical | late | 1108 | 655 | 427 | 29 | 228 | 424 | 93.640% | 65.191% | 76.868% | 0.940940 | 0.067916 |
| November16_ensemble | historical | Cheque | 411289 | 71 | 0 | 836 | 71 | 410382 | 0.000% | 0.000% | 0.000% | 0.001287 | undefined |
| November16_ensemble | historical | Credit Card | 291457 | 38 | 4 | 1935 | 34 | 289484 | 0.206% | 10.526% | 0.405% | 0.001547 | 483.750000 |
| November16_ensemble | historical | nonACH | 876355 | 144 | 10 | 6034 | 134 | 870177 | 0.165% | 6.944% | 0.323% | 0.001271 | 603.400000 |
| November16_ensemble | historical | ACH | 139209 | 1653 | 907 | 449 | 746 | 137107 | 66.888% | 54.870% | 60.286% | 0.601030 | 0.495039 |
| November16_ensemble | historical | all | 1015564 | 1797 | 917 | 6483 | 880 | 1007284 | 12.392% | 51.029% | 19.941% | 0.553851 | 7.069793 |
| November16_ensemble | historical | ordinary | 1014456 | 1142 | 490 | 6454 | 652 | 1006860 | 7.056% | 42.907% | 12.120% | 0.418826 | 13.171429 |
| November16_ensemble | historical | late | 1108 | 655 | 427 | 29 | 228 | 424 | 93.640% | 65.191% | 76.868% | 0.940940 | 0.067916 |
| A_nonACH | historical | Cheque | 411289 | 71 | 48 | 32364 | 23 | 378854 | 0.148% | 67.606% | 0.296% | 0.001587 | 674.250000 |
| A_nonACH | historical | Credit Card | 291457 | 38 | 11 | 9687 | 27 | 281732 | 0.113% | 28.947% | 0.226% | 0.001711 | 880.636364 |
| A_nonACH | historical | nonACH | 876355 | 144 | 80 | 59866 | 64 | 816345 | 0.133% | 55.556% | 0.266% | 0.001417 | 748.325000 |
| A_nonACH | historical | ACH | 139209 | 1653 | 907 | 449 | 746 | 137107 | 66.888% | 54.870% | 60.286% | 0.601030 | 0.495039 |
| A_nonACH | historical | all | 1015564 | 1797 | 987 | 60315 | 810 | 953452 | 1.610% | 54.925% | 3.128% | 0.554044 | 61.109422 |
| A_nonACH | historical | ordinary | 1014456 | 1142 | 560 | 60286 | 582 | 953028 | 0.920% | 49.037% | 1.807% | 0.419000 | 107.653571 |
| A_nonACH | historical | late | 1108 | 655 | 427 | 29 | 228 | 424 | 93.640% | 65.191% | 76.868% | 0.940940 | 0.067916 |
| B_nonACH_weight3 | historical | Cheque | 411289 | 71 | 28 | 14988 | 43 | 396230 | 0.186% | 39.437% | 0.371% | 0.001945 | 535.285714 |
| B_nonACH_weight3 | historical | Credit Card | 291457 | 38 | 11 | 9360 | 27 | 282059 | 0.117% | 28.947% | 0.234% | 0.001237 | 850.909091 |
| B_nonACH_weight3 | historical | nonACH | 876355 | 144 | 64 | 43351 | 80 | 832860 | 0.147% | 44.444% | 0.294% | 0.001499 | 677.359375 |
| B_nonACH_weight3 | historical | ACH | 139209 | 1653 | 907 | 449 | 746 | 137107 | 66.888% | 54.870% | 60.286% | 0.601030 | 0.495039 |
| B_nonACH_weight3 | historical | all | 1015564 | 1797 | 971 | 43800 | 826 | 969967 | 2.169% | 54.035% | 4.170% | 0.554024 | 45.108136 |
| B_nonACH_weight3 | historical | ordinary | 1014456 | 1142 | 544 | 43771 | 598 | 969543 | 1.228% | 47.636% | 2.393% | 0.418978 | 80.461397 |
| B_nonACH_weight3 | historical | late | 1108 | 655 | 427 | 29 | 228 | 424 | 93.640% | 65.191% | 76.868% | 0.940940 | 0.067916 |

Each format uses its own validation-selected cutoff; exact values appear in threshold_lock.json and targeted_threshold_lock.json. The0.5 threshold inside binary eligibility metric records applies to the emitted indicator, not to raw model probabilities. AP uses raw scores. ACH scores are the unchanged frozen scorer for every routed method; pooled/all AP combines uncalibrated component scores and is descriptive, not a deployable ranking contract.

## Uncertainty, overlap and stability

model_comparison.json includes Wilson95% intervals, complete confusion counts for every format, score quantiles by class, daily AP, ordinary/late results, and nonACH Brier/log-loss measurements. These intervals assume independent Bernoulli observations; shared senders/scenarios and few positive days weaken that assumption. Wire/Reinvestment recall and AP are undefined without positive examples. Scores are not calibrated account probabilities.

| Candidate | Period | Format | Label | Min | Q25 | Median | Q75 | Q90 | Q99 | Max |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| frozen_Phase4 | validation | Cheque | 0 | 3.177278e-07 | 3.917418e-06 | 9.682635e-06 | 2.905168e-05 | 0.0007510915 | 0.00225204 | 0.02919255 |
| frozen_Phase4 | validation | Cheque | 1 | 3.132828e-05 | 0.0007600244 | 0.001143888 | 0.001459786 | 0.001667685 | 0.002356229 | 0.002417804 |
| frozen_Phase4 | validation | Credit Card | 0 | 2.844591e-07 | 3.353338e-06 | 8.304888e-06 | 2.487477e-05 | 0.0004706338 | 0.002097017 | 0.01303058 |
| frozen_Phase4 | validation | Credit Card | 1 | 0.0002928662 | 0.0008587709 | 0.00117092 | 0.001362137 | 0.001788174 | 0.002682316 | 0.002816905 |
| November16_ensemble | validation | Cheque | 0 | 2.469325e-07 | 2.42557e-06 | 6.206361e-06 | 2.108967e-05 | 0.0006240186 | 0.002328246 | 0.03823568 |
| November16_ensemble | validation | Cheque | 1 | 2.382851e-05 | 0.0006307355 | 0.0009331237 | 0.001409807 | 0.001872208 | 0.003666779 | 0.004542975 |
| November16_ensemble | validation | Credit Card | 0 | 2.438793e-07 | 2.088104e-06 | 5.039622e-06 | 1.602191e-05 | 0.0003969485 | 0.002153555 | 0.01799033 |
| November16_ensemble | validation | Credit Card | 1 | 0.0003540092 | 0.0006865186 | 0.0008678033 | 0.001328139 | 0.001737016 | 0.003338451 | 0.003751192 |
| A_nonACH | validation | Cheque | 0 | 2.733067e-06 | 5.413774e-06 | 7.130266e-06 | 1.151741e-05 | 0.0009096644 | 0.002012492 | 0.005909425 |
| A_nonACH | validation | Cheque | 1 | 1.565234e-05 | 0.001018318 | 0.001133107 | 0.001407779 | 0.001763356 | 0.002127746 | 0.002231115 |
| A_nonACH | validation | Credit Card | 0 | 2.444475e-06 | 4.82888e-06 | 6.098322e-06 | 9.337884e-06 | 0.0006133275 | 0.001887672 | 0.006069684 |
| A_nonACH | validation | Credit Card | 1 | 0.0003729999 | 0.0009747272 | 0.001160761 | 0.001550275 | 0.00168601 | 0.002070717 | 0.00211825 |
| B_nonACH_weight3 | validation | Cheque | 0 | 8.58636e-05 | 8.58636e-05 | 8.58636e-05 | 8.790455e-05 | 0.001771188 | 0.002478123 | 0.002553782 |
| B_nonACH_weight3 | validation | Cheque | 1 | 8.58636e-05 | 0.001684353 | 0.002109515 | 0.002304149 | 0.002478123 | 0.0025099 | 0.002553782 |
| B_nonACH_weight3 | validation | Credit Card | 0 | 8.58636e-05 | 8.58636e-05 | 8.58636e-05 | 8.58636e-05 | 0.001183285 | 0.002552349 | 0.002553782 |
| B_nonACH_weight3 | validation | Credit Card | 1 | 0.0009245216 | 0.002054357 | 0.002228781 | 0.002412566 | 0.002552349 | 0.002553782 | 0.002553782 |
| frozen_Phase4 | historical | Cheque | 0 | 2.873762e-07 | 4.639544e-06 | 1.25538e-05 | 3.198591e-05 | 0.0004782713 | 0.002406893 | 0.02295196 |
| frozen_Phase4 | historical | Cheque | 1 | 4.211997e-05 | 0.0006588372 | 0.001032525 | 0.001472817 | 0.00175366 | 0.003367626 | 0.003467772 |
| frozen_Phase4 | historical | Credit Card | 0 | 2.271377e-07 | 3.969886e-06 | 1.112008e-05 | 2.83581e-05 | 0.0001737904 | 0.002244268 | 0.02198839 |
| frozen_Phase4 | historical | Credit Card | 1 | 0.0003397206 | 0.0007235766 | 0.001036434 | 0.001758632 | 0.002607272 | 0.003694441 | 0.003923102 |
| November16_ensemble | historical | Cheque | 0 | 2.111709e-07 | 2.878555e-06 | 8.523828e-06 | 2.388765e-05 | 0.0004261881 | 0.002620152 | 0.02352043 |
| November16_ensemble | historical | Cheque | 1 | 2.535285e-05 | 0.0005908607 | 0.0009014481 | 0.001398062 | 0.001834131 | 0.003570274 | 0.004314691 |
| November16_ensemble | historical | Credit Card | 0 | 2.538125e-07 | 2.454635e-06 | 6.840867e-06 | 1.869062e-05 | 0.0001848439 | 0.002451083 | 0.02732237 |
| November16_ensemble | historical | Credit Card | 1 | 0.0002034771 | 0.0006223965 | 0.0007222418 | 0.001464709 | 0.002461779 | 0.005838807 | 0.006652658 |
| A_nonACH | historical | Cheque | 0 | 2.785215e-06 | 5.594892e-06 | 7.640753e-06 | 1.356762e-05 | 0.0006877873 | 0.002377233 | 0.007145982 |
| A_nonACH | historical | Cheque | 1 | 1.096137e-05 | 0.0009180954 | 0.001289249 | 0.001817427 | 0.002272505 | 0.003464335 | 0.004094311 |
| A_nonACH | historical | Credit Card | 0 | 2.637688e-06 | 4.981041e-06 | 6.46296e-06 | 1.163396e-05 | 6.317751e-05 | 0.002235011 | 0.006484704 |
| A_nonACH | historical | Credit Card | 1 | 0.0005454338 | 0.0008230973 | 0.001190033 | 0.00159306 | 0.002401105 | 0.004064258 | 0.004636864 |
| B_nonACH_weight3 | historical | Cheque | 0 | 8.58636e-05 | 8.58636e-05 | 8.58636e-05 | 8.790455e-05 | 0.001340518 | 0.00277002 | 0.002883548 |
| B_nonACH_weight3 | historical | Cheque | 1 | 8.58636e-05 | 0.001697936 | 0.002304149 | 0.002711219 | 0.002799718 | 0.002883548 | 0.002883548 |
| B_nonACH_weight3 | historical | Credit Card | 0 | 8.58636e-05 | 8.58636e-05 | 8.58636e-05 | 8.58636e-05 | 0.0001270986 | 0.002793513 | 0.002883548 |
| B_nonACH_weight3 | historical | Credit Card | 1 | 0.0007277714 | 0.001653523 | 0.002148025 | 0.00257031 | 0.002777068 | 0.002883548 | 0.002883548 |

![Score overlap](figures/score_overlap.png)

Positive rows tend toward higher scores, but the legitimate upper tail overlaps their score range. At natural prevalence, that tail creates thousands of false alarms. Modest conditional AP changes did not translate to useful first-arrival review admissions. No method or threshold was selected using historical comparisons.

## Shortcut and leakage investigation

Top training gain predictors are sender outbound counts and distinct outbound peers, plus amounts, currencies and repeated pairs. No account identifiers, timestamps, labels or source positions are predictors. Gain importance is a model-dependence diagnostic, not causal attribution. Very large hubs and payment-currency associations may encode synthetic generation behavior. There is no independent scenario holdout to distinguish robust behavior from shortcuts.

The pre-group features are reused from the previously verified pipeline; no full feature replay was rerun. Raw-derived history agrees with the cache on 4,062,781 rows. Histories preserve timestamp/source ordering and current transaction attributes are available only at the completed-ledger prediction boundary. Real label-availability delays are unavailable. Validation is repeatedly examined development data.

![Validation PR comparison](figures/validation_pr.png)

