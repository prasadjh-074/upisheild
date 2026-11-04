# Event-time detector overlap with supplied laundering patterns

This is a descriptive retrospective match. No detector threshold or rule was changed.

## Exact join validation

- Pattern transactions: 3,209 across 370 rings.
- Exact matches: 3,209; ambiguous: 0; unmatched: 0.
- Every pattern transaction maps to one unique source row and one positive event-time mapping row (5,078,345 total mapping rows).
- Join key is exact equality on all 11 raw columns, including timestamp, both bank/account endpoints, both amount/currency pairs, payment format, and positive label.

## Results

| Mode | Pattern transactions detected | Transaction recall | Rings with any candidate | Rings fully covered |
|---|---:|---:|---:|---:|
| Streaming | 454/3,209 | 14.15% | 159/370 (42.97%) | 21/370 (5.68%) |
| Daily Batch | 454/3,209 | 14.15% | 159/370 (42.97%) | 21/370 (5.68%) |
| Weekly Batch | 454/3,209 | 14.15% | 159/370 (42.97%) | 21/370 (5.68%) |

## By pattern type (streaming source-row candidate presence)

| Pattern | Transactions detected | Transaction recall | Rings with any candidate | Rings fully covered |
|---|---:|---:|---:|---:|
| BIPARTITE | 19/263 | 7.22% | 13/49 | 2/49 |
| CYCLE | 39/287 | 13.59% | 22/54 | 2/54 |
| FAN-IN | 26/318 | 8.18% | 9/40 | 1/40 |
| FAN-OUT | 99/342 | 28.95% | 25/48 | 3/48 |
| GATHER-SCATTER | 148/716 | 20.67% | 34/51 | 3/51 |
| RANDOM | 18/191 | 9.42% | 12/41 | 3/41 |
| SCATTER-GATHER | 60/626 | 9.58% | 24/44 | 3/44 |
| STACK | 45/466 | 9.66% | 20/43 | 4/43 |

## Interpretation and limits

The detector candidate stream covered 454 of the 3,209 explicitly enumerated pattern transactions (14.15%). A ring counts as covered when at least one listed transaction has a candidate; full coverage requires a candidate on every listed transaction.

- Recall is conditional on the 3,209 transaction rows explicitly listed in HI-Small_Patterns.txt, not all 5,177 labelled transactions.
- This descriptive retrospective overlap does not establish precision, prospective performance, or a real-world accuracy guarantee.
- Daily and weekly modes preserve the same source-row candidates as streaming; availability delay is measured separately by M6.

Source, pattern, mapping, and M6 output hashes are recorded in `pattern_recall.json`.
