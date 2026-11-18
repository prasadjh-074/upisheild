# UPIShield Phase 3 feature pipeline repair

Branch: `experiment/ml-phase3-repair-20261111`. Result: **experimental recorded-ledger pipeline validated; no training**.

The v3 lifecycle can safely replace v1's flawed timing in this isolated pipeline: advance expiration before each timestamp group, derive features, then ingest that group. The existing v3 sorter is reused. Currency-free production graph state cannot support the repaired monetary contract, so a separate checked fixed-point state was implemented under `experimental/phase3/`; production applications and historical implementations remain untouched.

Three full replays each processed **5,078,345 transactions / 15,018 timestamp groups**. Each retained **526 label-independent sample rows** from fully updated state. All outputs are byte-identical: `52e18193f3b8495fdbc4f931f6ec08b758342bd3af65fc3110ce41f55a98e543`. Full replay runtimes: [56.2052645, 60.869896625, 54.88934775] seconds. These are offline generation runtimes, not live serving performance. Fixed source/split counts are shown in `temporal_evaluation_design.md`.

The 83-feature schema binds explicit 1h/24h windows, prior counts/peers/recency, repeated pairs, currency-specific sums/means/ratios, payment context, fan-in/out, and a documented rapid-forwarding proxy. Inflows use received currency/amount; outflows use paid currency/amount. No FX equivalence is assumed. Exact schema and limitations are in `corrected_feature_schema.md` and JSON.

All 655 sparse-tail positive rows join uniquely to supplied laundering-pattern records; detailed IDs/types/source positions are retained in `late_pattern_trace.csv`. They remain in all population counts. Scenario boundaries are documented without inventing unavailable generator metadata. Daily quota effects are explicitly separated from live detection and model improvement.

Before/after values for 526 actual rows are in `before_after_comparison.csv`; changes combine multiple known semantic repairs and are not an isolated model ablation. New feature availability/variation is described using the development sample only. Predictive usefulness is untested.

Verification: 95 passing Go tests, 48 passing Python tests, and deterministic three-replay hashes. Existing Redis integration skips are named in `regression_test_results.md`. All 25 protected hashes match; all four release documents remain manual-review-only. No model, threshold, original dataset, application logic or review workflow was modified. No full feature table or model weight was committed.

Required deliverables: `corrected_feature_schema.json`, `before_after_comparison.md`/CSV, `temporal_evaluation_design.md`, `regression_test_results.md`, `reproduce.md`, `training_readiness.md`, and `validation_evidence.json`. The pipeline is prepared for a separate training phase subject to full-table materialization and training-only preprocessing. Nothing in this phase authorizes training/deployment or indicates improved ML metrics.
