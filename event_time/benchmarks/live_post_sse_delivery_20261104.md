# Live Redis, API, SSE, and delivery check — 2026-11-04

## Result

A temporary local Redis 8.10.2 instance and the API were started on
`127.0.0.1:16379` and `127.0.0.1:18080`, with a 5-second candidate TTL. The
Redis instance used a temporary directory with persistence disabled. No other
Redis/API process was stopped or modified.

The API health response reported `store: redis`. A synthetic POST returned
HTTP 202; `/risk/{account}` returned the stored candidate as
`manual_review_only`. A live `/events` connection received the matching
`event: flag` frame. The browser renderer was not part of this check.

The account TTL started at 4,983 ms. After the configured 5 seconds,
`PTTL` returned `-2` (key absent) and `/risk/{account}` reported
`"flagged": false`. This verifies short-TTL expiration in the live Redis/API
path. A full 24-hour wait was not performed; the earlier 24-hour TTL refresh
check remains the evidence for that configuration.

## Latency

`cmd/deliverybench` measured 1,000 sequential candidate POST-to-SSE deliveries
after 20 warmups: 1,000 successful, 0 errors; p50 0.356 ms, p95 0.530 ms,
and p99 0.864 ms. Timing starts before POST and ends when the matching event
arrives at one active SSE client. It includes API validation, Redis persistence,
and SSE delivery. It excludes detector/feature processing and browser rendering,
so this is API delivery evidence, not a complete transaction-to-browser p99.

A separate 10,000-request `/risk/{account}` benchmark completed with 10,000
successes and 0 errors: p50 0.136 ms, p95 0.170 ms, p99 0.275 ms. Both local
lookup runs recorded for this project were below the 10 ms target.

The Redis-backed API and flags integration packages passed against the
same temporary Redis instance:

```sh
UPISHIELD_REDIS_TEST_ADDR=127.0.0.1:16379 \
  GOCACHE=/tmp/upisheild-go-cache \
  go test -count=1 ./cmd/api ./internal/flags
```

## Reproduce

Start temporary Redis in one terminal:

```sh
mkdir -p /private/tmp/upisheild-live-verify-redis
redis-server --bind 127.0.0.1 --port 16379 \
  --save '' --appendonly no \
  --dir /private/tmp/upisheild-live-verify-redis
```

Start the API in a second terminal:

```sh
cd /Users/<your-user>/Desktop/upisheild
UPISHIELD_REDIS_ADDR=127.0.0.1:16379 \
UPISHIELD_CANDIDATE_TTL=5s \
  go run ./cmd/api -addr 127.0.0.1:18080
```

In a third terminal, run the delivery and lookup measurements:

```sh
cd /Users/<your-user>/Desktop/upisheild
GOCACHE=/tmp/upisheild-go-cache \
  go run ./cmd/deliverybench \
    -api-url http://127.0.0.1:18080 \
    -samples 1000 -warmup 20 -timeout 5s

GOCACHE=/tmp/upisheild-go-cache \
  go run ./cmd/riskbench \
    -api-url http://127.0.0.1:18080 \
    -redis-addr 127.0.0.1:16379 \
    -account 42 -samples 10000 -warmup 100
```

To capture a visible SSE frame, open a fourth terminal and run:

```sh
curl -sN --max-time 15 http://127.0.0.1:18080/events
```

Post a candidate from another terminal while that connection is open:

```sh
curl -i -X POST http://127.0.0.1:18080/api/flags \
  -H 'Content-Type: application/json' \
  -d '{"account_id":"981234568","event_timestamp":1700000200,"detection_timestamp":1700000200,"amount":150,"model_score":0.84,"reason_codes":["FANIN_3"]}'
```

The SSE terminal should show an `event: flag` frame. To verify short-TTL
expiry, query the corresponding Redis key with `PTTL` before and after five
seconds and then fetch `/risk/981234568`. Stop only the Redis and API processes
started for this check with Ctrl-C.

The machine-readable evidence is in `live_post_sse_delivery_20261104.json`.
