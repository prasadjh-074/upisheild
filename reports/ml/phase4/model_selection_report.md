# Locked validation model selection

Selected candidate: **lgb_original**. Here `original` means Phase4 training on the original class distribution, not the historical deployed model. It was selected solely by validation AP, then validation F1 and fit cost. The selection lock was written before any historical-test prediction files; file-time checks and worker guards verify this ordering. Dataset integrity/prevalence were audited beforehand; the score-inspection lock concerns candidate model predictions and metrics. The plan bounded 13 fits across logistic saga/SGD, random forest, XGBoost and LightGBM plus imbalance/ablation variants. No search was extended using test outcomes.

| Measure | Validation | Historical test (diagnostic) |
| --- | --- | --- |
| Rows / positives | 1015920 / 1083 | 1015564 / 1797 |
| Prevalence | 0.10660% | 0.17695% |
| Precision | 64.54% | 66.89% |
| Recall | 43.03% | 50.47% |
| F1 | 51.63% | 57.53% |
| Average precision | 0.465966 | 0.553963 |
| ROC-AUC | 0.982075 | 0.985400 |
| TP / FP / FN / TN | 466 / 256 / 617 / 1014581 | 907 / 449 / 890 / 1013318 |
| Precision Wilson 95% interval | 60.98%–67.95% | 64.34%–69.34% |

Validation-only threshold: `0.095369530077731079`. Validation 20/20/20 goal met: **True**. Historical diagnostic 20/20/20 goal met: **True**. Stretch precision/recall 40/40 at this threshold: validation **True**, historical diagnostic **True**. These are experimental results, not independent confirmation or release approval.

Fit time 126.69s; worker peak RSS 3.69 GiB. Single-row preprocessed model inference p50/p95/p99: 0.3218/0.3359/0.3889 ms from 100 samples. This excludes feature generation, preprocessing, IO, API/SSE and browser. A p99 from 100 samples is a small benchmark, not a serving SLA.

| Transformed feature | Source feature | Importance |
| --- | --- | --- |
| PaymentFormat=ACH | PaymentFormat | 48107.9 |
| PairPriorCount_86400s | PairPriorCount_86400s | 13351.8 |
| Sender_InAmountInCurrency_86400s | Sender_InAmountInCurrency_86400s | 9121.37 |
| LogPaidAmount | LogPaidAmount | 8221.12 |
| LogReceivedAmount | LogReceivedAmount | 8073.24 |
| PairPriorCount_3600s | PairPriorCount_3600s | 6178.71 |
| Sender_SecondsSinceOut_86400s | Sender_SecondsSinceOut_86400s | 5492.01 |
| Sender_OutCount_3600s | Sender_OutCount_3600s | 5271.82 |
| Sender_OutCount_86400s | Sender_OutCount_86400s | 5136.25 |
| Receiver_InPeers_3600s | Receiver_InPeers_3600s | 4453.1 |
| Sender_OutPeers_86400s | Sender_OutPeers_86400s | 3711.16 |
| Receiver_SecondsSinceIn_86400s | Receiver_SecondsSinceIn_86400s | 3556.46 |
| Sender_SecondsSinceIn_86400s | Sender_SecondsSinceIn_86400s | 3058.98 |
| Sender_OutAmountInCurrency_86400s | Sender_OutAmountInCurrency_86400s | 2918.29 |
| PaymentCurrency=Saudi Riyal | PaymentCurrency | 2303.83 |
| Receiver_InPeers_86400s | Receiver_InPeers_86400s | 2256.03 |
| PaymentFormat=Cheque | PaymentFormat | 2153.47 |
| Sender_OutPeers_3600s | Sender_OutPeers_3600s | 2046.13 |
| Sender_PassRatioInCurrency_86400s | Sender_PassRatioInCurrency_86400s | 1957.1 |
| PaymentFormat=Reinvestment | PaymentFormat | 1928.35 |

Importance type: training split gain; interpret as a fitted-model diagnostic, not causality. Account overlap, ordinary/tail segments, false positives and unknown categories are visible in the associated reports. A random forest or different candidate with a better historical test score does not replace the validation-selected model. No production model or threshold changed; all four releases stay manual-review-only.

Next: freeze this development candidate and its complete preprocessing/hash bundle, seek fresh compatible labels, and perform one independent confirmation before any release proposal. Production Go inference compatibility for the new 148-input encoded feature contract has not been implemented or authorized; the current 12-input scorer cannot load it.
