# Performance and regression evidence

Apple M2 / darwin arm64 /8CPU /16GiB, Go1.27.3, Python3.14, LightGBM4.7.0. Four fit runtimes/resources and actual parameters are recorded separately in results/*.json. No concurrent live-M4 benchmark is claimed.

- Complete Go suite: 158 passed, 0 failed, 0 skipped test events; raw go_tests.jsonl.
- Race tests: internal/flags, internal/api, internal/replayer, internal/batchsim, experimental/mlprecision and cmd/api, six packages passed.
- Python: baseline59 plus research8 =67 passed; separate captured logs. Dashboard client six VM/static checks passed; this is not a new Chrome-render inspection.
- Feature replay:5,078,345 rows twice, byte-identical extensions, independent all-row raw order alignment, finite checks and schema guards.
- Native Redis26399/API28100 isolated baseline fixture:6,600 transactions/1,100 candidates (100warmup/1,000timed), 1100 accepted, zero rejected/failed/dropped; duplicate IDs 0; manual review true; correct reasons. Input-ready→SSE p99 253.886542ms. This engineering fixture is not full-data live-stack verification or fraud accuracy evidence. Existing expiry/refresh/recovery/reconnect, queue/cancellation and API tests run against actual isolated Redis; no user's Redis data touched.
- Python encoded inference:256parity rows,100warmup,1,000 single-row timed predictions, p99 0.35555158000000003ms; see raw JSON for all percentiles.
- Go encoded inference:256parity rows,100warmup,10,000timed predictions, p99 0.039ms. Maximum Python/Go error2.168404344971009e-19 ≤1e-12. Native Go peakRSS12,058,624B; Python peakRSS163,954,688B. Go post-run heap1,785,912B and runtimeSys13,830,408B are distinct from native peak RSS.

Inference includes only encoded input processing and model scoring, excluding causal graph generation, preprocessing, queue/Redis/API/SSE/browser. No full integrated shadow latency or memory claim. Offline full replay wall times104.56s/160.98s exclude initial input load and were not quiet repeatable throughput benchmarks. Training RSS is not inference-state memory.

The existing system is unchanged and the regression fixture passes; this does not prove production durability, multihost scaling or real-world model generalization. Docker Compose and natural24h expiry are not newly tested. Separate existing submission is preserved.
