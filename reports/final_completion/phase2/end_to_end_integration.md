# Live integration: successful path and observed failure modes

A deterministic six-transfer transaction fixture was replayed through the existing graph/rule replayer, not injected as a fabricated detector decision. The last19,500 transfer at source row5 produced account10003 with FANIN_3,FANOUT_3,HOLD_45M,PASSTHRU_96. It reached the local Redis-backed API, `/risk/10003`, a real TCP SSE reader and the Chrome dashboard. HTTP202 and native event capture are in `work/live_demo`; `dashboard_live.txt`/`dashboard_candidate.png` show the actual visible card and Redis backend. It is a synthetic engineering example, not a labeled laundering success or ML prediction.

![Verified worked-example candidate](dashboard_candidate.png)

The dashboard shows Model score:Not supplied, which is correct for a rule candidate. API `/risk` returns risk_score0 for absent model scores; that is not evidence of actual zero model risk. The dataset/event timestamps use the project's UTC convention, while the browser displays local IST:11:30UTC becomes17:00IST. API `detection_time` is the2026 wall creation time, distinct from2022 `detection_timestamp` event time. No event timestamps were shifted to improve timing.

A fresh post-benchmark page loaded100 recent candidates; its session counter was already100 before a new SSE event. One replayed candidate raised it to101 while visible cards stayed100. Thus the bounded display works, but the session counter counts bootstrap records as well as live events; it is not strictly 'events received since open'. AX evidence is in `dashboard_after_benchmark.txt`. Initial clear screenshot above contains the full expected candidate; later bulk screenshot is a queue view.

## Verified statuses

| Check | Actual result |
|---|---|
| Normal fixture propagation | PASS: each of3 runs generated/accepted1100 candidates;1000 measured after warmup; no failed/rejected HTTP sends |
| Single payload ID duplication | PASS within healthy active-stream traces:0 duplicate flag.id values. These are JSON candidate IDs; no SSE protocol id frame is emitted |
| Default queue zero-loss | FAIL:831/1100 dropped before API with default256-slot queue |
| Configured finite-burst zero-loss | PASS within tested4096 queue fixture; no inferred hub delivery drops |
| API safety rejection | PASS: client automatic-decision/release and malformed/negative requests rejected; exact status/bodies in live_failure_and_ttl_checks.json |
| Default24h TTL refresh | PASS: measuredPTTL counts down and refreshes close to86,400,000ms |
| Compressed2s account expiration | PASS: expired account lookup returnsflagged:false |
| Recent list TTL consistency | FAIL: same expired account remains in the refreshed recent list |
| Runtime Redis outage availability | PASS: backend switches to memory, newPOST returns202, manual-only preserved |
| Fallback expiration consistency | FAIL: previously expired account becomesflagged:true after fallback |
| SSE reconnect recovery | FAIL/unsupported: candidate posted while disconnected was not replayed even with Last-Event-ID |
| Dashboard normal synchronization | PASS: actualChrome card, expected reasons, manual-only, visible queue≤100 |
| Dashboard exactly-once/reconnect/render timing | UNVERIFIED/unsupported: no client ID deduplication, protocol resume or rendering p99 telemetry |
| Corrected currency adapter→API→dashboard | UNVERIFIED: raw-ledger adapter and live single-amount replay remain separate paths |

## Delivery, TTL and identifier limits

Healthy-stream payload IDs are assigned by RedisINCR. Repeating the same business payload creates a new candidate ID; no idempotency key or exactly-once business-event contract exists. The SSE wire sends event/data but no id field, and ignores Last-Event-ID. The dashboard reconnects by creating a new EventSource, with no durable replay or deduplication. A healthy-session duplicate test does not certify reconnection delivery.

Health's dropped_events adds bounded recent-history evictions and hub subscriber drops. At the failure-test snapshot all5635 were history evictions, with inferred hub drops0. These are not the replay client's831 queue drops, which never reached the server. Expected display rotation at100 cards is another separate bounded-history behavior.

Storage uses JSON strings with RedisSET and a bounded recent list, rather than the literal Redis hash representation described in the synopsis. This is a documented implementation deviation, not a reason to claim a nonexistent HSET test.

The default24h TTL was measured decreasing/refreshed. Natural24h expiration is **untested**, without waiting a day. An isolated2s test proved per-account Redis expiration. Because the recent list TTL refreshes as a whole, old entries survive while other accounts refresh the list. The fallback store has no TTL, so an expired primary record can reappear after outage. This can display stale risk even though financial actions remain disabled. These failures are preserved as evidence, not waived by passing unit tests.

Independent short-TTL Redis was stopped only as a deliberate failure test. Existing user Redis/API processes on16379/18080 were never stopped. All newly started services bind loopback only and are cleaned up after verification; no production deployment occurred.
