# Final synopsis traceability

Scope follows the original academic synopsis. PASS applies only to the evidence and scope named; it does not certify a production system.

| Synopsis requirement | Status | Test evidence | Measured result | Remaining limitation |
|---|---|---|---|---|
| M 1 ordered 1–1000 x replay | PASS | Go replayer/event-time tests | Ordered, timestamp-group isolated replay | Global batch sort loads ledger in memory |
| M2 rolling 24 h graph and stale-edge expiry | PASS | Phase 1 two full runs + graph/currency regressions | 5,078,345 rows; 15,018 groups | Active-window state and full input are separate memory costs |
| Currency-separated monetary state | PARTIAL | Currency live fixture and Phase 1 full-data core | INR positive reaches Redis/SSE; mixed-unit negative has zero flags | Legacy cleaned replayer has no currency fields; no full-data live currency claim |
| M 3 fan-in/out, pass-through and holding | PASS | Deterministic positive/negative/boundary tests | FANIN_3_6H, FANOUT_3, PASSTHRU_96, HOLD_45M | Heuristic thresholds; 5000 native units are not equal economic value across currencies |
| M 3 strictly temporal chains and cycles up to five hops | PASS | Positive/negative/time/amount/hop/cap regressions | Bounded chronological search | Branch 16/work 4096 can miss paths; FX flow paths excluded |
| Worked example timing and reasons | PASS | Currency live test + dashboard engineering demo | Last credit 10:45; flag 11:30; holding 45 min; first activity TTF 90 min | Engineering fixture is not laundering precision evidence |
| M 4 frozen LightGBM parity | PASS | Existing Go/Python parity + Phase 2 frozen audit | 12-input serving parity; 148-input frozen experiment preserved | No model retrained or promoted |
| M 4 corrected experimental training-serving contract | PARTIAL | Phase 2 ML integration audit | 83 raw/148 encoded vs legacy 12-input serving schema | Corrected experimental model not wired to live scorer |
| M 4 independent behavioural generalization | UNVERIFIED | Phase 5/6 reports | Historical frozen P 66.89%, R 50.47%; non-ACH R 0% | Historical test examined; no independent compatible labels |
| Cost-based threshold objective | PARTIAL | Training/evaluation reports | Validation-selected frozen thresholds retained | No approved cross-currency loss or false-alert cost |
| M 5 Redis expiry, refresh, fallback and recovery | PASS | Real short-TTL/restart tests + races | 2 s expiration consistent; recovery preserves original deadline and IDs | Single API writer; bounded memory fallback; not durable on API crash |
| Natural 24 h expiration | UNVERIFIED | Default PTTL measured near 24 h; compressed expiry tested | No 24 h wait performed | Untested; compressed test is not natural 24 h observation |
| M 5 Redis lookup p99<=10 ms | PASS | Fresh 10000-request riskbench | 10000 successes,0 errors, p99 0.155 ms | Local sequential hot account; not cold-key or bank scale |
| Default-queue burst admission and delivery | PASS | Three 1100-candidate native bursts; stress/cancel tests | 3300/3300 accepted,0 failed/rejected/dropped | Healthy local API/Redis, graceful/cooperative shutdown; no crash/exactly-once guarantee |
| SSE recovery and dashboard synchronization | PASS | Real Last-Event-ID reconnect + Chrome screenshot | Ordered replay, explicit reset, one live card, no browser errors | 1000 events or 24 h, process-local epoch; beyond window requires snapshot |
| M 6 same-detector streaming/daily/weekly | PASS | Two deterministic Phase 1 runs; Phase 2 reproduction | 178749 candidate records each; detector results identical | Batch compute is not shown slower; availability differs |
| TTF, precision/recall and exposure semantics | PASS | Phase 1 semantics audit and exact per-currency exposure | P 0.1482%, R 5.0995%; stream median 41700 s | TTF conditional on 176 detected; exposure proxy is not proven financial loss |
| General within-seconds laundering discovery | FAIL | Full-data TTF and weak detector precision | Median first-label TTF 41700 s, p90 381300 s | Processing speed does not establish early accurate detection |
| Throughput>=5000 events/s | PASS | Phase 2 three native complete core runs reused | 145595–152686 events/s | Offline corrected core; sustained full-data live-stack unverified |
| End-to-end p99<=1 second | PARTIAL | Three repaired default-queue fixture repetitions | Worst 403.871 ms to native SSE client | No browser-render or full-data live-stack p99; finite fixture only |
| Peak memory<=2 GB | PARTIAL | Phase 2 native maxRSS reused | Worst 1663942656 B corrected core | Combined full-data API/Redis/browser peak unverified |
| Pattern-level recall | PARTIAL | Phase 1 exact pattern joins; Phase 6 provenance audit | 3209 supplied records uniquely joined; allACH | No independent unseen-pattern holdout; non-ACH pattern labels missing |
| Docker Compose / optional monitoring | UNVERIFIED | Compose present; Docker unavailable | Not executed; no Grafana/Prometheus claim | Not required to demonstrate verified native local prototype |
| Manual review only and no financial actions | PASS | Four protected release files; rejection/safety tests | automated_actions_allowed=false | Human review needed; AI review outputs never training labels |
| Academic report, synopsis, slides and demo | PASS | Submission inventory + rendered visual QA | Dedicated academic submission package | No production readiness claim; upstream push intentionally not performed |
