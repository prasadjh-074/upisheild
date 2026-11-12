# Final benchmark results

Fresh Phase 3 results are distinguished from reused Phase 2 core evidence. Hardware: AppleM2,8 CPUs,16 GiB, macOS 26.2, Go 1.27.3, Redis 8.10.2.

| Run | Queue | Transactions | Accepted | Errors/drops | Warmup/measured | Input-ready→SSE p99(ms) |
|---|---|---|---|---|---|---|
| 1 | 256 | 6600 | 1100 | 0/0 | 100/1000 | 263.958334 |
| 2 | 256 | 6600 | 1100 | 0/0 | 100/1000 | 403.870875 |
| 3 | 256 | 6600 | 1100 | 0/0 | 100/1000 | 393.887667 |

One producer, one HTTP worker, one native SSE reader, no replay pacing. Times use the same monotonic process clock; input readiness is after CSV read/validation, not disk acquisition. Backpressure may slow source consumption; throughput includes the full replay/drain duration. Browser rendering and analyst time are excluded. Stage percentiles overlap and must not be added. No full-data live-stack p99 is measured.

Lookup:10000 successes,0 errors,100 warmup, one sequential hot account, p50 0.104 ms, p95 0.119 ms, p99 0.155 ms. POST-start→SSE:1000 successes,0 errors,20 warmup, p50 0.297 ms, p95 0.559 ms, p99 0.631 ms. These narrower measurements do not replace source-to-SSE.

Reused Phase 2 full-data corrected core:5,078,345 rows,15,018 groups, three repetitions 145594.75–152686.26 events/s, maxRSS 1663942656 B. These core measurements did not include full-dataset API/Redis/browser traffic; combined stack memory and sustained live throughput remain unverified. Core detector code was unchanged in Phase 3. Prior benchmark history 0.275/.117/.183 ms and Phase 2 0.408/.329/.492 ms lookup p99 remains intact; these are different runs, not values to average into a new percentile.

Earlier Phase 2 queue 256 lost 831/1100; the new zero-loss runs supersede that behavior under the stated fixture. The initial preoptimization contended Phase 3 run had 4353.888 ms p99 with zero loss and remains recorded. Natural 24 h expiration and Compose are untested; neither is claimed passed. No fraud-detection-delay improvement follows from transport latency.
