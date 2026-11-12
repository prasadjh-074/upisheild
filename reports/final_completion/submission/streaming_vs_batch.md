# Streaming versus batch

Reused corrected Phase 1 comparison, deterministically reproduced in Phase 2; no historical metrics overwritten. All modes share the same input,24 h graph, detectors and eligible causal information. Only flag availability differs.

| Mode | Candidate records | Unique flagged transactions | Flagged accounts | Credited accounts | TTF median(s) | TTF p90(s) |
|---|---|---|---|---|---|---|
| streaming | 178749 | 178132 | 7631 | 176 | 41700 | 381300 |
| daily_batch | 178749 | 178132 | 7631 | 176 | 96480 | 427320 |
| weekly_batch | 178749 | 178132 | 7631 | 176 | 345540 | 714300 |

Transaction precision 264/178132=0.1482047%; recall 264/5177=5.0994785%. Candidate-record precision 266/178749=0.1488120% uses a different denominator. These are not account guilt or adjudicated case precision.6,357 accounts are involved in labeled transfers;176 have an eligible later detection and 6,181 are censored. Conditional detected-account TTF is not population-wide early recall.

For each account, onset is its first labeled transfer as either endpoint. Only detections at or after onset are eligible; TTF is availability minus onset. Same-time-group state is isolated. A daily boundary is the next 00:00 UTC; weekly is followingMonday 00:00 UTC, including partial final weeks. No future batch data enters earlier detector state.

Money escaped is a simulated exposure proxy. Endpoint protection requires a flag available strictly before a transaction. Separate measures cover all and labeled flows before any endpoint flag, and between first labeled activity and the eligible later flag. Exact totals are retained separately by payment currency in streaming_vs_batch.json; no FX rates, cross-currency total, prevented loss or actual financial-loss claim is made. Binary unranked rules have no reported AUPRC here. Different batch schedules demonstrate availability delay, not inherently slower computation.
