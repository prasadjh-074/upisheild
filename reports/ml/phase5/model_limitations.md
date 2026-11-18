# Model limitations

- No compatible untouched confirmation dataset/window was evaluated; no independent unseen-pattern generalization claim is supported.
- All eight supplied test pattern families occur in training. Different attempt IDs under the same previously analyzed generator are not independent families or a fresh holdout.
- Strong ACH dependence: every historical test alert is ACH, and 144 positive transactions in other formats are missed at the frozen threshold. Format dependence can be predictive context and a synthetic artifact; causal relevance is unresolved.
- History blocks add benchmark information, but permutation interventions can leave the data manifold. Importance measures do not establish causality or real criminal intent.
- Synthetic scenario templates, restricted amount ranges and sparse late-period prevalence can create shortcuts. The tail must not be dropped or used as the sole headline result.
- Account identity fields are excluded, but most evaluation endpoints already appear in training. New-entity performance has limited support and is not an external cohort.
- Pattern annotations cover only 3,209 of 5,177 positives and enumerate no pattern-specific negative population. Pattern precision/AP cannot be honestly reconstructed.
- Currency and format shifts require documented compatibility. Absent received amounts, native units or timestamp granularity must not be filled using invented FX or schema assumptions.
- Scoring requires completed observed ledger transactions, including received-side context. Payment-initiation use is outside the frozen schema.
- Causal candidate queues do not measure analyst workload in connected cases, actual review service time or human adjudication quality. Simulated delay assumes immediate record availability and is heavily censored.
- The frozen experimental threshold optimizes validation F1; it is not the release promotion policy and does not authorize automatic financial actions.
