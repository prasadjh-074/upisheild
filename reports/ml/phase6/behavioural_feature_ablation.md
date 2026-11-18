# Phase 6 — Behavioral feature ablation and stress tests

All results are controlled within-dataset development diagnostics. Historical test labels were already examined before this study. No independent confirmation or production promotion is claimed. Thresholds of new models were chosen on validation only; frozen A retains exactly 0.09536953007773108. Model variants share the original chronological populations; the router fits supported formats separately and retains all other rows through B.

- A: frozen Phase4 LightGBM, 148 encoded features, unchanged threshold.
- B: same training population and fixed LightGBM configuration, all payment-format columns removed (140 columns).
- C: prior activity, velocity, recency, counterparties, pair repetitions, fan-in/out only (64 columns); excludes transaction format, currency identity, current amounts and monetary-history features.
- D: all 148 features, training-positive format weighting capped at 10 before normalization; negative weights 1 and total positive weight preserved. This is an experimental weighting scheme, not a guarantee of class balance or robustness.
- E: no-format models for ACH, Cheque and Credit Card (minimum 100 train positives and 30 validation positives). Bitcoin, Cash, Wire, Reinvestment use B's model/threshold. Format routing remains explicitly format-dependent; pooled probabilities are not jointly calibrated.

| Model | Permuted family | Mean validation AP drop | Permuted AP (seeds 42/43) |
|---|---|---|---|
| A_frozen | currency_aware_amounts | 0.350493 | 0.106424, 0.124522 |
| A_frozen | fan_in_out | 0.144121 | 0.320561, 0.323130 |
| A_frozen | rapid_forwarding | 0.014536 | 0.449664, 0.453198 |
| A_frozen | repeated_counterparties | 0.281930 | 0.178733, 0.189339 |
| A_frozen | velocity_recency | 0.416248 | 0.042105, 0.057332 |
| B_no_format | currency_aware_amounts | 0.209259 | 0.034557, 0.054315 |
| B_no_format | fan_in_out | 0.143683 | 0.104616, 0.115408 |
| B_no_format | rapid_forwarding | 0.041077 | 0.219628, 0.205608 |
| B_no_format | repeated_counterparties | 0.178821 | 0.070545, 0.079203 |
| B_no_format | velocity_recency | 0.245576 | 0.006466, 0.009771 |

All permutations are validation-only, grouped within UTC day × format × payment currency × receiving currency. Labels do not choose groups or the permutation. This holds format fixed while disrupting prior behavioral features. Negative drops are reported rather than discarded. Seeds are fixed before results.

Rapid receive/forward uses historical inflow and pass-ratio proxies, not proof of traced money. Fan-in/out uses prior unique-peer counts and indicator flags. Repeated-pair features and recency/counts represent repeated relationships and velocity. Currency-aware amounts use separated monetary histories. Circular transfers have no direct feature in this frozen schema: supplied CYCLE row recall is available, but no circular-transfer sensitivity or unseen-cycle generalization is claimed.

C is a retrained behavior/graph ablation. A/B perturbations test model dependence conditional on format; neither is a causal experiment. Correlated signals, sparse permutation strata, and internally inconsistent histories after permutation can distort importance. No altered example is a ground-truth positive, and no perturbed data was persisted as a training table. Additional circular features would require a separate, explicitly approved causal feature experiment.
