# Research review and experiment rationale

This is development research on the original corrected HI-Small data. Deleted TransXion transaction/profile CSVs remain deleted. No replacement dataset, reviewer-derived labels, synthetic positives or new production components are introduced. All previous historical test labels have been examined; new locked evaluations are retrospective diagnostics, not independent confirmation.

## Findings from the existing work

- The real frozen experimental baseline is validation AP0.46596636 / F1 0.51634349, historical precision66.89% / recall50.47%; this is distinct from the legacy12-input live model's6.54% /0.56% reference.
- Phase4 tried linear models, RF, shallow XGBoost/LightGBM, weight10,100:1 training undersampling and feature ablations. Repeating those unchanged would not be a new solution.
- Phase6 tried removing format, behaviour-only inputs, format weighting and supported format-specific models. Non-ACH evidence remained weak; all supplied exact pattern rows are ACH and not all positive labels have structured-pattern membership.
- The last motif experiment added15fields to a numeric-only control. It improved that control but did not test adding those fields to the best contextual model.
- Frozen LightGBM used depth4/leaves15/minimum leaf300 and selected iteration594 with a600-tree ceiling. This motivates a controlled longer-budget run; it does not prove underfitting. A250000-row uniform training diagnostic and the full existing validation operating curve are recorded separately.

## Approaches reviewed

| Approach | Evidence and decision in this task |
|---|---|
| Training budget / tree capacity | Execute one same-parameter longer-budget model and two bounded capacity variants; excessive regularization can underfit, while deeper trees can overfit. Use validation early stopping. |
| Context plus graph features | Execute matched depth6 controls with/without the already verified15motif/concentration/velocity fields. No new feature replay or source-data rewrite. |
| Native categorical CatBoost | Execute a new family using identical normalized numeric/missing features plus3original categorical fields. Low-cardinality one-hot processing avoids target-statistic features; no IDs/time/labels as predictors. |
| Stronger XGBoost control | Execute depth6 histogram boosting with bounded positive update and regularization; prior XGBoost comparison was shallow. |
| Modest class weighting | Execute weight3 paired with the same depth6 unweighted model; weight10 previously failed. Weighting is not assumed beneficial or calibrated. |
| Averaging different boosting families | Predeclare .25/.5/.75 blends of the best new LightGBM and each successful CatBoost/XGBoost model. Select using validation only; no test-trained meta-model. |
| Threshold/abstention policies | Report validation-selected max-F1 and precision50/75/90 operating points plus separate Wilson90 evidence gate. Precision gains with reduced recall are explicitly not called ranking improvements. |
| Probability calibration | Useful for probability interpretation; monotone sigmoid calibration does not repair ranking or missing behavioural signal. No unsupported AP improvement claim or calibration fit on historical labels. |
| Undersampling / SMOTE / synthetic augmentation | Previous100:1 under-sampling lost ranking quality. Do not synthesize inconsistent graph-history vectors or fabricate positives to satisfy a metric. Other sampling methods are not claimed universally ineffective; not prioritized over clear untested controls here. |
| Hard-negative mining | Requires out-of-time training-only mining and control for selection bias; deferred rather than mining already examined test errors. |
| Focal loss | Can change gradient emphasis but is not a guaranteed rare-event solution. Additional tuning/calibration risks make it a later experiment if standard controls establish value. |
| GNN / deep tabular / TabPFN | Not a guaranteed upgrade. Raw temporal graph engineering, scale, label sparsity and independence remain requirements. No new infrastructure or pretrained-model download. |
| New account/KYC/device data | Could add missing prediction-time signal, but those fields are not present/verified in the retained dataset. Do not invent them or substitute AI opinions as truth. |
| New independent data | Still required for genuine confirmation. A random resplit or a better score on the same known data does not establish transfer to real UPI. |

## Primary sources

1. [LightGBM tuning guidance](https://lightgbm.readthedocs.io/en/latest/Parameters-Tuning.html): leaves, depth and minimum leaf size trade capacity against overfitting. Training budget and early stopping must be assessed explicitly.
2. [XGBoost tuning guidance](https://xgboost.readthedocs.io/en/stable/tutorials/param_tuning.html): complexity, subsampling and bounded update options for imbalanced logistic objectives.
3. [CatBoost paper](https://arxiv.org/abs/1706.09516) and [official common parameters](https://catboost.ai/docs/en/references/training-parameters/common): categorical handling, ordered training and weighting. Native categories are not permission to include IDs or leaked targets.
4. [Scikit-learn calibration guidance](https://scikit-learn.org/stable/modules/calibration.html): probabilities require separate calibration assessment; classifier/calibrator fitting data must be appropriately separated.
5. [Graph Feature Preprocessor research](https://arxiv.org/abs/2402.08593): graph features with gradient boosting are a relevant AML baseline; published gains are not UPIShield measurements.
6. [Revisiting Deep Learning Models for Tabular Data](https://arxiv.org/abs/2106.11959): alternative model families should be benchmarked, not presumed superior.
7. [Credit Card Fraud Detection: a Realistic Modeling and a Novel Learning Strategy](https://dalpozz.github.io/static/pdf/TNNLS_2017.pdf): real fraud evaluation includes limited investigator capacity, concept drift, delayed verification and selection bias. This motivates explicit causal queue measurements. Its genuine investigator feedback is not equivalent to AI-generated review opinions; this project does not run the review pilot or reuse AI decisions as labels.
8. [Data Leakage and Deceptive Performance](https://arxiv.org/abs/2506.02703): improper preprocessing, temporal evaluation and metric reporting can create misleading gains. Published credit-card results do not establish AML or UPI transfer. No results from that paper are presented as UPIShield measurements.

## Selection and safeguards

Seven new fits maximum. Identical chronological train/validation populations and original natural evaluation prevalence. Choose the highest validation AP, then F1, then name; frozen baseline is eligible to remain best. Lock all thresholds/model choices before newly scoring historical rows. Report ordinary and non-ACH metrics and causal case budgets separately. No model promotion, application changes, automatic financial action, review pilot, push or deployment.
