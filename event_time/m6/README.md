# M6 batch simulator

This replay compares streaming, daily batch, and weekly batch availability over
the same event-time ordered mapping and the same rolling graph rules (fan-in,
fan-out, pass-through, cycle, and chain). It does not load or tune either
LightGBM model.

The mapping is processed in timestamp/source-row order. Every equal-timestamp
group is detected from the graph state before that group and is then applied as
a whole, so same-timestamp rows cannot affect one another. The rolling graph is
continuous across batch boundaries and uses a 24-hour window.

Streaming flags are available at their detection timestamp. Daily batch flags
are available at the exclusive close of their fixed UTC 24-hour interval:
`[floor(timestamp/86400)*86400, next boundary)`.

## Weekly batch policy

Weekly flags are available at the exclusive end of the fixed UTC calendar week
containing the detection: Monday 00:00 UTC through the following Monday
00:00 UTC. The rolling 24-hour graph remains continuous across week
boundaries; starting a new calendar week never resets graph state. Every
same-timestamp group is derived and detected from pre-group graph state, then
applied as a whole.

The final partial week is not closed at the dataset's last event. Its
candidates are emitted with their normal availability timestamp at the next
Monday 00:00 UTC boundary. This keeps availability semantics identical for a
complete week and a trailing partial week.

`weekly_batch_metrics.json` reports comparable streaming, daily-batch, and
weekly-batch candidate and transaction metrics, escaped labelled
amount, account time-to-flag, reason counts, runtime, and availability delay.
For an account, time-to-flag uses its first labelled laundering timestamp and
the first flag whose **detection timestamp** is at or after that timestamp;
pre-label detections are not credited even when batching makes them available
later. Escaped money is evaluated
strictly before each labelled transaction timestamp and each transaction is
counted once.
M6 candidates are deterministic binary rule flags, so AUPRC is not applicable;
ML scores are supplemental to other pipelines and are intentionally excluded.
The existing `metrics.json`, `streaming_flags.csv`, and `daily_batch_flags.csv`
are preserved; `weekly_batch_flags.csv` and `weekly_batch_metrics.json` are
new artifacts under `event_time/m6/`.

Full replay: 5,078,345 rows in 15,018 timestamp groups. It produced 513,267
candidate records in all three modes, with 52,785 unique candidate accounts.
Streaming availability was immediate; daily batch median and p90 delays were
41,100 and 78,240 seconds (maximum 86,400); weekly batch median and p90 delays
were 241,200 and 317,220 seconds (maximum 604,740).
Using the detection-at-or-after-label rule, time-to-flag covered 519 accounts
in each mode; medians were 31,980 seconds (streaming), 79,380 seconds (daily),
and 319,380 seconds (weekly), with p90 values 258,540, 306,900, and 647,280
seconds respectively.
All three modes had transaction precision 0.1325% and recall 12.50%.
Escaped labelled amount was 182,509,646,432.74 for streaming,
182,662,416,141.64 for daily batch, and 183,238,618,749.20 for weekly batch.
See `weekly_batch_metrics.json` for the complete three-mode reason-code
distributions and account time-to-flag metrics. The report includes candidate
count, transaction precision and recall, escaped labelled transaction count and
amount, labelled-account activity, accounts flagged, time-to-flag count/median/
p90, availability-delay median/p90, reason-code distribution, runtime, and
throughput. It also states that AUPRC does not apply to deterministic binary
rule candidates.

Reproduction:

```sh
GOCACHE=/tmp/upisheild-go-cache go run ./cmd/batchsim \
  -mapping event_time/ordered_transactions.csv -out-dir event_time/m6_replay \
  -graph-window-seconds 86400 -max-accounts 520000
```
