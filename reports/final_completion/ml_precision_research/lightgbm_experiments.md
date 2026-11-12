# Controlled LightGBM experiments

Historical data and pattern labels were previously examined. These are development diagnostics, not independent confirmation. The prediction is a transaction-label risk score attached to the sender at event time; it is not an adjudicated account probability. Case budgets count new connected-case admission slots, while precision/recall use original transaction labels. No adjudicated case precision is available.

Train [0,3046861); validation [3046861,4062781); historical [4062781,5078345), equal timestamp groups intact. All train/validation populations and train-only encodings are identical. Four fits only, same depth4/leaves15/minleaf300/L2=10/learning rate0.05/600-tree ceiling, early stopping40 on validation AP, seed42/four threads. No resampling. C1 versus B isolates the 15 added features; C3 changes positive weight from1 to3. An initial stronger-C plan was amended **before C fitting** to remove a hyperparameter confound; both versions and the timestamped amendment are preserved.

Threshold: maximum validation transaction F1 with at least50 candidate transactions. Primary model: highest validation F1 after causal100-case admission; ties validation AP, fewer FP, name. Frozen models are references, not new candidates. selection_lock.json predates new historical scoring. A wins and exactly replicates the frozen baseline; this does not repair generalization.

| Method | Validation P / R | Validation AP | Historical P / R | Historical AP |
| --- | --- | --- | --- | --- |
| A_corrected_context | 64.54% / 43.03% | 0.46596636273759295 | 66.89% / 50.47% | 0.5539632750880656 |
| B_behavior_only | 35.93% / 24.28% | 0.22168852294193842 | 41.96% / 31.50% | 0.2990396058669864 |
| C_motif_regularized | 45.75% / 23.36% | 0.239641486452367 | 51.31% / 29.44% | 0.32010469690160576 |
| C_motif_weight3 | 33.87% / 26.96% | 0.23215222805784486 | 39.85% / 32.44% | 0.3104977615049164 |
| Frozen_Phase4 | 64.54% / 43.03% | 0.46596636273759295 | 66.89% / 50.47% | 0.5539632750880656 |
| Frozen_NoFormat_Phase6 | 37.00% / 28.25% | 0.2536949441396421 | 42.55% / 34.50% | 0.3403712041386633 |
| Rules | 0.21% / 1.66% | N/A | 0.16% / 6.57% | N/A |

## Hybrid rejection

| Blend rule weight | Validation AP | 100-case F1 | Qualified |
| --- | --- | --- | --- |
| 0.1 | 0.1913664952175159 | 0.2979011509817197 | False |
| 0.25 | 0.11419360640217861 | 0.18053375196232338 | False |

No hybrid meets its validation-only qualification rule; no D historical evaluation was performed. The stronger weighting also fails to beat C1 or A. No new thresholds are copied into release files.

## Feature dependence and calibration

Validation-only stratified permutation (UTCday×format×paymentcurrency, every seventh event, two seeds) shows C depends most on concentration/reciprocity: AP drops 0.1676–0.1971 on the sampled validation subset. Velocity drop0.00505–0.00636; motifs about0.00038; currency-flow0.02471–0.02653. These are model-dependence diagnostics, not causal effects or independent holdouts. Perturbed histories can be inconsistent; correlated features obscure attribution. Gain importances and exact distributions are in results/*.json and validation_ablation.json.

Each evaluations/*.json contains Brier/log-loss, fixed-bin calibration with score means and observed proportions, format/currency segments and precision/recall Wilson95 intervals. Low global Brier/ECE can conceal rare-class miscalibration. Do not interpret weighted/hybrid scores as account probabilities. Record-level Wilson intervals ignore account/scenario clustering; they do not establish external validity. No calibration refit or held-out-driven threshold change was made.
