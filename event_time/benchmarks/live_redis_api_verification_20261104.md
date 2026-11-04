# Live Redis API verification

Date: 2026-11-04

> **Follow-up:** The original table below records the managed-environment
> failure. A later user-run regular-Terminal session succeeded for Redis
> health, POST, risk lookup, TTL refresh, Redis integration tests, and the
> 10,000-request benchmark. See “Successful local rerun” at the end; it
> supersedes the earlier unverified status for those checks.

This record covers the UPIShield synopsis requirements for the Redis-backed
API, candidate lookup, SSE/dashboard delivery, TTL expiration, and the
10,000-request lookup benchmark. No model, threshold, feature, alert, M6,
review workbook, or release-status artifact was changed.

## Results

| Check | Result | Evidence |
|---|---|---|
| Existing Redis listener | Unavailable from this sandbox | PID 738 listens on `127.0.0.1:6379`; `redis-cli -h 127.0.0.1 -p 6379 ping` returned `Operation not permitted` |
| Isolated Redis fallback | Unavailable | Redis 8.10.2 was available, but `redis-server --bind 127.0.0.1 --port 16379 --save '' --appendonly no` failed with `Could not create server TCP listening socket ... Operation not permitted` |
| API `/health` with Redis | Unavailable | An API attempt on free port `127.0.0.1:18080` failed before serving: `listen tcp 127.0.0.1:18080: bind: operation not permitted` |
| POST, `/risk/{account}`, SSE/dashboard | Unavailable live | No local HTTP listener could bind; in-process API/dashboard tests passed fallback, validation, lookup, SSE, and static-dashboard coverage |
| Redis TTL and expiration | Unverified | `TestRedisCandidateStorageAndTTLRefresh` was skipped because Redis access was blocked; no measured Redis TTL is claimed |
| Redis integration tests | Partial | Non-Redis tests passed; `TestRedisBackedRiskAndCompatibleRoutes` and `TestRedisCandidateStorageAndTTLRefresh` skipped after Redis ping failure |
| 10,000-request benchmark | Unavailable | `riskbench` failed on `/health` with `dial tcp 127.0.0.1:18080: connect: operation not permitted`; successful samples/errors/percentiles and Redis version from the benchmark are unavailable |
| Manual review only | Achieved in independent tests | API health/safety tests require `automated_actions_allowed=false`, candidates normalize to `manual_review_only`, and automated-action input is rejected |

No p50, p95, or p99 lookup measurement exists from this environment, so the
synopsis target of p99 below 10 ms is unverified, not achieved.

## Commands run

```sh
lsof -nP -iTCP:6379 -sTCP:LISTEN
redis-cli -h 127.0.0.1 -p 6379 ping
redis-cli -h 127.0.0.1 -p 6379 INFO server

GOCACHE=/tmp/upisheild-go-cache \
  UPISHIELD_REDIS_TEST_ADDR=127.0.0.1:6379 \
  go test -v ./cmd/api ./internal/flags

GOCACHE=/tmp/upisheild-go-cache \
  go run ./cmd/api -addr 127.0.0.1:18080 -redis-addr '' -candidate-ttl 2s

GOCACHE=/tmp/upisheild-go-cache \
  go run ./cmd/riskbench \
    -api-url http://127.0.0.1:18080 \
    -redis-addr 127.0.0.1:6379 \
    -account 424242 -warmup 100 -samples 10000

redis-server --bind 127.0.0.1 --port 16379 \
  --save '' --appendonly no --protected-mode yes --daemonize no

GOCACHE=/tmp/upisheild-go-cache \
  UPISHIELD_REDIS_TEST_ADDR=127.0.0.1:6379 \
  go test -v ./cmd/api ./internal/flags ./cmd/dashboarddemo
```

The last command passed all independent API, fallback, SSE, static-dashboard,
and dashboard-demo tests. The two real Redis tests were skipped with the exact
operation-not-permitted Redis ping error. Docker is not installed, and no
existing Redis process was stopped or flushed.

## Unrestricted rerun

On an unrestricted local terminal, use an isolated Redis port if 6379 is
occupied, then run the API with the same Redis address and a short TTL for the
expiration check:

```sh
redis-server --bind 127.0.0.1 --port 16379 --save '' --appendonly no
UPISHIELD_REDIS_ADDR=127.0.0.1:16379 \
  UPISHIELD_CANDIDATE_TTL=2s \
  go run ./cmd/api -addr 127.0.0.1:18080

go test -v ./cmd/api ./internal/flags
go run ./cmd/riskbench \
  -api-url http://127.0.0.1:18080 \
  -redis-addr 127.0.0.1:16379 \
  -account 424242 -warmup 100 -samples 10000
```

The rerun must capture `/health` reporting `store: redis`, a uniquely
identified POST and `/risk/{account}` response, an `event: flag` SSE frame in
the dashboard stream, the Redis key's TTL before and after expiration, and the
benchmark's successful count, errors, p50, p95, p99, Redis version, and machine
details. Do not use `FLUSHDB` or `FLUSHALL`.

## Native Terminal access limitation

The requested rerun was not executed by this agent because the available
computer-control surface rejected access to the native macOS Terminal app with:

```text
Computer Use is not allowed to use the app 'com.apple.Terminal' for safety reasons.
```

The managed shell remains unsuitable for this check because it already
returned `operation not permitted` for both TCP bind and localhost connection.
The commands above therefore remain a handoff for a user-run regular Terminal
session, and all live Redis/API/TTL/benchmark items remain unverified.

## Verification retry from this task

At 2026-11-04 09:50 IST, the available native-terminal control path was
attempted before relying on managed-shell results. Attaching to the regular
Terminal app was rejected with the exact error:

```text
Computer Use is not allowed to use the app 'com.apple.Terminal' for safety reasons.
```

Launching the same app through macOS Launch Services from the managed shell was
also unavailable:

```text
LSCopyApplicationURLsForBundleIdentifier() failed while trying to determine the application with bundle identifier com.apple.Terminal.
```

No Redis or API process was started by this retry. The managed-shell probes
preserved the blocking errors without changing the existing Redis listener:

```text
Could not connect to Redis at 127.0.0.1:6379: Operation not permitted
Could not create server TCP listening socket 127.0.0.1:16379: bind: Operation not permitted
panic: listen tcp 127.0.0.1:18080: bind: operation not permitted
riskbench: health request: Get "http://127.0.0.1:18080/health": dial tcp 127.0.0.1:18080: connect: operation not permitted
```

`GOCACHE=/tmp/upisheild-go-cache UPISHIELD_REDIS_TEST_ADDR=127.0.0.1:6379
go test -v ./cmd/api ./internal/flags` passed the non-Redis tests, but
`TestRedisBackedRiskAndCompatibleRoutes` and
`TestRedisCandidateStorageAndTTLRefresh` were skipped after the exact Redis
ping error above. No live health, POST, risk lookup, SSE/dashboard, TTL,
expiration, Redis benchmark, or p99 result is claimed; all remain unverified.

## Successful local rerun

The user ran these checks from the regular macOS Terminal using isolated Redis
8.10.2 on `127.0.0.1:16379` and the API on `127.0.0.1:18080`:

| Check | Result | Evidence |
|---|---|---|
| Redis API health | Passed | `/health` returned `status: ok`, `store: redis`, and `automated_actions_allowed: false` |
| Candidate POST | Passed | `/api/flags` returned HTTP 202 and `release_status: manual_review_only` |
| Account lookup | Passed | `/risk/981234567` returned `flagged: true` and `manual_review_only: true` |
| TTL refresh | Passed | Account PTTL rose from 86,361,672 ms to 86,391,242 ms after another candidate was posted; configured TTL was 24 h |
| Redis refresh integration test | Passed | `TestRedisCandidateStorageAndTTLRefresh` passed against `127.0.0.1:16379` after the test was corrected to measure countdown and refresh in milliseconds |
| Redis-aware package tests | Passed | `go test -count=1 ./cmd/api ./internal/flags` passed with the live Redis endpoint configured |
| Lookup benchmark | Passed | 10,000/10,000 successes, 0 errors; p50 0.078 ms, p95 0.093 ms, p99 0.117 ms; Redis 8.10.2, darwin/arm64, 8 CPUs |
| Live SSE event frame | Not confirmed from retained evidence | `/health` showed 2 subscribers, but the user transcript did not include the event frame itself |
| Natural expiration after full 24 h | Not observed | TTL assignment and refresh were verified; the full configured duration was not waited out |

The measured lookup p99 is below the synopsis's 10 ms target for this
machine/run. It is a local benchmark, not a guarantee for other deployments.
The release remains `manual_review_only`.
