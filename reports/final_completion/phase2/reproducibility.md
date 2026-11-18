# Reproduction, tests and preserved artifacts

Branch:completion/performance-phase2-20261112. All new verification source is under `experimental/completionphase2/`; no production application source was changed. The trace copy differs only by package name, an arrival timestamp field and an optional timestamp callback before async enqueue. Production graph/detectors/API/Redis code are reused. Existing Phase1/1B code and historical outputs remain protected.

Tests:132 Go test cases passed,0 failed,0 skipped with `UPISHIELD_REDIS_TEST_ADDR=127.0.0.1:26379`. Unlike previous skipped runs, all4 Redis integration tests actually ran. API/store/replayer race tests passed; `internal/api` has no separate test files. Python regression:59 passed, excluding unrelated review-workflow tests; no review pilot or fit ran. These passing regressions do not negate the separate live expiration/reconnect/overload failures.

All428 pre-existing protected hashes matched, including Phase1/1B evidence, datasets, model/threshold/preprocessing artifacts, production source and unrelated review files. Four releases remain manual_review_only and automated_actions_allowed=false. Source/benchmark hashes and raw measurement records are in `verification_evidence.json`. Docker is absent, so Compose was **not executed**; inspecting YAML is not a Compose pass. Natural24h TTL expiry remains untested. Prior benchmark records were not overwritten.

## Local commands used

Start from the project and use unused loopback ports. Do not stop existing user services or reuse completed evidence directories:

```bash
cd /Users/prasadhemadri99/Desktop/upisheild
go build -o /tmp/upishield-p2-api ./cmd/api
go build -o /tmp/upishield-p2-batchsim ./cmd/batchsim
go build -o /tmp/upishield-p2-e2e ./experimental/completionphase2/cmd
redis-server --bind 127.0.0.1 --port 26379 --save "" --appendonly no
```

In a second Terminal:

```bash
cd /Users/prasadhemadri99/Desktop/upisheild
/tmp/upishield-p2-api -addr 127.0.0.1:28080 -redis-addr 127.0.0.1:26379 -candidate-ttl 24h
```

In a third Terminal, use a new output path:

```bash
cd /Users/prasadhemadri99/Desktop/upisheild
/tmp/upishield-p2-e2e -out reports/final_completion/phase2/work/reproduce_e2e_new -queue 4096
go run ./cmd/riskbench -api-url http://127.0.0.1:28080 -redis-addr 127.0.0.1:26379 -account 98129999 -samples 10000 -warmup 100
go run ./cmd/deliverybench -api-url http://127.0.0.1:28080 -samples 1000 -warmup 20
UPISHIELD_REDIS_TEST_ADDR=127.0.0.1:26379 GOCACHE=/tmp/upisheild-go-cache go test -count=1 ./...
```

For native core measurements, use a fresh directory and the original locally supplied ledger/mapping:

```bash
mkdir -p reports/final_completion/phase2/work/reproduce_core_new
/usr/bin/time -l -o reports/final_completion/phase2/work/reproduce_core_new/native_resources.txt  /tmp/upishield-p2-batchsim -mapping event_time/ordered_transactions.csv -raw-input HI-Small_Trans.csv  -out-dir reports/final_completion/phase2/work/reproduce_core_new -graph-window-seconds 86400
```

The failure script assumes a **separate test-owned Redis26380/API28081 with2s TTL** and deliberately shuts that Redis down. Do not point it at a user/production service. The original failure evidence is already preserved; repeating it is not required to inspect this audit. No FLUSH or deletion of user data occurred. Three audit-specific regression tests also passed, covering semantic-version parsing, drop denominators and warmup/ID accounting (`audit_evidence_tests.txt`). The report builder revalidates existing official runs, logs and protected hashes; rerunning it trains nothing. A report parser initially treated Redis semantic version8.10.2 as a number; parsing was corrected without changing measurements. The original error is preserved in `work/report_parser_failure.txt`. No commit, push or production deployment was attempted.
