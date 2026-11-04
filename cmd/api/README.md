# UPIShield local review API

The API uses Redis when `UPISHIELD_REDIS_ADDR` or `-redis-addr` is configured.
Each account's latest candidate is stored with a configurable TTL (default
24h), refreshed when a newer candidate is accepted. If Redis is unavailable at
startup or fails later, the API uses its bounded in-memory fallback and keeps
serving candidates and SSE events. Every candidate remains
`manual_review_only`; no client field or route can enable automated blocking.

Routes:

- `GET /` — embedded vanilla HTML dashboard.
- `GET /events` — SSE stream; accepted candidates use event type `flag`.
- `GET /api/flags?limit=N` — newest bounded candidates and dropped-event count.
- `POST /api/flags` — validated candidate ingestion.
- `GET /risk/{account}` — compatibility lookup for the newest candidate.
- `GET /health` — store, subscriber, drop, and automation status.

Redis-enabled local demo:

```sh
docker compose up -d redis
UPISHIELD_REDIS_ADDR=127.0.0.1:6379 UPISHIELD_CANDIDATE_TTL=24h \
  go run ./cmd/api -addr 127.0.0.1:8080
```

The Compose file also defines an API service for a containerized demo:

```sh
docker compose up --build
```

In-memory fallback mode:

```sh
UPISHIELD_REDIS_ADDR= go run ./cmd/api -addr 127.0.0.1:8080
```

The active backend is visible in `GET /health` as `"store":"redis"` or
`"store":"memory"`. Redis address and TTL can also be supplied as
`-redis-addr` and `-candidate-ttl`.

Run the API, then replay existing M6 candidates:

```sh
go run ./cmd/api
go run ./cmd/flagreplay -input event_time/m6/streaming_flags.csv -api http://localhost:8080 -rate 5
```

The replay reads the protected candidate CSV without modifying it. Use
`-rate 0` for a fast smoke test or Ctrl-C to stop cleanly.

Measure successful Redis-backed risk lookup latency over the real local HTTP
path:

```sh
go run ./cmd/riskbench -api-url http://127.0.0.1:8080 \
  -redis-addr 127.0.0.1:6379 -account 42 -samples 10000 -warmup 100
```

The command reports sample count, successful requests, errors, p50, p95, p99,
Redis version, and machine details. It does not claim the synopsis p99 target
unless the measured p99 is below 10ms.
