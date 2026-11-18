# Validation-only threshold experiments

All comparisons use the immutable 5,078,345-row synthetic ledger and original timestamp-group-preserving train/validation/historical boundaries. Configurations were chosen using train/validation only. The historical test was already examined in earlier phases and remains diagnostic, not independent confirmation. No production replacement or financial action is authorized.

36 prespecified rule profiles ×3 cooldowns =108 development comparisons. Fixed choices include degree3/5; minimum1000/5000 native units; pass ratios[.8,1.2]/[.9,1.1]; recency0/15/60minutes; 6h counts/velocity; cycle inclusion2–5 or3–5; repeat-sample and diversity restrictions; signal unions and all-signal ablations. Inapplicable parameters are not implicit gates: the fan-pair workload profile does not require pass-through or an amount minimum. No FX-normalized threshold was invented. All profiles retain every evaluation row and preserve base rates.

The primary selection first sought validation precision/recall Pareto improvement, then F1, requiring≥25 unique flagged transactions and≥5 TP. It chose a single-signal union with24h account+currency cooldown. This raised validation FP from8,620 to47,837 despite slightly better precision. The original lock is retained.

A transparent secondary selection amendment, using the same validation table before inspecting Phase1B historical results, chose the highest-F1 profile with fewer absolute FP and the same support floor. It selected fan-in+fan-out with1h cooldown, reducing validation FP to322 while losing recall. `workload_selection_lock.json` explains the amendment; it does not rewrite the primary lock. No tested configuration reduced validation FP while preserving both baseline precision and recall. Test outcomes were not used to choose either profile.

| Profile | Cooldown(s) | Val records | TP | FP | Precision | Recall | F1 |
|---|---|---|---|---|---|---|---|
| baseline | 0 | 8648 | 18 | 8620 | 0.2084% | 1.6620% | 0.003703 |
| baseline | 3600 | 5024 | 17 | 5002 | 0.3387% | 1.5697% | 0.005572 |
| baseline | 86400 | 2620 | 13 | 2606 | 0.4964% | 1.2004% | 0.007023 |
| ablation_single_signal | 0 | 520192 | 450 | 471952 | 0.0953% | 41.5512% | 0.001901 |
| ablation_single_signal | 3600 | 179936 | 226 | 166309 | 0.1357% | 20.8680% | 0.002697 |
| ablation_single_signal | 86400 | 48877 | 104 | 47837 | 0.2169% | 9.6030% | 0.004243 |
| ablation_motifs | 0 | 225 | 2 | 223 | 0.8889% | 0.1847% | 0.003058 |
| ablation_motifs | 3600 | 149 | 2 | 147 | 1.3423% | 0.1847% | 0.003247 |
| ablation_motifs | 86400 | 118 | 2 | 116 | 1.6949% | 0.1847% | 0.003331 |
| ablation_fan_pair | 0 | 712 | 8 | 704 | 1.1236% | 0.7387% | 0.008914 |
| ablation_fan_pair | 3600 | 330 | 8 | 322 | 2.4242% | 0.7387% | 0.011323 |
| ablation_fan_pair | 86400 | 222 | 6 | 216 | 2.7027% | 0.5540% | 0.009195 |
| ablation_all_three | 0 | 33 | 0 | 33 | 0.0000% | 0.0000% | 0.000000 |
| ablation_all_three | 3600 | 18 | 0 | 18 | 0.0000% | 0.0000% | 0.000000 |
| ablation_all_three | 86400 | 14 | 0 | 14 | 0.0000% | 0.0000% | 0.000000 |
| ablation_rapid_flow | 0 | 633 | 0 | 633 | 0.0000% | 0.0000% | 0.000000 |
| ablation_rapid_flow | 3600 | 458 | 0 | 458 | 0.0000% | 0.0000% | 0.000000 |
| ablation_rapid_flow | 86400 | 437 | 0 | 437 | 0.0000% | 0.0000% | 0.000000 |
| ablation_velocity | 0 | 3636 | 0 | 3636 | 0.0000% | 0.0000% | 0.000000 |
| ablation_velocity | 3600 | 1895 | 0 | 1895 | 0.0000% | 0.0000% | 0.000000 |
| ablation_velocity | 86400 | 1726 | 0 | 1726 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v1000_h0_motif0 | 0 | 9511 | 9 | 9485 | 0.0948% | 0.8310% | 0.001702 |
| passfan_d3_v1000_h0_motif0 | 3600 | 5724 | 8 | 5706 | 0.1400% | 0.7387% | 0.002354 |
| passfan_d3_v1000_h0_motif0 | 86400 | 2974 | 8 | 2964 | 0.2692% | 0.7387% | 0.003946 |
| passfan_d3_v1000_h0_motif1 | 0 | 9729 | 9 | 9703 | 0.0927% | 0.8310% | 0.001667 |
| passfan_d3_v1000_h0_motif1 | 3600 | 5866 | 8 | 5848 | 0.1366% | 0.7387% | 0.002306 |
| passfan_d3_v1000_h0_motif1 | 86400 | 3084 | 8 | 3074 | 0.2596% | 0.7387% | 0.003842 |
| passfan_d3_v1000_h900_motif0 | 0 | 207 | 0 | 207 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v1000_h900_motif0 | 3600 | 157 | 0 | 157 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v1000_h900_motif0 | 86400 | 153 | 0 | 153 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v1000_h900_motif1 | 0 | 425 | 0 | 425 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v1000_h900_motif1 | 3600 | 299 | 0 | 299 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v1000_h900_motif1 | 86400 | 263 | 0 | 263 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v1000_h3600_motif0 | 0 | 596 | 0 | 596 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v1000_h3600_motif0 | 3600 | 368 | 0 | 368 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v1000_h3600_motif0 | 86400 | 348 | 0 | 348 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v1000_h3600_motif1 | 0 | 814 | 0 | 814 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v1000_h3600_motif1 | 3600 | 510 | 0 | 510 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v1000_h3600_motif1 | 86400 | 458 | 0 | 458 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v5000_h0_motif0 | 0 | 7745 | 9 | 7726 | 0.1164% | 0.8310% | 0.002041 |
| passfan_d3_v5000_h0_motif0 | 3600 | 4567 | 8 | 4554 | 0.1754% | 0.7387% | 0.002834 |
| passfan_d3_v5000_h0_motif0 | 86400 | 2320 | 8 | 2311 | 0.3450% | 0.7387% | 0.004703 |
| passfan_d3_v5000_h0_motif1 | 0 | 7963 | 9 | 7944 | 0.1132% | 0.8310% | 0.001992 |
| passfan_d3_v5000_h0_motif1 | 3600 | 4709 | 8 | 4696 | 0.1701% | 0.7387% | 0.002765 |
| passfan_d3_v5000_h0_motif1 | 86400 | 2430 | 8 | 2421 | 0.3294% | 0.7387% | 0.004556 |
| passfan_d3_v5000_h900_motif0 | 0 | 177 | 0 | 177 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v5000_h900_motif0 | 3600 | 134 | 0 | 134 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v5000_h900_motif0 | 86400 | 130 | 0 | 130 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v5000_h900_motif1 | 0 | 395 | 0 | 395 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v5000_h900_motif1 | 3600 | 276 | 0 | 276 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v5000_h900_motif1 | 86400 | 240 | 0 | 240 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v5000_h3600_motif0 | 0 | 517 | 0 | 517 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v5000_h3600_motif0 | 3600 | 312 | 0 | 312 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v5000_h3600_motif0 | 86400 | 294 | 0 | 294 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v5000_h3600_motif1 | 0 | 735 | 0 | 735 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v5000_h3600_motif1 | 3600 | 454 | 0 | 454 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d3_v5000_h3600_motif1 | 86400 | 404 | 0 | 404 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v1000_h0_motif0 | 0 | 1769 | 3 | 1764 | 0.1698% | 0.2770% | 0.002105 |
| passfan_d5_v1000_h0_motif0 | 3600 | 959 | 3 | 955 | 0.3132% | 0.2770% | 0.002940 |
| passfan_d5_v1000_h0_motif0 | 86400 | 440 | 3 | 436 | 0.6834% | 0.2770% | 0.003942 |
| passfan_d5_v1000_h0_motif1 | 0 | 1987 | 3 | 1982 | 0.1511% | 0.2770% | 0.001956 |
| passfan_d5_v1000_h0_motif1 | 3600 | 1101 | 3 | 1097 | 0.2727% | 0.2770% | 0.002749 |
| passfan_d5_v1000_h0_motif1 | 86400 | 551 | 3 | 547 | 0.5455% | 0.2770% | 0.003674 |
| passfan_d5_v1000_h900_motif0 | 0 | 52 | 0 | 52 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v1000_h900_motif0 | 3600 | 38 | 0 | 38 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v1000_h900_motif0 | 86400 | 37 | 0 | 37 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v1000_h900_motif1 | 0 | 270 | 0 | 270 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v1000_h900_motif1 | 3600 | 180 | 0 | 180 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v1000_h900_motif1 | 86400 | 148 | 0 | 148 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v1000_h3600_motif0 | 0 | 155 | 0 | 155 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v1000_h3600_motif0 | 3600 | 92 | 0 | 92 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v1000_h3600_motif0 | 86400 | 82 | 0 | 82 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v1000_h3600_motif1 | 0 | 373 | 0 | 373 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v1000_h3600_motif1 | 3600 | 234 | 0 | 234 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v1000_h3600_motif1 | 86400 | 193 | 0 | 193 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v5000_h0_motif0 | 0 | 1707 | 3 | 1702 | 0.1760% | 0.2770% | 0.002152 |
| passfan_d5_v5000_h0_motif0 | 3600 | 919 | 3 | 915 | 0.3268% | 0.2770% | 0.002999 |
| passfan_d5_v5000_h0_motif0 | 86400 | 421 | 3 | 417 | 0.7143% | 0.2770% | 0.003992 |
| passfan_d5_v5000_h0_motif1 | 0 | 1925 | 3 | 1920 | 0.1560% | 0.2770% | 0.001996 |
| passfan_d5_v5000_h0_motif1 | 3600 | 1061 | 3 | 1057 | 0.2830% | 0.2770% | 0.002800 |
| passfan_d5_v5000_h0_motif1 | 86400 | 532 | 3 | 528 | 0.5650% | 0.2770% | 0.003717 |
| passfan_d5_v5000_h900_motif0 | 0 | 52 | 0 | 52 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v5000_h900_motif0 | 3600 | 38 | 0 | 38 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v5000_h900_motif0 | 86400 | 37 | 0 | 37 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v5000_h900_motif1 | 0 | 270 | 0 | 270 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v5000_h900_motif1 | 3600 | 180 | 0 | 180 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v5000_h900_motif1 | 86400 | 148 | 0 | 148 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v5000_h3600_motif0 | 0 | 152 | 0 | 152 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v5000_h3600_motif0 | 3600 | 89 | 0 | 89 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v5000_h3600_motif0 | 86400 | 79 | 0 | 79 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v5000_h3600_motif1 | 0 | 370 | 0 | 370 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v5000_h3600_motif1 | 3600 | 231 | 0 | 231 | 0.0000% | 0.0000% | 0.000000 |
| passfan_d5_v5000_h3600_motif1 | 86400 | 190 | 0 | 190 | 0.0000% | 0.0000% | 0.000000 |
| strict_ratio | 0 | 262 | 0 | 262 | 0.0000% | 0.0000% | 0.000000 |
| strict_ratio | 3600 | 172 | 0 | 172 | 0.0000% | 0.0000% | 0.000000 |
| strict_ratio | 86400 | 165 | 0 | 165 | 0.0000% | 0.0000% | 0.000000 |
| repeat_low | 0 | 229 | 0 | 229 | 0.0000% | 0.0000% | 0.000000 |
| repeat_low | 3600 | 165 | 0 | 165 | 0.0000% | 0.0000% | 0.000000 |
| repeat_low | 86400 | 160 | 0 | 160 | 0.0000% | 0.0000% | 0.000000 |
| repeat_high | 0 | 288 | 0 | 288 | 0.0000% | 0.0000% | 0.000000 |
| repeat_high | 3600 | 171 | 0 | 171 | 0.0000% | 0.0000% | 0.000000 |
| repeat_high | 86400 | 160 | 0 | 160 | 0.0000% | 0.0000% | 0.000000 |
| diverse | 0 | 220 | 0 | 220 | 0.0000% | 0.0000% | 0.000000 |
| diverse | 3600 | 149 | 0 | 149 | 0.0000% | 0.0000% | 0.000000 |
| diverse | 86400 | 144 | 0 | 144 | 0.0000% | 0.0000% | 0.000000 |
| all_three_hold | 0 | 4 | 0 | 4 | 0.0000% | 0.0000% | 0.000000 |
| all_three_hold | 3600 | 3 | 0 | 3 | 0.0000% | 0.0000% | 0.000000 |
| all_three_hold | 86400 | 3 | 0 | 3 | 0.0000% | 0.0000% | 0.000000 |

Exact configurations, fit-free predicates and tie-breakers are in `experiment_plan.json`, `selection_lock.json`, `workload_selection_lock.json`, `selected_rule.json` and `workload_rule.json`. The support floor is not an operational release gate or evidence of statistical sufficiency.
