# Feature ablations — not run in this phase

Status: deferred by the requested integrity stop condition. No new models were fitted and no new feature rows were generated. There is no measured ablation improvement to report.

Existing evidence is available in `event_time_v3/README.md`, `event_time_v3/dev_model_comparison/` and `event_time_v3/causal_transaction_attribute_ablation/`. V1→v3 simultaneously changes the window, expiration timing, degree semantics and rule scope, so it is not an isolated ablation and does not identify a single cause of a score difference. Previous currency/payment and model experiments also already examined historical test/confirmation data; repeating them cannot restore untouched confirmation status.

After the contract gate passes, prespecify: (A) corrected historical count/recency baseline; (B) A + same-currency monetary features; (C) B + payment format; (D) C + bounded topology. Use identical rows, splits and preprocessing boundaries. Choose on train/validation only and report failures. Do not remove the sparse late-period examples or manipulate class prevalence.
