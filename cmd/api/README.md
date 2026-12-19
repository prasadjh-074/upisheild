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

## Public synthetic demo on Render

Use a small synthetic candidate workload for the free demo. This API does not
load the research CSVs, graph state, model weights, or experimental thresholds.
All candidates remain `manual_review_only`, and automated actions stay disabled.

On Render, `RENDER=true` enables protected public-demo mode automatically.
Outside Render, select it explicitly with `-public-demo`. A missing or invalid
ingestion token prevents public-demo startup. The existing local development
handler keeps its prior behavior when public-demo mode is off.

Create a free Go web service from the branch containing this change. Use:

| Render field | Value |
| --- | --- |
| Root directory | Empty (repository root) |
| Build command | `go build -trimpath -o upishield-api ./cmd/api` |
| Start command | `./upishield-api -addr "0.0.0.0:$PORT" -public-demo` |
| Instance type | Free |
| Health check | `/health` |

Set these server-side environment variables in Render:

| Variable | Value |
| --- | --- |
| `UPISHIELD_REDIS_ADDR` | Private `rediss://default:PASSWORD@HOST:PORT` TCP connection URL from the Redis provider |
| `UPISHIELD_CANDIDATE_TTL` | `24h` |
| `UPISHIELD_INGEST_TOKEN` | A randomly generated secret with 32 to 256 printable ASCII characters and no spaces |
| `UPISHIELD_ALLOWED_ORIGIN` | Optional exact HTTPS frontend origin, e.g. `https://upishield-engineering.vercel.app` (no trailing slash) |

To generate the ingestion secret on macOS without displaying it, open Terminal
and run `openssl rand -hex 32 | pbcopy`, then paste it directly into the Render
secret field. Do not place this value in Git, browser bundles, URLs, screenshots,
or public example commands. The Redis URL also contains a credential. Startup
fallback messages intentionally omit Redis URLs and raw connection errors.

Only a trusted producer with `Authorization: Bearer <server-side secret>` can
submit `POST /api/flags`. Browser submissions are disabled, including from the
allowed frontend origin. Public GET/HEAD requests expose only the synthetic
demo's read endpoints. The server also permits its own HTTPS origin so the
embedded dashboard can read its SSE feed. Allowed-origin CORS permits GET/HEAD
and SSE cursor headers; it does not enable credentialed browser requests or cross-origin POST.
The middleware preserves streaming response interfaces used by SSE.

After deployment, inspect `/health` and confirm `store` is `redis` and
`automated_actions_allowed` is `false`. `store: memory` means fallback is active,
not a successful Redis verification. Anonymous candidate submission must return
401 and leave the store unchanged. A trusted producer submission must return
202, retain the manual-review decision, and arrive through `/events`.

The hosted engineering console currently uses a browser-only replay and a
`connect-src 'none'` policy. This backend preparation does not connect that
frontend automatically. Its hosted read adapter and exact API allowlist still
need to be configured and tested separately before claiming a live Vercel flow.
The embedded Go dashboard at `/` can use the same-origin read endpoints.

This is a single-instance educational demo. The SSE history and memory fallback
are process-local and bounded. Restarts, free-service sleep, provider command
limits and candidate TTL can remove or interrupt demo state. No sustained cloud
performance, production readiness, or independent ML validation is claimed.
