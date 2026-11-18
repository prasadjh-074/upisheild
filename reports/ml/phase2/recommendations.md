# Next phase and stop criteria

1. Keep the saved v1 baseline as a historical reference. Freeze a schema identifier binding feature order, graph window, expiration policy, current-event timing, peer/count semantics, currency keys and float conversion to each model.
2. Start from the existing corrected v3 walker, which already expires at group start. Do not repeat its combined correction as a new experiment. Preserve the legacy implementation for reproduction.
3. Resolve currency-free monetary pooling before training. Historical monetary state must be keyed by account and currency. Use paid/payment units for outgoing state and received/receiving units for incoming state. No invented FX conversion; topology/count signals may remain currency-independent if documented.
4. Establish the scoring boundary (recorded transaction versus payment initiation); exclude settled received fields if unavailable at prediction time. Add currency separation, schema-swap rejection, zero-denominator, and unknown-category fixtures to the new isolated pipeline before emitting features.
5. Prespecify a small training/validation ablation and candidate set using `experiment_configurations.json`. Report PR-AUC, confusion matrices and review capacities on identical full populations. Retain all difficult examples. Release gates and manual review remain unchanged.
6. Treat all old test/confirmation studies as development diagnostics. Reserve a genuinely new labeled window or independent compatible dataset for confirmation. Do not use AI reviews as labels. Human adjudication is distinct from benchmark labels.

Aspirational precision/recall/F1 of 20% and stretch precision/recall 40% are research goals. No new attainment is claimed. A completed audit is not evidence of improved model performance.

Audit scope limitations: no original generator configuration was available; fresh model comparisons, new causal feature dataset, currency-separation implementation/tests and isolated ablations are deferred. Full endpoint identity encoding was not independently rebuilt in this audit. Latency measured here covers batched model inference only. No production deployment, review pilot, commit or GitHub push was performed.
