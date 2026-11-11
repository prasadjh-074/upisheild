# Review-case size segmentation experiment

This validation-only experiment studies the oversized connected review cases
observed in the temporal-window report. It holds the 24-hour candidate pools
and all transaction scores fixed, and compares current same-day transitive
components with transitive components limited to fixed UTC 6-hour, 1-hour, and
15-minute buckets.

Each bucketed case still joins candidates transitively when they share a
sender with a sender or a receiver with a receiver. A transaction cannot join
activity across a bucket boundary. The case budget remains 50, 100, 250, or
500 cases per UTC day, selected across all buckets in that day. This is an
offline case-definition comparison only; it does not change the dashboard,
review pack, candidate ranking, model, threshold, or release policy.

All validation case selections are frozen before validation labels or pattern
labels are read. Results report both cases and the number of transactions in
those cases, plus precision, recall, exact pattern-row recall, ring coverage,
case-size distributions, and case duration. A policy qualifies for the
predeclared comparison only if it reviews fewer transactions while preserving
baseline precision and every pattern/ring coverage measure at the same ranker
and budget. Validation results are development evidence, not confirmation.

## Run

From the repository root, choose a new output directory because overwriting a
previous run is refused:

```sh
PYTHONDONTWRITEBYTECODE=1 ./venv/bin/python \
  event_time_v3/causal_transaction_attribute_ablation/temporal_window_sensitivity/case_segmentation_20261106/analyze_case_segmentation.py \
  --signals event_time_v3/causal_transaction_attribute_ablation/temporal_window_sensitivity/signals/run_20261106/window_24h/signals.csv \
  --out-dir event_time_v3/causal_transaction_attribute_ablation/temporal_window_sensitivity/case_segmentation_20261106/results/run_01
```

## Tests

```sh
PYTHONDONTWRITEBYTECODE=1 ./venv/bin/python -m unittest \
  event_time_v3.causal_transaction_attribute_ablation.temporal_window_sensitivity.case_segmentation_20261106.test_case_segmentation -v
```

Outputs contain a Markdown report, JSON detail, a budget summary CSV, and a
hash ledger. Existing saved artifacts remain read-only and releases remain
`manual_review_only`.

## Validation result

The study evaluated four grouping policies, five frozen ranking sources, and
four daily case budgets (80 combinations total). It found no bucket policy
that reduced the number of transactions reviewed while preserving the current
connected-case baseline's precision and all measured pattern/ring coverage.

At 50 cases per UTC day, the v1 ranker under current 24-hour connected grouping
selected 249,335 transaction rows, with 0.19% precision, 44.04% transaction
recall, 47.91% pattern-row recall, and 61.90% ring-any coverage. The 15-minute
bucket version selected 447 rows, with 14.54% precision, 6.00% transaction
recall, 8.66% pattern-row recall, and 26.79% ring-any coverage. This reduces
reviewed rows by 99.82% but loses substantial pattern and ring coverage. It is
therefore a workload/coverage trade-off, not an improvement that qualifies for
production. Neither result meets the 90% release gate, and the validation
labels are development evidence rather than independent confirmation.
Full visible-ring coverage also falls from 16.07% (27/168 rings) to 1.19%
(2/168).

The validation join contains 693 pattern transactions across 168 rings and
eight observed types: bipartite, cycle, fan-in, fan-out, gather-scatter,
random, scatter-gather, and stack. There are no validation-visible labeled
rows for chain or pass-through, so this experiment cannot estimate coverage
for those two synopsis patterns.

The largest current connected case contained 175,585 transaction rows. Under
15-minute buckets, the largest available case contained 235 rows. Smaller
components make review more bounded, but do not by themselves establish better
operational outcomes.

## Reproducibility

Two independently generated runs produced identical budget CSVs, Markdown,
protected-file hash snapshots, and semantically identical JSON reports after
excluding only the generated timestamp. The comparison is recorded in
`results/determinism_check.json`; run outputs are in `results/run_01/` and
`results/run_02/`. To reproduce the second run, choose another unused output
directory, then compare the two runs:

```sh
PYTHONDONTWRITEBYTECODE=1 ./venv/bin/python \
  event_time_v3/causal_transaction_attribute_ablation/temporal_window_sensitivity/case_segmentation_20261106/analyze_case_segmentation.py \
  --signals event_time_v3/causal_transaction_attribute_ablation/temporal_window_sensitivity/signals/run_20261106/window_24h/signals.csv \
  --out-dir event_time_v3/causal_transaction_attribute_ablation/temporal_window_sensitivity/case_segmentation_20261106/results/run_03

PYTHONDONTWRITEBYTECODE=1 ./venv/bin/python \
  event_time_v3/causal_transaction_attribute_ablation/temporal_window_sensitivity/case_segmentation_20261106/verify_case_segmentation.py \
  --first event_time_v3/causal_transaction_attribute_ablation/temporal_window_sensitivity/case_segmentation_20261106/results/run_01 \
  --second event_time_v3/causal_transaction_attribute_ablation/temporal_window_sensitivity/case_segmentation_20261106/results/run_03 \
  --out event_time_v3/causal_transaction_attribute_ablation/temporal_window_sensitivity/case_segmentation_20261106/results/determinism_check_run_03.json
```

`determinism_check.json` passed. Protected model, threshold, feature, alert,
release, M6, review-workbook, and source-data hashes matched before and after
both runs. All four release files remained `manual_review_only`, with
automated actions disabled.
