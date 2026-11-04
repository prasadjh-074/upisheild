# M6 batch simulator

This is the official final-detector M6 replay. It compares streaming, daily
batch, and weekly batch availability over the same event-time ordered mapping
and the same rolling graph rules (fan-in, fan-out, pass-through, holding time,
cycle, and chain). It does not load or tune either LightGBM model. Every
candidate remains manual-review-only.

The mapping is processed in timestamp/source-row order. Every equal-timestamp
group is detected from the graph state before that group and is then applied as
a whole, so same-timestamp rows cannot affect one another. The rolling graph is
continuous across batch boundaries and uses a 24-hour window.

Streaming flags are available at their detection timestamp. Daily batch flags
are available at the exclusive close of their fixed UTC 24-hour interval:
`[floor(timestamp/86400)*86400, next boundary)`.

Weekly batch flags are available at the exclusive close of their fixed UTC
calendar week, Monday 00:00 UTC through the next Monday 00:00 UTC. The rolling
24-hour graph is continuous across week boundaries. If the dataset ends during
a week, the final partial week's candidates are still emitted with availability
at the following Monday boundary.

`weekly_batch_metrics.json` reports comparable candidate and transaction metrics for all three modes, escaped labelled
amount, account time-to-flag, reason counts, runtime, and availability delay.
M6 candidates are deterministic binary rule flags, so AUPRC is not applicable;
ML scores are supplemental to other pipelines and are intentionally excluded.
Streaming availability is the detection event. Daily availability is the next
exclusive UTC day boundary, and weekly availability is the next exclusive UTC
Monday 00:00 boundary, including the final partial week. Time-to-flag uses the
first labelled laundering timestamp and credits only a detection at or after
that timestamp. Escaped money counts each labelled transaction once when
neither endpoint had an available flag strictly before that transaction.
All outputs are new final-detector artifacts under
`event_time/m6_final_20261103/`; the prior-detector baseline under
`event_time/m6/` remains unchanged.

Reproduction:

```bash
GOCACHE=/tmp/upisheild-go-cache go run ./cmd/batchsim \
  -mapping event_time/ordered_transactions.csv \
  -out-dir event_time/m6_final_20261103 \
  -graph-window-seconds 86400 \
  -max-accounts 520000
```
