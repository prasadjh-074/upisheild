# Multi-signal and motif evaluation

| Family | Best validation-F1 profile within family | Cooldown(s) | TP | FP | Precision | Recall |
|---|---|---|---|---|---|---|
| baseline | baseline | 86400 | 13 | 2606 | 0.4964% | 1.2004% |
| single_signal | ablation_single_signal | 86400 | 104 | 47837 | 0.2169% | 9.6030% |
| fan_pair | ablation_fan_pair | 3600 | 8 | 322 | 2.4242% | 0.7387% |
| pass_fan | passfan_d3_v5000_h0_motif0 | 86400 | 8 | 2311 | 0.3450% | 0.7387% |
| all_three | all_three_hold | 3600 | 0 | 3 | 0.0000% | 0.0000% |
| rapid_flow | ablation_rapid_flow | 86400 | 0 | 437 | 0.0000% | 0.0000% |
| velocity | ablation_velocity | 86400 | 0 | 1726 | 0.0000% | 0.0000% |
| motifs | ablation_motifs | 86400 | 2 | 116 | 1.6949% | 0.1847% |

Rows summarize development comparisons only; all108 results remain available. Pass+either fan is tested separately from pass+both fans; no universal all-signal gate is imposed. Motifs can be an independent union branch rather than requiring every rule together. Velocity/recency checks are sender-side conditions. Stronger confirmation may improve precision while removing true positives; these losses are retained rather than suppressed.

Velocity uses prior/projected6h transfer counts; it is not a new1h feature. Repeated-pair evidence counts matches among the latest16 received edges in24h, with an explicit truncation flag; it is a bounded sample, not the exact lifetime repeat count. Diversity also uses exact6h transfer-to-distinct-peer counts. Latest-prior-credit recency is the tested forwarding-time proxy; internal path-edge lags and the fixed2% path amount tolerance were not re-tuned. Without path witnesses we do not claim identifying which funds were forwarded. Currency-local sums and recorded credit/debit sides are preserved. Existing bounded same-currency temporal paths remain available; FX bridges and self-transfer exclusions are unchanged.

Cycle/chain bit support comes from the existing bounded DFS; new profiles do not retrain a classifier or infer illicit intent from graph structure alone. Additional minimum-volume choices remain native-unit heuristics, not economically equivalent thresholds across currencies.
