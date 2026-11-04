# API delivery sample — 2026-11-03

Status: unavailable in this managed environment.

The no-pacing core processor measurement is recorded in
`replay_full_no_pacing_rules_final_20261103.json`. It intentionally ran with API
delivery disabled (`-api-url ''`), so its latency and throughput do not include
HTTP delivery.

## Attempted bounded delivery measurement

The API was started with:

```sh
UPISHIELD_REDIS_ADDR= \
  go run ./cmd/api -addr 127.0.0.1:8080
```

The process failed before serving requests:

```text
panic: listen tcp 127.0.0.1:8080: bind: operation not permitted
```

The corresponding bounded sample command was not run because no API endpoint
was available. Therefore there is no defensible API sample count, error count,
p50, p95, or p99 from this environment. No HTTP, browser, deliberate replay
pacing, or time-to-flag latency has been mixed into the core processor report.

## Exact command for an unrestricted local terminal

Start the API in one terminal, then run:

```sh
UPISHIELD_REDIS_ADDR=127.0.0.1:6379 \
  go run ./cmd/api -addr 127.0.0.1:8080

go run ./cmd/replayer \
  -input event_time/ordered_transactions.csv \
  -speed 1000 -max-events 50000 -policy rules \
  -api-url http://127.0.0.1:8080 \
  -metrics-out event_time/benchmarks/api_delivery_sample_50k.json
```

The resulting JSON will contain the accepted/rejected/failed/dropped delivery
counters. For `/risk/{account}` latency, use the separate `cmd/riskbench`
procedure documented in `cmd/api/README.md`.
