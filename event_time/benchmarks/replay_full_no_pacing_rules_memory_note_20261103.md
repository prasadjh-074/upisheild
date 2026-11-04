# Memory measurement note — 2026-11-03

The full no-pacing replay JSON reports Go runtime memory:

- peak Go heap (`runtime.MemStats.HeapAlloc`): 741,505,984 bytes in the
  primary run;
- peak Go runtime system memory (`runtime.MemStats.Sys`): 966,954,472 bytes
  in the primary run.

An additional compiled-binary repeat was run under macOS `/usr/bin/time -l`.
The replay completed, but this managed environment denied the `ps` process
inspection used for peak RSS sampling and `/usr/bin/time -l` reported
`sysctl kern.clockrate: Operation not permitted` without a maximum-resident-set
value. Therefore an OS-level peak RSS is unavailable here. The report does not
silently equate Go runtime `Sys` with OS RSS; it labels both measurements and
records this limitation.

Attempted command shape:

```sh
GOCACHE=/tmp/upisheild-go-cache go build -o /private/tmp/upisheild-replayer-bench ./cmd/replayer
/usr/bin/time -l /private/tmp/upisheild-replayer-bench \
  -input event_time/ordered_transactions.csv -speed 0 -policy rules \
  -api-url '' -metrics-out /private/tmp/replay_full_no_pacing_rules_rss_20261103.json
```

The compiled repeat processed the same 5,078,345 rows and 15,018 groups in
78.480546208 s at 64,708.33 rows/s, with zero late/rejected events and zero
work-budget exhaustions. Its Go runtime `Sys` value was 967,020,008 bytes.
