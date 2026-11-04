# Controlled-speed event-time replayer

`cmd/replayer` replays the existing `event_time/ordered_transactions.csv` without rewriting it. It validates timestamp ascending, then source-row ascending ordering and applies each equal-timestamp group against the graph state that existed before that group. The group is ingested only after all of its candidates are decided, so same-timestamp events cannot leak information to one another.

All emitted candidates are `manual_review_only`; this command never authorizes automated action. Rules mode is the default and uses the existing bounded fan-in, fan-out, pass-through, cycle, and chain detectors. ML mode loads the existing event-time v1 model, threshold, and release guard unchanged. The JSON report records zero ML candidates at the loaded threshold as `ml_zero_candidates_at_threshold`; if the loaded safe fallback is exactly `1.0`, it additionally records `ml_safe_threshold_zero_candidates`.

## Reproduce the benchmark configurations

The commands write new files and refuse to overwrite an existing metrics path.

```bash
# Small 1x demo (no timestamp gap in the first group, so it completes promptly)
go run ./cmd/replayer -input event_time/ordered_transactions.csv -speed 1 -max-events 100 -policy rules -metrics-out event_time/benchmarks/demo_1x.json

# Bounded 100x replay
go run ./cmd/replayer -input event_time/ordered_transactions.csv -speed 100 -max-events 1000 -policy rules -metrics-out event_time/benchmarks/replay_100x.json

# No-pacing throughput measurement (speed 0 is the explicit benchmark mode)
go run ./cmd/replayer -input event_time/ordered_transactions.csv -speed 0 -max-events 10000 -policy rules -metrics-out event_time/benchmarks/replay_no_pacing.json
```

`-start-row N` begins at source-row offset `N` while still validating the complete input ordering. `-max-events N` bounds the number of replayed rows. `-speed` accepts `0` (no intentional pacing) or `1` through `1000`. Pacing uses one fixed replay anchor: target wall time is replay start plus event-time delta divided by speed, and all rows in a timestamp group are processed together.

## Local dashboard demo

Start the local dashboard and its existing candidate replay in one process:

```bash
go run ./cmd/dashboarddemo -addr 127.0.0.1:8080 -input event_time/m6/streaming_flags.csv -rate 5
```

Open <http://127.0.0.1:8080/>. The dashboard remains manual-review-only.

## API-connected replayer

With the local API already running, delivery is asynchronous and bounded. A slow API cannot stall graph processing; queued, accepted, rejected, failed, and dropped deliveries are reported in the metrics JSON.

```bash
go run ./cmd/replayer -input event_time/ordered_transactions.csv -speed 1000 -max-events 1000 -policy rules -api-url http://127.0.0.1:8080 -metrics-out event_time/benchmarks/api_rules_1000x.json
```

## Metrics interpretation

The JSON report includes rows and timestamp groups, throughput, candidate and delivery counts, bounded-queue drops, runtime heap/system observations, and p50/p95/p99 processing latency. Processing latency is measured from the start of a row's candidate decision to the decision completion; it excludes intentional replay pacing and external browser-render time. Wall-clock runtime and throughput include pacing. No benchmark result is treated as evidence of a 5,000 events/s, sub-second p99, or sub-2GB target unless the generated report itself demonstrates it.

## Verified full no-pacing run

The reproducible full ordered-dataset measurement is:

```sh
GOCACHE=/tmp/upisheild-go-cache go run ./cmd/replayer \
  -input event_time/ordered_transactions.csv -speed 0 -policy rules \
  -api-url '' \
  -metrics-out event_time/benchmarks/replay_full_no_pacing_rules_final_20261103.json
```

It processed 5,078,345 rows and 15,018 timestamp groups in 78.152845541 s,
at 64,979.66 rows/s. Processing latency was p50 0.002292 ms, p95
0.004542 ms, and p99 0.006250 ms. Peak Go heap was 748,278,848 bytes and
peak Go runtime system memory was 974,687,720 bytes. There were zero late or
rejected events and zero work-budget exhaustions; the configured branching cap
was reached for some searches. See the JSON report for the complete counters
and machine details.

API delivery was deliberately disabled for that measurement. The bounded API
sample is documented in `api_delivery_sample_50k_20261103.md`; it could not be
run here because the managed environment rejected binding the API to
`127.0.0.1:8080`.

The primary report's memory fields are Go runtime measurements. An OS-level
peak RSS sample was attempted with `/usr/bin/time -l` and `ps`, but both
process-inspection paths were blocked by the managed environment; details are
in `replay_full_no_pacing_rules_final_memory_note_20261103.md`.
