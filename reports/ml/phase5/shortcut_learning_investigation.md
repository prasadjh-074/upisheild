# Frozen-model shortcut investigation

**Material transaction-format dependence is present; broad unseen-pattern robustness is not established.** PaymentFormat contributes 31.99% of aggregate training split gain. All 1356 historical test alerts and all 907 true positives are ACH at the fixed threshold. The 144 positives in other formats receive 0 alerts. This is a coverage gap, not proof that non-ACH laundering is impossible.

| Format | Rows | Positives | Prevalence | Alerts | TP | FP | Precision | Recall | AP |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ACH | 139209 | 1653 | 1.18742% | 1356 | 907 | 449 | 66.89% | 54.87% | 0.601030 |
| Bitcoin | 28779 | 13 | 0.04517% | 0 | 0 | 0 | 0.00% | 0.00% | 0.001296 |
| Cash | 108580 | 22 | 0.02026% | 0 | 0 | 0 | 0.00% | 0.00% | 0.001217 |
| Cheque | 411289 | 71 | 0.01726% | 0 | 0 | 0 | 0.00% | 0.00% | 0.001341 |
| Credit Card | 291457 | 38 | 0.01304% | 0 | 0 | 0 | 0.00% | 0.00% | 0.001673 |
| Wire | 36250 | 0 | 0.00000% | 0 | 0 | 0 | 0.00% | — | — |

Grouped permutation results (fixed seeds 42/43, no label-conditioned shuffling):

| Known population | Permuted block | Strata | Baseline AP | Mean perturbed AP | Mean AP drop | Repeats |
| --- | --- | --- | --- | --- | --- | --- |
| validation | payment_format | UTC day × payment currency × receiving currency | 0.465966 | 0.021318 | 0.444649 | 2 |
| validation | currency_identity | UTC day | 0.465966 | 0.391308 | 0.074658 | 2 |
| validation | current_amounts | UTC day × payment currency × receiving currency | 0.465966 | 0.244288 | 0.221679 | 2 |
| validation | temporal_history | UTC day × payment currency × receiving currency | 0.465966 | 0.093700 | 0.372266 | 2 |
| validation | graph_history | UTC day × payment currency × receiving currency | 0.465966 | 0.109419 | 0.356548 | 2 |
| validation | currency_history | UTC day × payment currency × receiving currency | 0.465966 | 0.107889 | 0.358078 | 2 |
| ordinary_historical_test | payment_format | UTC day × payment currency × receiving currency | 0.418925 | 0.026038 | 0.392887 | 2 |

Format permutation on ordinary historical rows preserves UTC-day and paid/receiving-currency strata, yet AP falls from about 0.419 to 0.026. History blocks also matter substantially. Phase4's fixed-family ablation showed basic context AP 0.050 versus all-feature validation AP 0.466, so the evidence does not support calling the model purely a format-only classifier. It appears to learn format-conditioned historical behavior in this synthetic benchmark.

**Interpretation limits:** gain and permutation dependence are not causal explanations or proof of genuine criminal intent. Correlated/coupled features mean block drops are not additive; jointly perturbing one family can break realistic cross-family relationships. Currency-identity permutation deliberately creates unit/context mismatches and is stress-only. These are offline interventions, may exchange features across times within a stratum, and must never become causal production features or a fabricated validation dataset. Two repeats describe sensitivity, not a formal confidence interval.

| Source feature | Training gain share |
| --- | --- |
| PaymentFormat | 31.99% |
| PairPriorCount_86400s | 7.96% |
| Sender_InAmountInCurrency_86400s | 5.44% |
| LogPaidAmount | 4.90% |
| LogReceivedAmount | 4.81% |
| PairPriorCount_3600s | 3.68% |
| Sender_SecondsSinceOut_86400s | 3.27% |
| Sender_OutCount_3600s | 3.14% |
| Sender_OutCount_86400s | 3.06% |
| Receiver_InPeers_3600s | 2.65% |
| PaymentCurrency | 2.32% |
| Sender_OutPeers_86400s | 2.21% |
| Receiver_SecondsSinceIn_86400s | 2.12% |
| Sender_SecondsSinceIn_86400s | 1.82% |
| Sender_OutAmountInCurrency_86400s | 1.74% |

Timestamp, account identifiers, row positions, label, split and scenario identity are absent from model inputs. This rules out direct use, not every indirect shortcut: history/cold-start statistics and observed payment format can reflect generator construction. The sparse tail has 59.12% prevalence and substantially better AP than ordinary periods; it boosts pooled scores and cannot establish a stable future distribution. Most evaluation endpoints also occur in training; the Phase4 unseen-endpoint subset has only 70 positives and is not an independent dataset.

No feature removal, threshold change or retraining followed these diagnostics. A future revised model would require a new development cycle and fresh sequestered confirmation.
