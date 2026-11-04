# Operational readiness: manual review only

## Current release decision

**Status: `manual_review_only`. Automated downstream actions are disabled.** The current model and its 741 full-file replay candidates are not certified as high-precision alerts. The streamer may continue to emit review candidates; its new output schema carries both `Decision` and `ReleaseStatus` so a threshold crossing is not presented as a verified result.

The current v4 LightGBM model has SHA-256 `d0e057fd13acd802d5c1f2dd9f6bb22ae86c9886f992e00e098b6689b7399084`. The saved threshold is `0.3778567393053992` (threshold-file SHA-256 `cf09116e46c8de159d4861ef2493c5018d131727df19ea4c4780b4b94b29fd2f`). On the held-out source-order test window `[4,062,676, 5,078,345)`, it produced 208 candidates: 140 true positives and 68 false positives, for 67.31% precision and a 60.67% Wilson 95% lower bound. That fails the promotion gate.

The 741-candidate replay spans source rows `[0, 5,078,345)` and is marked `manual_review_only`. The historical alert file was not modified.

## Future scoring and feedback loop

1. Generate a feature CSV for new transactions in ingestion order using the existing feature pipeline. Score only rows at or after source row 5,078,345. The scoring ledger records the model and threshold hashes, threshold-selection row range, batch source-row range, individual source-row position, score, decision, release status, and a blank `EventualLabel` field. Current above-threshold decisions are `manual_review_candidate`.
2. When labels arrive, fill `EventualLabel` in a copy of that ledger. Do not use labels from the evaluation window to select a threshold.
3. Run `ml/feedback_workflow.py evaluate` with the labelled later window and the prior history feature file. It verifies row order, model and threshold identity, and that the saved threshold-selection window ends no later than the evaluation window start. It calculates source-order drift metrics from pre-window history only, then evaluates the already selected threshold on the later labelled window.
4. The release status remains `manual_review_only` unless the later window has at least 25 threshold alerts, point precision of at least 90%, and a 95% Wilson lower bound of at least 90%. A failed evaluation is published and leaves the release manual-only. A passing evaluation may promote the matching model and threshold to `high_precision`; automated actions remain disabled.

Example future scoring command:

```sh
./venv/bin/python ml/feedback_workflow.py score \
  --features new_transactions_features.csv \
  --source-row-start 5078345 \
  --out ml/feedback_scored_batch_001.csv
```

Example evaluation command after labels have been filled in a copy of the scored ledger:

```sh
./venv/bin/python ml/feedback_workflow.py evaluate \
  --ledger ml/feedback_scored_batch_001_labelled.csv \
  --history-features ml_features.csv \
  --report-out ml/feedback_evaluation_batch_001.json
```

The scoring and evaluation workflow does not rewrite `ml_features.csv`, the current model, threshold, or existing alert files. The report and status data are in `ml/release_status.json`; future batch ledgers and evaluation reports use new paths.

## Limits

This release decision and feedback gate concern ingestion-order processing. They do not establish strict event-time behavior. The feature file does not carry sender and receiver IDs, so row alignment against raw transactions can use sequence, timestamp, amount, and label, but cannot independently verify transaction IDs for duplicate timestamp/amount/label combinations. Human review remains necessary.
