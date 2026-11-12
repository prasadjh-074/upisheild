# Reproduction instructions

Use a native Mac terminal from the project root. These commands use isolated ports; first verify they are free. Leave an existing Redis or API process running. This starts an academic local demo, not a production deployment. Required: Go, Redis, and the existing project Python environment. Docker is optional and untested.

## Terminal 1 Redis

```bash
cd /Users/prasadhemadri99/Desktop/upisheild
lsof -nP -iTCP:26389 -sTCP:LISTEN
redis-server --bind 127.0.0.1 --port 26389 --save '' --appendonly no
```

If `lsof` shows a listener, choose another unused port and substitute it consistently. Do not stop a process you did not start. This test Redis is deliberately nonpersistent; no crash-durability claim follows.

## Terminal 2 API

```bash
cd /Users/prasadhemadri99/Desktop/upisheild
UPISHIELD_REDIS_ADDR=127.0.0.1:26389 UPISHIELD_CANDIDATE_TTL=24h \
GOCACHE=/tmp/upisheild-go-cache go run ./cmd/api -addr 127.0.0.1:28090
```

## Terminal 3 checks

```bash
cd /Users/prasadhemadri99/Desktop/upisheild
curl --fail http://127.0.0.1:28090/health
UPISHIELD_REDIS_TEST_ADDR=127.0.0.1:26389 GOCACHE=/tmp/upisheild-go-cache \
go test -count=1 ./...
UPISHIELD_REDIS_TEST_ADDR=127.0.0.1:26389 GOCACHE=/tmp/upisheild-go-cache \
go test -race -count=1 ./internal/flags ./internal/api ./internal/replayer ./internal/batchsim ./cmd/api
PYTHONDONTWRITEBYTECODE=1 venv/bin/python experimental/completionphase3/python_regression.py
```

The Python command runs regression tests only; it performs no model fitting or review pilot. Small numerical test fixtures are not a new training run.

For a fresh default-queue measurement, choose a never-used output folder:

```bash
cd /Users/prasadhemadri99/Desktop/upisheild
GOCACHE=/tmp/upisheild-go-cache go run ./experimental/completionphase3/cmd \
  -api http://127.0.0.1:28090 -queue 256 -cases 1100 -warmup 100 \
  -out /private/tmp/upisheild_phase3_fresh_burst
GOCACHE=/tmp/upisheild-go-cache go run ./cmd/riskbench \
  -api-url http://127.0.0.1:28090 -redis-addr 127.0.0.1:26389 \
  -account 10003 -samples 10000 -warmup 100
```

The trace adapter copies the production queue implementation and adds timestamps around source readiness and detector work. It uses the production graph, detector, API and stores. The fixture has all-zero engineering labels and is not accuracy evidence. Source readiness starts after reading/validating a CSV row. Stage latency excludes browser paint. Raw Phase 3 evidence stays preserved; never overwrite an official benchmark directory.

The destructive outage script `experimental/completionphase3/live_checks.py` assumes test-owned Redis 26390/API 28091 and checks the recorded Redis PID before shutdown. Do not run it against user services. It is not needed for the teacher demo. No FLUSH operation is used.

Shutdown: press Ctrl-C in terminals that started the API and test Redis. Stop only your own processes. Do not use global `pkill` or `killall`.

## Full corrected offline comparison

Historical evidence already exists. Reproducing it needs the original local ledger and ordered mapping, which are intentionally excluded from Git/submission. It writes to a new directory:

```bash
cd /Users/prasadhemadri99/Desktop/upisheild
GOCACHE=/tmp/upisheild-go-cache go run ./cmd/batchsim \
  -mapping event_time/ordered_transactions.csv -raw-input HI-Small_Trans.csv \
  -graph-window-seconds 86400 -out-dir /private/tmp/upisheild_phase3_fresh_currency_comparison
```

The corrected offline currency engine is not interchangeable with the legacy cleaned live replayer. No model promotion, saved-threshold change or reviewer-label ingestion is part of reproduction.
