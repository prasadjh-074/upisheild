# Measured performance and scope

| Commitment | Status |
|---|---|
| throughput >=5000 transactions/s | PASS for full-data corrected offline core; sustained full-data Redis/UI throughput UNVERIFIED |
| end-to-end p99 <=1000ms | PASS to active SSE client in configured fixture; full dashboard-render p99 UNVERIFIED |
| Redis HTTP lookup p99 <=10ms | PASS for tested local hot-account workload |
| peak memory <=2000000000 bytes | PASS for full-data core process; combined full-data live-stack peak UNVERIFIED |
| payment-time availability <100ms | PASS for existing-flag lookup only; preauthorization scoring UNVERIFIED |
| zero unexpected dropped candidates | FAIL under default burst; PASS only for tested4096-queue fixture |
| per-account TTL expiry and refresh | PASS while Redis healthy; expiration consistency FAIL in recent list and fallback |
| reliable SSE reconnect | FAIL for recovery of missed events; live delivery PASS |
| corrected currency-aware full live integration | UNVERIFIED |
| frozen experimental ML shared train/serve schema | NOT INTEGRATED |
| Docker Compose | UNTESTED: Docker unavailable |
| general within-seconds laundering discovery | NOT ESTABLISHED; event processing is distinct from labeled-activity TTF |
| manual-review-only / no financial actions | PASS in tested normal/failure paths and four preserved release files |

## Hardware and workload

```json
{
  "CPU": "Apple M2",
  "logical_CPUs": 8,
  "RAM_bytes": 17179869184,
  "macOS": "26.2",
  "Go": "go version go1.27.3 darwin/arm64",
  "Python": "Python 3.14.3",
  "Redis": "Redis server v=8.10.2 sha=00000000:1 malloc=libc bits=64 build=764b3e45065a66fb",
  "Docker_available": false
}
```

Single local laptop, loopback HTTP/TCP, current compiled application. No production or remote service was deployed. Core runs were sequential, each with a fresh process/empty graph and the full5,078,345-row ledger; no intra-run warmup rows were excluded. File/cache warming is not controlled; the benchmark includes raw loading, alignment, hashing, graph work and all three output files. Native `/usr/bin/time -l` supplies full process wall,user/system CPU and maxRSS in bytes on macOS. CPU percentage is relative to one core; Go runtime may use the eight available CPUs. This is process utilization, not whole-machine monitoring. Existing unrelated user services were left running.

| Repeat | Rows | Full wall(s) | Events/s | Peak RSS(bytes) | User CPU(s) | System CPU(s) | CPU % of1core |
|---|---|---|---|---|---|---|---|
| 1 | 5078345 | 34.88 | 145594.75 | 1663942656 | 37.85 | 2.22 | 114.9 |
| 2 | 5078345 | 33.26 | 152686.26 | 1635647488 | 37.57 | 1.75 | 118.2 |
| 3 | 5078345 | 34.31 | 148013.55 | 1643888640 | 38.14 | 2.02 | 117.1 |

## Instrumented live fixture

Each repetition replays1100 independent six-transfer worked-example cases:6600 transactions,1100 expected rule candidates; first100 successful candidates are warmup and1000 are measured. Labels are all0 and irrelevant to functional expectations. Producer graph processing is sequential; one bounded asynchronous HTTP worker and one active native SSE benchmark reader are used. Browser tab was closed during latency runs. Candidate processing and SSE receipt use the same process monotonic clock, without subtracting ledger2022 timestamps from2026 wall times.

An observation-only copy of the existing replayer adds timestamps around source-row availability, grouping/expiration, detector work and enqueue. It uses unchanged production graph/detector/API/Redis code; no application source was modified. The fixture is single-unit because the live replayer accepts a single Amount field. It does not certify full-data multi-currency live integration. Measurements include tracing overhead.

| Repeat | Whole run(s) | Replay events/s | Accepted | E2E p50(ms) | p95(ms) | p99(ms) | Queue p99(ms) | Detector p99(ms) |
|---|---|---|---|---|---|---|---|---|
| 1 | 0.757144708 | 8743.355205701884 | 1100 | 333.348 | 557.101 | 577.077542 | 534.374458 | 0.010083 |
| 2 | 0.764056333 | 8662.60340603827 | 1100 | 335.235958 | 562.703625 | 582.692542 | 541.043916 | 0.009958 |
| 3 | 0.82066825 | 8065.230607550156 | 1100 | 357.899417 | 621.566875 | 633.522791 | 591.908958 | 0.009708 |

End-to-end here means CSV row read-ready→timestamp-group buffering/expiration→graph/detector/candidate→async queue→HTTP/API→Redis→one native SSE client. It excludes browser paint, analyst completion and intentionally paced real time (all runs use speed0). Stage quantiles overlap in scope and **must not be added** to manufacture an end-to-end percentile. API POST roundtrip, POST-to-SSE, queue delay and detector processing are separately retained in JSON. SSE receipt may precede POST response receipt; this is not negative server latency. A production dashboard-render p99 remains unverified.

The default256 queue dropped831 of1100 candidates; only269 were accepted. Its successful-subset p99 cannot qualify a zero-loss SLA. One worker draining Redis-backed HTTP requests cannot absorb the detector's unpaced burst. Queue4096 absorbed this finite fixture with zero drops in all repeats, but does not establish unlimited sustained throughput or prevent backlog latency on larger bursts. No default setting was changed.

## Real Redis lookup

| Repeat | Measured requests | Successful | Errors | Warmup | p50(ms) | p95(ms) | p99(ms) |
|---|---|---|---|---|---|---|---|
| 1 | 10000 | 10000 | 0 | 100 | 0.2 | 0.25 | 0.408 |
| 2 | 10000 | 10000 | 0 | 100 | 0.2 | 0.236 | 0.329 |
| 3 | 10000 | 10000 | 0 | 100 | 0.204 | 0.288 | 0.492 |

One sequential HTTP client repeatedly looks up one seeded hot account; connection reuse and local cache apply. Each request is timed through response-body drain. No broad cold-key/concurrent-bank workload is claimed. The10ms lookup target passes this workload; prior0.117/0.183ms results remain historical evidence and were not overwritten by these new observations. The `/risk` JSON field `latency_ms:0` on missing accounts is a placeholder, not this measurement.

## Independent POST-to-SSE transport microbenchmark

| Repeat | Samples | Warmup | Errors | p50(ms) | p95(ms) | p99(ms) |
|---|---|---|---|---|---|---|
| 1 | 1000 | 20 | 0 | 0.492 | 0.62 | 0.744 |
| 2 | 1000 | 20 | 0 | 0.493 | 0.636 | 0.893 |
| 3 | 1000 | 20 | 0 | 0.501 | 0.812 | 1.141 |

This narrower measurement covers API validation, Redis persistence and delivery to one active SSE client. It excludes graph/detection, candidate queue and browser rendering. It must not replace the traced end-to-end result. API/Redis were running during core tests but not under full-dataset candidate traffic; their simultaneous full-stack peak memory is unverified. Corrected-core maxRSS passes2GB, not an unmeasured full-system bound.
