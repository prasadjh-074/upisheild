# Reliability repairs and verification

The three Phase 2 failures were repaired and verified locally on 2026-11-12. The release remains manual-review-only. This establishes an academic prototype under stated conditions, not production readiness.

## Bounded candidate admission

The existing 256-slot async queue now blocks the producer until a slot is available. It no longer drops on overflow. Cancellation/closed admission returns false, increments the not-admitted counter, and makes replay return an error. Close stops admission, releases waiting producers, drains admitted work, and cancels delivery after 30 seconds. Sinks must honor context. Every admitted attempt is accounted as accepted, rejected or failed; there is no automatic HTTP retry because a lost response can conceal server acceptance.

Three quiet native bursts each processed 6600 fixture transactions and delivered 1100/1100 candidates through Redis and SSE with queue 256, one HTTP worker,100 warmup and 1000 measured samples. There were 0 queue drops,0 HTTP failures/rejections,0 duplicate payload IDs and no benchmark errors. Worst input-ready→SSE p99 was 403.871 ms. Ten repetitions of queue stress/cancellation/shutdown tests passed. Zero loss is established for these healthy finite bursts and graceful cooperative drain; it does not cover process crashes, unbounded sustained overload, ambiguous HTTP failures, beyond-retention storage, or distributed exactly-once processing.

An initial contended run before eliminating avoidable recent-list scans delivered 1100/1100 but had 4353.888 ms p99. It is retained in benchmark_results.json and classified as a failed latency observation for that earlier implementation/load. Three final quiet measurements are separately identified; this is not a guarantee under arbitrary CPU contention.

## One lifetime across Redis, recent and fallback

Every new accepted candidate receives a server-owned absolute expires_at. Redis uses absolute PXAT; recent lists filter entry deadlines; the bounded memory store uses the same deadline. Mirror reads deduplicate by ID and never refresh expiry. New candidate events can refresh an account with a new ID/deadline. Legacy records without a known absolute expiry are conservatively inactive; they are not assigned a fresh lifetime on read.

A runtime outage switches to bounded memory. Operations periodically retry recovery after a 1 s retry interval, copy only unexpired retained records, preserve IDs/deadlines, and advance the Redis ID sequence. Recovery is serialized with access. The supported topology is one API writer per Redis prefix, not multiple partitioned writers. The in-memory mirror retains at most 1000 recent candidates; older account state may be unavailable during an outage. It is not a durable ledger or complete all-account failover replica. Redis capacity evictions are exposed separately from SSE disconnects.

Real compressed 2 s tests verified countdown, refresh, account expiry, recent-list expiry, no stale fallback resurrection, Redis restart and unchanged recovered expiry. Default 24 h PTTL refresh was measured; natural 24 h expiry remains UNTESTED. Redis server clocks and API clocks must be synchronized. All five package race checks passed.

## Bounded SSE recovery

Each event has a wire id of process-epoch: sequence. Subscribe and replay selection share one lock. Last-Event-ID resumes strictly after the acknowledged cursor; an initial snapshot includes an atomic cursor for race-free connection. Retention is the latest 1000 events or 24 hours, whichever is shorter, in memory. Cursor expiry, invalid cursors or process restart produce an explicit reset event and snapshot reload. Expired candidates are not replayed as active.

A slow subscriber whose 128-slot live queue fills is disconnected rather than silently skipping later events. Browser-native EventSource retry preserves its cursor; replay supplies missed events inside the retained window. Duplicate card IDs are suppressed; the browser displays at most 100 active candidates, expires them locally, and counts only new session events. A reset cannot recover a full historical audit outside retention. API restarts lose replay memory; the epoch identifies that gap. Delivery to a connected browser is not an application-level durable acknowledgment.

Real disconnect/reconnect recovered two missed events in order with stable IDs, no replay of the acknowledged event, and an explicit reset after 1002 additional posts. Unit/race tests cover atomic subscribe, ordering, time/count expiry and overflow. Chrome showed one worked-example card, session count 1, visible 100 and no console errors. GUI offline/reconnect timing was not separately measured.

## Currency-aware fixture

Six INR transfers passed through the corrected currency book, causal detector, HTTP, Redis, lookup and native SSE. One 19500 INR candidate was emitted at source 5 with FANIN_3_6H and related reasons. A mixed USD-in/INR-out negative fixture produced no candidates. This is an engineering integration fixture, not full-ledger live currency verification. Existing cleaned replayer/API amounts carry no currency provenance; do not feed mixed-currency amounts to that legacy path or claim a full corrected experimental ML live integration.

## Regression and safety

152 Go tests passed,0 failed,0 skipped with real test-owned Redis.59 Python tests passed without fitting or pilot execution. Race tests passed for flags, API, replayer, currency simulator and API command; ten stress repetitions passed. 442 protected files retained their hashes; 8 expected serving-source repairs differ from the pre-change source snapshot. No immutable dataset, model, threshold, historical result, workbook or release-status file changed. All four releases remain manual_review_only and automated_actions_allowed=false.
