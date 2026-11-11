# UPIShield verification record — 2026-11-03 (updated 2026-11-11)

## Demonstrated

- The exact supplied synopsis was read directly from the PDF provided for this project. It is a 10-page VTU synopsis and supplies the institute, course, team, guide, worked example, and performance targets.
- `GOCACHE=/tmp/upisheild-go-cache go test ./...` passed.
- Relevant Python checks passed with `PYTHONPATH=ml venv/bin/python -m unittest ...`: 18 tests, 0 failures.
- The exact six-transfer synopsis pass-through test is in
  `internal/batchsim/simulator_test.go`; the detector test is in
  `internal/detectors/rules_test.go`. They verify the 57,500/60,000 amount
  ratio, rounded `PASSTHRU_96`, `FANIN_3`, `FANOUT_3`, `HOLD_45M`, 11:30
  detection, ₹19,500 amount, and 90-minute streaming time-to-flag. The
  synopsis does not require `FANIN_3_6H`.
- The final full no-pacing rules replayer completed with API delivery disabled. Report: `event_time/benchmarks/replay_full_no_pacing_rules_final_20261103.json`.
- The source mapping hash remained `4a784da1097993ec917d74862113cb3a67f3a147bd757ec3432ed4cc25635606` before and after replay.
- The official final-detector M6 run is in `event_time/m6_final_20261103/` and
  used the full ordered mapping, graph window 86,400 seconds, and max accounts
  520,000. It processed 5,078,345 rows across 15,018 timestamp groups and
  emitted 591,590 candidates in each mode.
- A second run under `/private/tmp/upisheild-m6-final-rerun-20261104`
  produced byte-identical streaming, daily, and weekly flags. Semantic metrics
  were identical after excluding generated timestamps, output paths, runtime,
  and throughput. The prior-detector 513,267-candidate outputs under
  `event_time/m6/` remain unchanged as historical baseline evidence.
- Final-detector M6 time-to-flag medians are 22,260 s / 64,140 s / 312,660 s
  for streaming/daily/weekly; p90 values are 241,860 s / 298,380 s / 639,120 s.
  Escaped labelled amounts are ₹182,146,417,280.8152 / ₹182,304,881,674.1976 /
  ₹182,886,084,719.6931. AUPRC is inapplicable to deterministic binary rule
  candidates.
- Full replay: 5,078,345 rows, 15,018 timestamp groups, 78.152845541 s, 64,979.6558 rows/s; processing p50/p95/p99 0.002292/0.004542/0.006250 ms; peak Go heap 748,278,848 B; peak Go runtime `Sys` 974,687,720 B; 3,012,071 candidates; zero late/rejected events; zero work-budget exhaustions; 2,231,564 branching-cap hits.
- The managed-shell OS RSS attempt was blocked, but the user repeated the full replay in regular Terminal. `/usr/bin/time -l` measured maximum RSS 975,699,968 bytes and peak memory footprint 947,422,504 bytes. The 2 GB memory target was met in that one darwin/arm64 run; this is not a cross-machine guarantee. Evidence: `event_time/benchmarks/replay_full_no_pacing_rules_osrss_20261104.md` and `replay_full_no_pacing_rules_osrss_native_20261104.json`.
- Release status remains `manual_review_only` with `automated_actions_allowed=false` in `ml/release_status.json`, `event_time/release_status.json`, `event_time_v2/release_status.json`, and `event_time_v3/release_status.json`.
- The final charts were regenerated from `event_time/m6_final_20261103/weekly_batch_metrics.json`. The DOCX was rendered to `reports/final/qa8` and all eight pages were visually inspected. The refreshed PPTX `reports/final/UPIShield_VTU_Presentation_m6_final_20261104.pptx` passed finalization, rendered all eight slides, and each slide was visually inspected. The legacy final-deck path `reports/final/UPIShield_VTU_Presentation_synopsis_compliance_final_20261103.pptx` was regenerated from the same source so it no longer presents stale M6 figures.

## Official final M6 comparison

| Metric | Streaming | Daily batch | Weekly batch |
|---|---:|---:|---:|
| Candidates | 591,590 | 591,590 | 591,590 |
| Transaction precision | 0.0014214233 | 0.0014214233 | 0.0014214233 |
| Transaction recall | 0.152984 | 0.152984 | 0.152984 |
| Escaped labelled transactions | 2,750 | 2,957 | 3,610 |
| Escaped labelled amount | ₹182,146,417,280.8152 | ₹182,304,881,674.1976 | ₹182,886,084,719.6931 |
| Time-to-flag count | 615 | 615 | 615 |
| Time-to-flag median | 22,260 s | 64,140 s | 312,660 s |
| Time-to-flag p90 | 241,860 s | 298,380 s | 639,120 s |
| Availability-delay median | 0 s | 40,260 s | 245,640 s |
| Availability-delay p90 | 0 s | 78,600 s | 320,280 s |
| AUPRC | N/A | N/A | N/A |

Streaming availability equals the detection event. Daily availability uses the
exclusive next UTC day boundary. Weekly availability uses the exclusive next
UTC Monday 00:00 boundary, including the final partial week. Time-to-flag
credits only a detection at or after the account's first labelled timestamp.
Escaped money counts each labelled transaction once and only when neither
endpoint had an available flag strictly before that transaction.

## Synopsis checklist

| Requirement | Status | Evidence |
|---|---|---|
| Causal ordered replay and same-timestamp isolation | Achieved | `internal/batchsim/simulator_test.go`; full replay report |
| Synopsis pass-through worked example with exact synopsis reason codes | Achieved | `internal/batchsim/simulator_test.go` and `internal/detectors/rules_test.go` verify the six transfers, ₹19,500 amount, `FANIN_3,FANOUT_3,HOLD_45M,PASSTHRU_96`, 11:30 detection, 57,500/60,000 ratio, and 90-minute streaming time-to-flag |
| Full ordered-dataset processing and benchmark | Achieved | `event_time/benchmarks/replay_full_no_pacing_rules_final_20261103.json` |
| Throughput target >= 5,000 events/s | Achieved | Final no-pacing core replay measured 64,979.6558 rows/s; API delivery disabled |
| End-to-end p99 <= 1 s | Partial | Candidate POST-to-SSE p99 was 0.864 ms in one local run; detector and browser rendering are excluded |
| Lookup p99 <= 10 ms | Achieved in local runs | 4 Nov user run: 0.117 ms; separate 4 Nov riskbench: 0.275 ms; 10 Nov owner-reported run: 0.117 ms; latest, 11 Nov: 0.183 ms. The 10 Nov raw run output is not in the repository |
| Peak memory <= 2 GB | Achieved in one local run | `/usr/bin/time -l` maximum RSS 975,699,968 B; see native-terminal replay evidence |
| Within-seconds flagging outcome | Not achieved | Worked example time-to-flag is 90 minutes; final-detector M6 medians are 22,260/64,140/312,660 s |
| Streaming/daily/weekly final-detector M6 comparison and reproducibility | Achieved | `event_time/m6_final_20261103/weekly_batch_metrics.json`; second run has byte-identical flags and identical semantic metrics |
| Distinct time-to-flag, availability delay, and escaped-money definitions | Achieved | `event_time/m6_final_20261103/weekly_batch_metrics.json`; `event_time/m6_final_20261103/README.md` |
| Pattern-level transaction recall | Measured on listed pattern rows | Exact 11-column join maps 3,209/3,209 rows uniquely; final detector candidate overlap is 454/3,209 (14.15%); not all labelled transactions |
| Manual-review-only release and no automated action path | Achieved | `ml/`, `event_time/`, `event_time_v2/`, and `event_time_v3/` release-status files; API safety tests |
| Event-time ML held-out test result | Failed promotion gate | At saved threshold `0.7762833593347094`: 153 candidates, 6.54% precision, 0.56% recall, AUPRC 0.03273; release remains manual review only |
| Redis health, TTL refresh/expiry, lookup, and SSE live path | Achieved for a local short-TTL run | Real SSE frame captured; a 5 s Redis key expired and `/risk` returned unflagged; natural 24 h expiry remains untested |
| Redis live health, TTL refresh, and 10,000-request latency | Achieved in local runs | Nov 11 latest: 10,000/10,000, 0 errors; p50/p95/p99 0.075/0.111/0.183 ms. The separate Nov 4 run measured p99 0.275 ms; the Nov 10 p99 is owner-reported |
| Charts/reports/deck reconciled to machine-readable evidence | Achieved | `reports/charts/generate_charts.py`, final M6/replay JSON, rendered DOCX QA, rendered eight-slide PPTX QA |
| Docker Compose exercised | Untested | `docker-compose.yml` matches Redis/API services; Docker is unavailable in this environment |
| GitHub delivery | Achieved | Private `prasadjh-074/upisheild`, branch `main`; verified updates pushed |

## Exact verification commands

```sh
GOCACHE=/tmp/upisheild-go-cache go test ./...
PYTHONPATH=ml venv/bin/python -m unittest ml.test_threshold_policy ml.test_evaluate_locked_threshold ml.test_event_time_v2 ml.test_feedback_workflow ml.test_analyze_event_time_failure ml.test_train_event_time_lgbm
GOCACHE=/tmp/upisheild-go-cache go run ./cmd/replayer -input event_time/ordered_transactions.csv -speed 0 -policy rules -api-url '' -metrics-out event_time/benchmarks/replay_full_no_pacing_rules_final_20261103.json
GOCACHE=/tmp/upisheild-go-cache go run ./cmd/batchsim -mapping event_time/ordered_transactions.csv -out-dir event_time/m6_final_20261103 -graph-window-seconds 86400 -max-accounts 520000
GOCACHE=/tmp/upisheild-go-cache go run ./cmd/batchsim -mapping event_time/ordered_transactions.csv -out-dir /private/tmp/upisheild-m6-final-rerun-20261104 -graph-window-seconds 86400 -max-accounts 520000
PYTHONPATH=ml venv/bin/python -m unittest ml.test_threshold_policy ml.test_evaluate_locked_threshold ml.test_event_time_v2 ml.test_feedback_workflow ml.test_analyze_event_time_failure ml.test_train_event_time_lgbm
```

The final M6 run and the temporary rerun used the same flags. All three flag
files compared byte-for-byte, and semantic metric output matched after
excluding generated timestamps, output paths, runtime, and throughput. The
prior `event_time/m6/` files were not overwritten.

## Original managed-environment limits

The following restrictions were observed in the managed session before the later user-run Terminal checks recorded below.

- Docker is unavailable: `command -v docker` returned no executable.
- Port 6379 is occupied by an existing Redis process, but access from this managed sandbox is rejected with `operation not permitted`; that process was not stopped.
- Redis integration tests with `UPISHIELD_REDIS_TEST_ADDR=127.0.0.1:6379` ran fallback/unit coverage and skipped real Redis integration because the Redis ping was blocked.
- The API could not bind `127.0.0.1:8080` (`listen tcp 127.0.0.1:8080: bind: operation not permitted`). No API delivery sample or `riskbench` Redis lookup measurement is claimed.
- Because the live API/Redis path was unavailable, there are no successful samples, errors, Redis version, or lookup p50/p95/p99 measurements to report, and the synopsis lookup p99 <= 10 ms target is unavailable rather than achieved.
- Processing latency is a detector decision interval, not time-to-flag. The latter is measured from the first labelled event to candidate availability and is much longer on the preserved M6 data.
- No new Redis/API, OS RSS, Docker, Git initialization, or GitHub checks were
  attempted in this final-M6 task. Exact unrestricted-terminal commands for
  the environment-blocked live path remain in `README.md` and
  `event_time/benchmarks/api_delivery_sample_50k_20261103.md`.

## Live Redis and API verification on 2026-11-04

The initial managed-environment attempt was blocked and is preserved in
`event_time/benchmarks/live_redis_api_verification_20261104.md`. The user later
completed the live Redis/API rerun from regular macOS Terminal; that evidence
supersedes the earlier blocked status for health, POST, risk lookup, TTL
refresh, Redis tests, and lookup latency. The live SSE event frame and natural
expiration after the full 24-hour TTL were not captured.

## Protected-artifact audit

The following verified hashes match the pre-task evidence ledger:

```text
event_time/ml_features.csv a12733c1ec86d8cc7adb20e843e1ecc88ab9970fb3f8272e1b54b7739d73bc36
event_time/ml_alerts.csv 19618204bfac9a09ca2952bd198488c5e4e3ff6f771221efcc6305fd9ff25319
event_time/lgbm_model.txt 23cbb6e6a6bed72585716d14674baa529c625cc235261d954fa0b686f362f7e5
event_time/lgbm_threshold.txt f79554f6af3494f8eac241a18cf82609e57aa9dabbe112ef7bfd39d5ec23e3b5
event_time/release_status.json bbe59a67fd7252a9bab0b3cec0441411ae9431eea4e92131be026b9cd750f428
event_time/m6/streaming_flags.csv eda3fce77f3c9758e5f2cb49be42e71addb46d5b0a9b2cd29b15b0cd4c95de7a
event_time/m6/daily_batch_flags.csv 2f8f0cffdc537de1b7969a5c46752c0eee1841b225ce8ca854e974d17bceb7bc
event_time/m6/metrics.json 668d24d2ab9d012b2fff37611b579a6660ea900715b0e960832815de353be087
event_time/ordered_transactions.csv 4a784da1097993ec917d74862113cb3a67f3a147bd757ec3432ed4cc25635606
```

New final-detector M6 output hashes:

```text
event_time/m6_final_20261103/streaming_flags.csv 325d3ca061fb75af3d18c1626a63d9cd94cf07db79cb0b0ecd842b1e8e8b672d
event_time/m6_final_20261103/daily_batch_flags.csv 8c84fcd5dbb85c29fa887b1c3a7a90b714d72af2422a0a375d9f9294f532f3e3
event_time/m6_final_20261103/weekly_batch_flags.csv 8456f311e3da9345d08d294ba868a2de91d0f5c416d4140fa50cb2880528ff77
event_time/m6_final_20261103/weekly_batch_metrics.json e1f9601171d8571578ab9cbaa294414badcb80c27e87af2af92831ac34a7fe42
outputs/manual_review_queue_annotated_20261102/ml_manual_review_queue_annotated.xlsx 982e94ef49285993b57fa374a9edd3629d47c5aed1565f46d98cc95c83ef2112
outputs/manual_review_queue_20261102/ml_manual_review_queue.xlsx d74842be09b20d43809a8d4ebe428a468c119416375c4de29aeafd46aaf5c0ea
outputs/high_priority_review_pack_20261102/ml_high_priority_review_pack.xlsx 310b228705f77244eaeee59026bd7c17c52c68983e6f6b3b6eb6edf0ecc1ce9e
```

Review workbooks and the other release-status files also matched the recorded
hashes; no protected model, threshold, feature, alert, M6, review, or release
artifact was rewritten.

## Repository delivery

The repository is published privately at `https://github.com/prasadjh-074/upisheild`. The initial 187-file reviewable snapshot and later verified project updates are recorded on `main`; large source CSVs, trained model artifacts, review workbooks, local secrets, and virtual environments are excluded.

## Follow-up measurements on 2026-11-04

The corrected Redis TTL-refresh integration test passed on the user's regular
Terminal against Redis at `127.0.0.1:16379`. Both
`UPISHIELD_REDIS_TEST_ADDR=127.0.0.1:16379 go test -count=1 ./cmd/api ./internal/flags`
packages passed. The live account PTTL rose from 86,361,672 ms to 86,391,242
ms after a new candidate. The 4 Nov user-run lookup benchmark completed with
10,000 successes and 0 errors; p50/p95/p99 were 0.078/0.093/0.117 ms.

A subsequent full replay in the user's regular macOS Terminal processed 5,078,345 rows in 76.104 s (66,728.82 rows/s). `/usr/bin/time -l` measured maximum RSS 975,699,968 bytes and peak memory footprint 947,422,504 bytes, below the 2 GB target for this run. Go heap was 735,166,648 bytes and runtime `Sys` 966,610,408 bytes. The JSON metrics and measurement details are in `event_time/benchmarks/replay_full_no_pacing_rules_osrss_native_20261104.json` and `event_time/benchmarks/replay_full_no_pacing_rules_osrss_20261104.md`.

## Fresh live dashboard verification on 2026-11-11

This local retest supersedes the earlier statement that the live browser path was not verified. Port 8080 was serving Label Studio, so the review API used `127.0.0.1:18080`. A temporary Redis 8.10.2 instance used `127.0.0.1:16379` with persistence disabled. The API health response reported `status=ok`, `store=redis`, `automated_actions_allowed=false`, and `dropped_events=0`.

### Live event flow

- Submitted synthetic candidate **id 2** for account `981234569002`, amount `151.25` source units, reason `LIVE_SSE_VERIFY`. The API returned HTTP **202 Accepted**, `decision=manual_review_candidate`, and `release_status=manual_review_only`.
- Opened `GET /events` before the POST. The captured `event: flag` frame contained candidate id 2 and the same account, amount, reason, decision, and release status. The capture contains exactly one frame for id 2.
- The Chrome dashboard showed **Live**, `Redis-backed candidate store`, **automated actions disabled**, and the id 2 candidate with **Manual review only**. `/risk/981234569001` and `/risk/981234569002` both returned `manual_review_only=true`.
- The browser queue contained three unique candidate IDs. `riskbench` intentionally inserts a `BENCHMARK_RULE` seed candidate before sampling; that created id 3 for the same account as id 2. It is a separate event with a distinct ID, not a duplicate delivery of id 2. The browser showed id 2 once and no event drops were reported.
- An initial post-benchmark assertion expected only one candidate for the account and failed because `riskbench` had inserted its seed. The follow-up check inspected candidate IDs and confirmed ids 1, 2, and 3 were unique; id 2 appeared once in both the API history and captured SSE frame. The failed assertion was an incorrect test assumption, not an API error.
- The verification found and fixed a stale dashboard footer that always said “in-memory event store.” It now reads `/health` and correctly showed the active Redis backend and disabled automated actions.
- The SSE capture command used `curl --max-time 15`; curl reported its configured timeout after the frame arrived and the stream remained idle. The API stayed healthy. This is a client-side close of the long-lived stream, not an SSE delivery failure.

Terminal evidence is in `reports/live_sse_stream_20261111.txt`; structured checks and hashes are in `reports/evidence/live_dashboard_verification_20261111.json`.

### TTL and lookup measurements

- Fresh `UPISHIELD_REDIS_TEST_ADDR=127.0.0.1:16379 go test -count=1 -v ./internal/flags -run '^TestRedisCandidateStorageAndTTLRefresh$'` passed. The test verifies a 5-second TTL counts down and rises back to the configured TTL after a new candidate. Fresh Redis-backed API and flags package tests also passed.
- The active sample keys had positive Redis PTTL values close to the configured 24-hour TTL. The full 24-hour natural expiry was not observed. A prior user-run refresh measurement remains: PTTL rose from 86,361,672 ms to 86,391,242 ms after a new candidate.
#### Lookup benchmark chronology

| Run date | Run | Requests | Successful / errors | p50 / p95 / p99 | Evidence note |
|---|---|---:|---:|---:|---|
| 4 Nov | User Terminal | 10,000 | 10,000 / 0 | 0.078 / 0.093 / 0.117 ms | Original user-provided Terminal output |
| 4 Nov | `riskbench` | 10,000 | 10,000 / 0 | 0.136 / 0.170 / 0.275 ms | `event_time/benchmarks/live_post_sse_delivery_20261104.md` |
| 10 Nov | User-reported run | Not recorded | Not recorded | Not recorded / not recorded / 0.117 ms | Date and p99 provided for this cleanup; raw output is not in the repository |
| 11 Nov (latest) | `riskbench` | 10,000 | 10,000 / 0 | 0.075 / 0.111 / 0.183 ms | Fresh run; Redis 8.10.2, darwin/arm64 |

The 4 Nov and 11 Nov runs are locally recorded single-machine measurements.
The 10 Nov p99 is reported by the project owner; its sample count and raw
output were not available for independent verification. The latest recorded
10,000-request run completed with 10,000 successes, zero errors, and 0.183 ms
p99. Run-to-run variation is visible; these local figures are not a
cross-machine guarantee. The latest p99 is below the 10 ms lookup target.

### Safety and limits

The live sample, API response, lookup route, SSE event, and dashboard all preserved `manual_review_only`; all four release-status files set `automated_actions_allowed=false`. No automatic approval, rejection, or transaction blocking path exists; human review is the final decision mechanism. AI review outputs are not training labels. This was a localhost demonstration, not a production deployment. Natural 24-hour Redis TTL expiry and Docker Compose remain untested.

### Final checks

- `UPISHIELD_REDIS_TEST_ADDR=127.0.0.1:16379 go test ./...` passed, including the Redis-backed packages.
- `node --check internal/api/static/app.js` and `git diff --check` passed.
- The final academic eight-slide deck at `reports/final/UPIShield_VTU_Presentation_Academic_Final_20261111.pptx` passed package and layout validation with zero findings, imported successfully, and all eight rendered slides were visually inspected.
- Structured live evidence: `reports/evidence/live_dashboard_verification_20261111.json`; captured terminal SSE frame: `reports/live_sse_stream_20261111.txt`.


## Live API-to-SSE delivery follow-up — 2026-11-04

A fresh local verification started temporary Redis 8.10.2 with persistence disabled and the review API on localhost with a 5-second test TTL. Health reported Redis; a synthetic candidate POST returned 202 and `/risk` returned it as manual-review-only. A live `/events` connection received the exact matching `event: flag` frame. The API's candidate key had PTTL 4,983 ms after creation; after expiry Redis returned `PTTL=-2`, and `/risk` returned `flagged:false`. The full configured 24-hour expiration interval was not waited out.

`cmd/deliverybench` measured 1,000 POST-to-SSE deliveries after 20 warmups: 1,000 successful, 0 errors; p50/p95/p99 0.356/0.530/0.864 ms. This includes API validation, Redis persistence, and delivery to one active SSE client; it excludes detector/feature processing and browser rendering. A fresh 10,000-request risk lookup benchmark completed with 10,000 successes, 0 errors; p50/p95/p99 0.136/0.170/0.275 ms. `go test -count=1 ./cmd/api ./internal/flags` passed against the temporary Redis instance. Evidence and reproduction steps are in `event_time/benchmarks/live_post_sse_delivery_20261104.md` and its JSON file. Both temporary services started for this check were stopped afterward.

## Pattern transaction join follow-up — 2026-11-04

The 3,209 rows listed in `HI-Small_Patterns.txt` were joined to the raw transaction file by exact equality across all 11 original columns. All 3,209 matched one-to-one with no missing or ambiguous records and mapped to positive source rows in the 5,078,345-row event-time mapping. On the final-detector M6 candidate outputs, 454/3,209 listed pattern transactions had a candidate (14.15%); 159/370 rings had at least one candidate and 21/370 had candidates for every listed transaction. Streaming, daily, and weekly candidate sets agree on these source-row hits. This is retrospective overlap limited to the enumerated pattern rows and does not establish prospective performance. Reproducible script and hashed JSON/Markdown report: `ml/evaluate_pattern_recall.py`, `event_time/pattern_evaluation/pattern_recall.json`, and `event_time/pattern_evaluation/pattern_recall.md`.

## Remaining local verification limits — 2026-11-04

The project now includes Redis integration tests for the configured 24-hour default PTTL and short-TTL expiration clearing `/risk`; `go test ./...` compiles and passes in this managed run, but Redis-specific tests skip because local TCP connections are denied. A native-shell run must execute them against Redis before claiming this new coverage was live-verified. The earlier user-run default-TTL refresh check and the recorded 5-second live expiration test remain valid evidence; the full 24-hour elapsed period has not been observed.

Docker is not installed, so `docker compose up` was not exercised. The current Codex Work settings disable browser access and native Terminal control, so no fresh browser DOM/render timing could be collected. Existing POST-to-SSE timing stops at an active SSE client and excludes detector processing and browser rendering. The synopsis goal of flagging within seconds remains unmet; no threshold or model change was made to mask that result.


## Academic submission consistency update — 2026-11-11

The lookup chronology preserves the 4 Nov user-run p99 of 0.117 ms and separate 4 Nov `riskbench` p99 of 0.275 ms, the owner-reported 10 Nov p99 of 0.117 ms, and the latest 11 Nov p99 of 0.183 ms. The 11 Nov run had 10,000 successful requests and zero errors; raw 10 Nov output was not available for independent verification.

The event-time model's held-out test precision was **6.54% at the saved threshold** (0.56% recall; 153 candidates). This result failed the promotion gate. All four model release files remain `manual_review_only`, `automated_actions_allowed` is `false`, and human review remains the final decision mechanism. No automated financial action is available, and AI review outputs are not used as training labels.

Natural expiration after the configured 24-hour Redis TTL and a Docker Compose run remain **untested**. The short-TTL refresh/expiry checks and live local Redis/API/SSE/dashboard evidence do not establish those two checks.
