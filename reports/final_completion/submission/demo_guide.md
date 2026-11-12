# Teacher demonstration guide

Present UPIShield as an academic manual-review prototype. It emits review candidates and explanations; it does not decide that a customer committed a crime or automatically block a transaction.

1. Start Redis and the API using `reproduction_instructions.md`. Open `http://127.0.0.1:28090/` in a browser. Check that the page says Manual review only and Redis-backed candidate store. A fresh page's session count starts at zero even when recent cards are loaded.
2. In a third terminal open the SSE stream:

```bash
cd /Users/prasadhemadri99/Desktop/upisheild
curl -N -H 'Accept: text/event-stream' http://127.0.0.1:28090/events
```

3. Keep that terminal open. In a fourth terminal replay the six-transfer worked example through the real graph and rules. Use a fresh output folder:

```bash
cd /Users/prasadhemadri99/Desktop/upisheild
GOCACHE=/tmp/upisheild-go-cache go run ./experimental/completionphase3/cmd \
  -api http://127.0.0.1:28090 -queue 256 -cases 1 -warmup 0 \
  -out /private/tmp/upisheild_teacher_demo_fresh
```

4. Show account 10003, source row 5, amount 19,500, and FANIN_3, FANOUT_3, PASSTHRU_96, HOLD_45M. The model score correctly says Not supplied because this demonstration uses rules. The single-unit fixture is INR by construction; the legacy card does not supply currency metadata. Browser local time may show 17:00 IST for the example's 11:30 UTC. A candidate event has an SSE wire `id:` as well as a JSON payload ID; those identifiers have different purposes.
5. Explain the timing: three credits total 60,000; three outgoing transfers total 57,500. Last credit 10:45 to trigger 11:30 is 45-minute holding. First relevant activity 10:00 to flag 11:30 is 90-minute time-to-flag. Processing and SSE latency are milliseconds and do not replace these durations.
6. Check lookup in a fifth terminal:

```bash
cd /Users/prasadhemadri99/Desktop/upisheild
curl --fail http://127.0.0.1:28090/risk/10003
curl --fail http://127.0.0.1:28090/health
```

7. Show the retained screenshot and SSE capture in this folder if a live demo cannot run. These are actual Phase 3 evidence, not a new live observation. Do not say a replayed historical ledger timestamp is the current detection wall clock.
8. State limitations: rules have 0.1482% transaction precision and 5.0995% recall on the full synthetic ledger. Frozen corrected ML has historical 66.89% precision and 50.47% recall, but independent/general non-ACH detection is unproven. The legacy event-time v1 remains 6.54% precision and 0.56% recall. All releases stay manual-only.

Fresh lookup benchmark: 10,000 successes, zero errors, p99 0.155 ms for one local hot account. Default-queue source-to-SSE fixture p99 is at most 403.871 ms across three quiet repeats, excluding browser rendering. Full-data live-stack targets, natural 24-hour expiry and Docker Compose remain unverified. There is no automated financial-action step to demonstrate.
