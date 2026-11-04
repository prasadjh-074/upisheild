# Corrected replay memory measurement note

The corrected detector replay was executed without API delivery and without
pacing. Go runtime memory was measured from the benchmark's `runtime.MemStats`:
peak `HeapAlloc` was 735,793,944 bytes and peak `Sys` was 971,525,608 bytes.
`Sys` is Go runtime memory, not operating-system resident set size.

An OS-level sample was attempted separately with:

```sh
GOCACHE=/tmp/upisheild-go-cache go build -o /private/tmp/upisheild-replayer-corrected ./cmd/replayer
/usr/bin/time -l /private/tmp/upisheild-replayer-corrected \
  -input event_time/ordered_transactions.csv -speed 0 -policy rules -api-url '' \
  -metrics-out /private/tmp/replay_full_no_pacing_rules_corrected_rss_20261103.json
```

The command completed the replay in 77.47 seconds but macOS `/usr/bin/time -l`
did not emit a maximum-RSS field in this managed environment and reported
`sysctl kern.clockrate: Operation not permitted`. A separate `ps` RSS sampler
is also blocked by the environment. Therefore OS-level peak RSS is unavailable;
the Go `Sys` value must not be reported as RSS.
