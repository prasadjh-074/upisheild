# Measured feature ablations

| Feature group | Transformed inputs | Training rows | Validation AP | Delta vs basic | Diagnostic test AP | Diagnostic precision | Diagnostic recall | Best iteration |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| basic | 42 | 3046861 | 0.050037 | +0.000000 | 0.090988 | 16.15% | 24.99% | 48 |
| basic_temporal | 74 | 3046861 | 0.208734 | +0.158697 | 0.285458 | 36.57% | 32.89% | 553 |
| basic_graph | 74 | 3046861 | 0.309938 | +0.259901 | 0.395240 | 41.64% | 39.23% | 597 |
| basic_currency | 84 | 3046861 | 0.295383 | +0.245346 | 0.354130 | 43.57% | 36.78% | 598 |
| all | 148 | 3046861 | 0.465966 | +0.415929 | 0.553963 | 66.89% | 50.47% | 594 |

All five use identical chronological rows, original training prevalence, preprocessing fit on train only, the same LightGBM settings and validation early-stopping/threshold rules. Best iteration can differ under the same early-stopping rule. Basic = current payment/receiving currency, payment format and logged paid/received values. Temporal adds prior counts/recency/history availability. Graph adds distinct peers, pairs, fan flags and count ratios. Currency adds per-currency monetary history, pass ratios, rapid-forwarding proxy and rolling amount deviation. All uses their union. Missing indicators accompany their source families; one-hot vocabulary/scales fit train only.

No feature was selected by historical-test AP. Impurity/gain/coefficient importances describe these fitted models, not causal effects. Category/context strength may reflect synthetic generator shortcuts; no proof of real-world laundering intent is implied.
