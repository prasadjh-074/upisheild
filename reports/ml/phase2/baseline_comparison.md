# Frozen baseline reproduction

| Split | Rows | Positives | Prevalence | Alerts | TP | FP | FN | Precision | Recall | F1 | AP | ROC-AUC | FP / 1000 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| train | 3046861 | 2297 | 0.0754% | 23 | 23 | 0 | 2274 | 100.0000% | 1.0013% | 1.9828% | 0.149659 | 0.962173 | 0.000000 |
| validation | 1015920 | 1083 | 0.1066% | 11 | 10 | 1 | 1073 | 90.9091% | 0.9234% | 1.8282% | 0.109412 | 0.925529 | 0.000984 |
| test | 1015564 | 1797 | 0.1769% | 153 | 10 | 143 | 1787 | 6.5359% | 0.5565% | 1.0256% | 0.032730 | 0.902398 | 0.140808 |

The existing model was loaded without fitting and evaluated at its unchanged saved threshold. Validation/test precision, recall, candidate count and TP reproduce the saved manifest. Full confusion matrices including TN appear in `audit_evidence.json`. Training metrics are in-sample descriptions. Historical test is diagnostic only.

| Comparison candidate | Status |
| --- | --- |
| Existing v1 LightGBM | Reproduced in this phase |
| Logistic Regression | Not run — integrity gate closed |
| Class-weighted Random Forest | Not run — integrity gate closed |
| XGBoost | Not run — integrity gate closed |
| New LightGBM | Not run — integrity gate closed |
| Existing corrected v3 | Prior experiment; not rerun or selected using historical test |

Existing v3 previously reported validation AP 0.02228 and historical-test AP 0.03519; this is cited from `event_time_v3/README.md`, not a fresh measurement or controlled single-feature comparison. No target was met or promoted by this audit.
