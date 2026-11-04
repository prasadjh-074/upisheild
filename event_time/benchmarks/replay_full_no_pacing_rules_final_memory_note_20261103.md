# Final replay memory measurement note - 2026-11-03

The final no-pacing replay JSON reports Go runtime memory separately:

- peak Go heap (`runtime.MemStats.HeapAlloc`): 748,278,848 bytes;
- peak Go runtime system memory (`runtime.MemStats.Sys`): 974,687,720 bytes.

These are not operating-system resident-set measurements. The same replay was
run under macOS `/usr/bin/time -l` using a compiled `cmd/replayer` binary. The
replay completed in 81.19 seconds, but `/usr/bin/time -l` emitted no maximum
resident-set value and reported `sysctl kern.clockrate: Operation not permitted`.
A direct `ps` RSS probe was also denied with `operation not permitted`.

Commands used:

```sh
GOCACHE=/tmp/upisheild-go-cache go build -o /private/tmp/upisheild-replayer-final ./cmd/replayer
/usr/bin/time -l /private/tmp/upisheild-replayer-final \
  -input event_time/ordered_transactions.csv -speed 0 -policy rules -api-url '' \
  -metrics-out /private/tmp/replay_full_no_pacing_rules_final_rss.json
ps -o pid=,rss=,command= -p <replayer-pid>
```

Therefore OS-level peak RSS is unavailable in this managed environment. The
2 GB memory target is not classified as achieved from Go `Sys`; it remains
unavailable pending an unrestricted OS-level RSS measurement.
