# Cheque and Credit Card score audit

The main operational problem is weak ranking. Global cutoffs also suppress all non-ACH candidates; reducing them alone produces excessive false positives. Training predictions are not cached for the two references; no in-sample score-distribution claim is made. Counts cover all three partitions. All historical results are previously examined development evidence.

## Cohorts

| Split | Format | Rows | Positive | Negative | Positive senders | Positive days |
|---|---|---:|---:|---:|---:|---:|
| train | Cheque | 1034265 | 194 | 1034071 | 29 | 6 |
| train | Credit Card | 735295 | 111 | 735184 | 13 | 6 |
| validation | Cheque | 418777 | 59 | 418718 | 14 | 3 |
| validation | Credit Card | 296572 | 57 | 296515 | 12 | 3 |
| historical | Cheque | 411289 | 71 | 411218 | 15 | 3 |
| historical | Credit Card | 291457 | 38 | 291419 | 9 | 3 |

## Existing frozen-score controls

Cutoffs maximize validation F1 with at least20 candidates, keeping every tied score together. Minimum20 is an exploratory support floor, not a release gate. Point estimates and Wilson intervals cannot certify independence within account/scenario clusters.

| Method | Population | Format | Cutoff | TP | FP | FN | TN | Precision | Recall | AP | FP/TP |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| frozen_Phase4 | validation | Cheque | 0.0010605369061119667 | 36 | 29314 | 23 | 389404 | 0.123% | 61.017% | 0.001000 | 814.2777777777778 |
| frozen_Phase4 | validation | Credit Card | 0.002509221389150868 | 3 | 1263 | 54 | 295252 | 0.237% | 5.263% | 0.001711 | 421.0 |
| November16_ensemble | validation | Cheque | 0.004542975458771497 | 1 | 449 | 58 | 418269 | 0.222% | 1.695% | 0.001092 | 449.0 |
| November16_ensemble | validation | Credit Card | 0.0028553897557205637 | 3 | 1079 | 54 | 295436 | 0.277% | 5.263% | 0.001725 | 359.6666666666667 |
| frozen_Phase4 | historical | Cheque | 0.0010605369061119667 | 32 | 22542 | 39 | 388676 | 0.142% | 45.070% | 0.001341 | 704.4375 |
| frozen_Phase4 | historical | Credit Card | 0.002509221389150868 | 5 | 2060 | 33 | 289359 | 0.242% | 13.158% | 0.001673 | 412.0 |
| November16_ensemble | historical | Cheque | 0.004542975458771497 | 0 | 836 | 71 | 410382 | 0.000% | 0.000% | 0.001287 | None |
| November16_ensemble | historical | Credit Card | 0.0028553897557205637 | 4 | 1935 | 34 | 289484 | 0.206% | 10.526% | 0.001547 | 483.75 |

Neither reference supports even10% validation precision with20 candidates on Cheque or Credit Card. Quantiles, complete confusion counts, Wilson intervals and daily AP appear in score_audit.json. Display PR curves are subsampled; cutoff selection uses all score boundaries. Baseline global cuts remain unchanged. This does not prove every conceivable threshold/model is ineffective.

## Score-distribution and uncertainty appendix

Expanded for readability from the unchanged original Phase1 measurements. Quantiles are min/Q25/median/Q75/Q90/Q99/max; scores are transaction-label scores, not adjudicated account probabilities.

| Method | Period | Format | Label | Score quantiles |
|---|---|---|---|---|
| frozen_Phase4 | validation | Cheque | 0 | 3.177278e-07, 3.917418e-06, 9.682635e-06, 2.905168e-05, 0.0007510915, 0.00225204, 0.02919255 |
| frozen_Phase4 | validation | Cheque | 1 | 3.132828e-05, 0.0007600244, 0.001143888, 0.001459786, 0.001667685, 0.002356229, 0.002417804 |
| frozen_Phase4 | validation | Credit Card | 0 | 2.844591e-07, 3.353338e-06, 8.304888e-06, 2.487477e-05, 0.0004706338, 0.002097017, 0.01303058 |
| frozen_Phase4 | validation | Credit Card | 1 | 0.0002928662, 0.0008587709, 0.00117092, 0.001362137, 0.001788174, 0.002682316, 0.002816905 |
| November16_ensemble | validation | Cheque | 0 | 2.469325e-07, 2.42557e-06, 6.206361e-06, 2.108967e-05, 0.0006240186, 0.002328246, 0.03823568 |
| November16_ensemble | validation | Cheque | 1 | 2.382851e-05, 0.0006307355, 0.0009331237, 0.001409807, 0.001872208, 0.003666779, 0.004542975 |
| November16_ensemble | validation | Credit Card | 0 | 2.438793e-07, 2.088104e-06, 5.039622e-06, 1.602191e-05, 0.0003969485, 0.002153555, 0.01799033 |
| November16_ensemble | validation | Credit Card | 1 | 0.0003540092, 0.0006865186, 0.0008678033, 0.001328139, 0.001737016, 0.003338451, 0.003751192 |
| frozen_Phase4 | historical | Cheque | 0 | 2.873762e-07, 4.639544e-06, 1.25538e-05, 3.198591e-05, 0.0004782713, 0.002406893, 0.02295196 |
| frozen_Phase4 | historical | Cheque | 1 | 4.211997e-05, 0.0006588372, 0.001032525, 0.001472817, 0.00175366, 0.003367626, 0.003467772 |
| frozen_Phase4 | historical | Credit Card | 0 | 2.271377e-07, 3.969886e-06, 1.112008e-05, 2.83581e-05, 0.0001737904, 0.002244268, 0.02198839 |
| frozen_Phase4 | historical | Credit Card | 1 | 0.0003397206, 0.0007235766, 0.001036434, 0.001758632, 0.002607272, 0.003694441, 0.003923102 |
| November16_ensemble | historical | Cheque | 0 | 2.111709e-07, 2.878555e-06, 8.523828e-06, 2.388765e-05, 0.0004261881, 0.002620152, 0.02352043 |
| November16_ensemble | historical | Cheque | 1 | 2.535285e-05, 0.0005908607, 0.0009014481, 0.001398062, 0.001834131, 0.003570274, 0.004314691 |
| November16_ensemble | historical | Credit Card | 0 | 2.538125e-07, 2.454635e-06, 6.840867e-06, 1.869062e-05, 0.0001848439, 0.002451083, 0.02732237 |
| November16_ensemble | historical | Credit Card | 1 | 0.0002034771, 0.0006223965, 0.0007222418, 0.001464709, 0.002461779, 0.005838807, 0.006652658 |

| Method | Period | Format | Precision Wilson95% | Recall Wilson95% |
|---|---|---|---|---|
| frozen_Phase4 | validation | Cheque | 0.089%–0.170% | 48.266%–72.421% |
| frozen_Phase4 | validation | Credit Card | 0.081%–0.694% | 1.806%–14.370% |
| November16_ensemble | validation | Cheque | 0.039%–1.248% | 0.300%–8.996% |
| November16_ensemble | validation | Credit Card | 0.094%–0.812% | 1.806%–14.370% |
| frozen_Phase4 | historical | Cheque | 0.100%–0.200% | 34.048%–56.599% |
| frozen_Phase4 | historical | Credit Card | 0.103%–0.566% | 5.754%–27.327% |
| November16_ensemble | historical | Cheque | 0.000%–0.457% | 0.000%–5.133% |
| November16_ensemble | historical | Credit Card | 0.080%–0.529% | 4.170%–24.131% |
