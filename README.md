# UPIShield

UPIShield is an event-time laundering-risk research system. The current
release is a deterministic, manual-review-only candidate pipeline with a
controlled event-time replayer, a local review API, an optional Redis-backed
candidate store, and an M6 comparison of streaming, daily-batch, and
weekly-batch availability.

This workspace is evidence-first. Existing models, thresholds, features,
alerts, release-status files, M6 outputs, and review workbooks are preserved;
commands that regenerate outputs should use a new output directory or metrics
path.

Large transaction and feature CSVs, trained model/threshold artifacts,
review workbooks, and local environment files are intentionally excluded from
GitHub. Supply the authorized source data and generated artifacts locally to
run the full replay, training, or scoring workflows; small Go parity fixtures
remain in the repository.

For the current academic report, slides, benchmark evidence, and classroom
demo, start with the [final submission](reports/final_completion/submission/README.md).

The exact supplied synopsis is the source of truth for the worked example and
targets. It identifies Dr. Ambedkar Institute of Technology, the ISE Programme,
course ISM606, team Prasad Jagadish Hemadri, Rida Fatima, and Shibi Skandhan,
and guide Dr. Girija S.

## Main research model

**XGBoost with account history** is UPIShield’s main research model. In an
offline replay of previously examined SAML-D v2 transactions, it achieved
**96.09% precision and 89.64% recall** under a cap of 100 alerts per UTC day.
It caught 2,214 labelled positives and emitted 90 false alerts. The December
12 LightGBM baseline caught 353 positives and emitted 1,718 false alerts.

This benchmark uses synthetic data. Performance on a fresh dataset remains
unverified. The live application continues to use its existing manual-review-only
pipeline. [Read the benchmark and evidence](reports/ml/generalization_recovery_20261220/README.md).

## Historical replay evidence

The full ordered event-time dataset contains 5,078,345 rows and 15,018
timestamp groups. The November 4 detector run is in
`event_time/m6_final_20261103/weekly_batch_metrics.json`. All three modes
produce identical detector results and 591,590 candidates. Candidate
availability differs by policy: streaming is immediate, daily closes at the
next fixed UTC day boundary, and weekly closes at the next Monday 00:00 UTC
boundary. The weekly policy keeps the rolling 24-hour graph continuous across
week boundaries and applies a complete timestamp group only after all of its
detections have been derived.

Final-detector time-to-flag medians are 22,260 s (streaming), 64,140 s
(daily), and 312,660 s (weekly); p90 values are 241,860 s, 298,380 s, and
639,120 s. Escaped labelled amounts are ₹182,146,417,280.8152,
₹182,304,881,674.1976, and ₹182,886,084,719.6931 respectively. AUPRC is
inapplicable because these are deterministic binary rule candidates without
calibrated scores. These results do not support a claim that laundering is
flagged within seconds.

The prior-detector M6 comparison remains unchanged under
`event_time/m6/weekly_batch_metrics.json` as a historical baseline only. It
has 513,267 candidates and time-to-flag medians of 31,980 s, 79,380 s, and
319,380 s. It is not mixed into the final-detector charts or comparison table.

The exact six-transfer synopsis pass-through example is covered by deterministic
tests. The detector projects the current edge without mutating the graph, so
the 11:30 row produces `FANIN_3,FANOUT_3,HOLD_45M,PASSTHRU_96`; streaming
time-to-flag is 90 minutes from the first labelled transfer. The pass-through
ratio is 57,500/60,000 and rounds to `PASSTHRU_96`.

M6 candidates are deterministic binary rule candidates, so AUPRC does not
apply to that comparison. Pattern transactions now join exactly and uniquely
to the raw source rows using all 11 transaction fields. The final detector
candidate stream covered 454/3,209 listed pattern transactions (14.15%); 159
of 370 rings had at least one candidate and 21 had every listed transaction
flagged. This is retrospective overlap on the transactions enumerated in
`HI-Small_Patterns.txt`, not recall across every labelled transaction or a
prospective performance guarantee. See
`event_time/pattern_evaluation/pattern_recall.md`.

Reproduce the exact join and recall report with:

```sh
PYTHONDONTWRITEBYTECODE=1 venv/bin/python ml/evaluate_pattern_recall.py
```

## Build and tests

Use the Go version in `go.mod`, Python 3.14, and Node.js 24. From the repository
root, install the test dependencies and run the regression suite.

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install -r ml/requirements-lgbm-v4.txt
npm ci
UPISHIELD_PYTHON=.venv/bin/python bash scripts/check.sh all
```

The individual groups are `go`, `race`, `python`, and `dashboard`. The
`all` group runs Go tests and vet, Python tests, and dashboard checks. CI also
runs the Go race tests.

For the same strict integration checks as CI, use an isolated Redis test
instance. Set the address to that instance and allow local loopback listeners.

```sh
export UPISHIELD_REDIS_TEST_ADDR=127.0.0.1:16379
export UPISHIELD_REQUIRE_INTEGRATION=1
bash scripts/check.sh go
bash scripts/check.sh race
```

Strict mode fails when Redis is missing or a loopback listener is blocked.
Without strict mode, local runs can skip checks for those unavailable
dependencies. A configured Redis endpoint must be reachable in either mode.
Checks that use private historical model weights or evidence require local copies.

## Event-time replay

`cmd/replayer` validates the ordered source, preserves source-row order within
equal timestamps, and derives candidates from pre-group graph state. A no-
pacing core measurement with API delivery disabled is:

```sh
GOCACHE=/tmp/upisheild-go-cache go run ./cmd/replayer \
  -input event_time/ordered_transactions.csv \
  -speed 0 -policy rules -api-url '' \
  -metrics-out event_time/benchmarks/replay_full_no_pacing_rules_final_20261103.json
```

The final verified run took 78.152845541 s at 64,979.66 rows/s. Processing latency
was p50 0.002292 ms, p95 0.004542 ms, and p99 0.006250 ms. Peak Go heap was
748,278,848 bytes and peak Go runtime system memory was 974,687,720 bytes.
There were no late/rejected events or work-budget exhaustions; the branching
cap was reached for some searches. These are core processing measurements and
exclude HTTP delivery, browser rendering, deliberate replay pacing, and
post-label time-to-flag.

The user reran the full replay in regular macOS Terminal under `/usr/bin/time -l`
on 2026-11-04. That run processed 5,078,345 rows in 76.104 s at 66,728.82
rows/s. macOS reported maximum resident set size of 975,699,968 bytes
(about 930 MiB) and peak memory footprint of 947,422,504 bytes. The measured
maximum RSS is below the synopsis's 2 GB target for this run. The earlier
managed-shell sampling attempt was blocked; see
`event_time/benchmarks/replay_full_no_pacing_rules_osrss_20261104.md` and the
native-terminal metrics evidence beside it. This is a single-machine run, not a
cross-machine memory guarantee.

The bounded API delivery procedure is documented in
`event_time/benchmarks/api_delivery_sample_50k_20261103.md`. It could not be
measured in this managed environment because binding to `127.0.0.1:8080` was
rejected by the sandbox.

## M6 modes

The official final-detector run is reproducible with:

```sh
GOCACHE=/tmp/upisheild-go-cache go run ./cmd/batchsim \
  -mapping event_time/ordered_transactions.csv \
  -out-dir event_time/m6_final_20261103 \
  -graph-window-seconds 86400 -max-accounts 520000
```

The final run writes `streaming_flags.csv`, `daily_batch_flags.csv`,
`weekly_batch_flags.csv`, `weekly_batch_metrics.json`, and this README under
`event_time/m6_final_20261103/`. A second deterministic rerun used the same
flags under `/private/tmp/upisheild-m6-final-rerun-20261104`; all three flag
files were byte-identical and semantic metrics matched after excluding
generated time, output paths, runtime, and throughput. The prior-detector
files under `event_time/m6/` were not overwritten.

Compare the final generated weekly flags with
`event_time/m6_final_20261103/weekly_batch_flags.csv` and compare the JSON
metrics with `event_time/m6_final_20261103/weekly_batch_metrics.json`.
The final partial week is closed at the following Monday 00:00 UTC boundary,
not at the dataset end. Escaped money counts each labelled laundering
transaction at most once and requires neither endpoint to have been flagged
strictly before that transaction.

## Review API, Redis, and fallback

The API is bound to localhost by default and every candidate is
`manual_review_only`. No route or request field enables automated blocking.
Routes are `/health`, `/risk/{account}`, `/api/flags`, `/events`, and the
embedded dashboard at `/`.

Redis-enabled local mode:

```sh
docker compose up -d redis
UPISHIELD_REDIS_ADDR=127.0.0.1:6379 UPISHIELD_CANDIDATE_TTL=24h \
  go run ./cmd/api -addr 127.0.0.1:8080
```

The candidate TTL defaults to 24 hours and refreshes when a newer candidate
for the account is stored. The active backend appears in `/health` as
`"store":"redis"` or `"store":"memory"`.

In-memory fallback mode:

```sh
UPISHIELD_REDIS_ADDR= go run ./cmd/api -addr 127.0.0.1:8080
```

The Compose file defines Redis plus the API service and publishes the API only
on `127.0.0.1:8080`. Live Redis/API verification was completed from the user's
regular macOS Terminal on 2026-11-04 using isolated Redis 8.10.2 on port 16379
and the API on port 18080. `/health` reported `store: redis`; a POST returned
202 and the candidate was retrievable from `/risk/{account}` with
`manual_review_only: true`. A 10,000-request benchmark completed with 10,000
successes, zero errors, p50 0.078 ms, p95 0.093 ms, and p99 0.117 ms on
darwin/arm64 with 8 CPUs. This local run met the synopsis's 10 ms lookup p99
target. The account TTL refreshed toward 24 hours after a new candidate, and
the corrected live Redis TTL-refresh test passed. A fresh local verification captured a real `event: flag` SSE frame, measured a 5-second Redis key expiring (`PTTL=-2`), and measured 1,000 POST-to-SSE deliveries at p99 0.864 ms (0 errors). That latency includes API validation, Redis persistence, and delivery to an active SSE client, but excludes transaction detection and browser rendering. The full 24-hour expiry interval remains unobserved. See `event_time/benchmarks/live_post_sse_delivery_20261104.md` and its JSON evidence.

The real HTTP lookup benchmark is:

```sh
go run ./cmd/riskbench \
  -api-url http://127.0.0.1:8080 \
  -redis-addr 127.0.0.1:6379 \
  -account 42 -warmup 100 -samples 10000
```

It reports sample count, errors, p50, p95, p99, Redis version, and machine
details. A fresh local run measured p99 0.275 ms; the earlier run measured 0.117 ms. Both are single-machine measurements, not a production-wide latency guarantee.

To measure candidate API delivery through Redis and an active SSE subscriber:

```sh
go run ./cmd/deliverybench \
  -api-url http://127.0.0.1:8080 \
  -samples 1000 -warmup 20 -timeout 5s
```

The November 4 local POST-to-SSE p99 was 0.864 ms. That measurement excludes
detector processing and browser rendering. The later
[final benchmark report](reports/final_completion/submission/benchmark_results.md)
includes the repaired queue and the scope of its live measurements.

## Dashboard demo

The existing local dashboard replays protected M6 candidates without changing
the source CSV:

```sh
go run ./cmd/dashboarddemo \
  -addr 127.0.0.1:8080 \
  -input event_time/m6_final_20261103/streaming_flags.csv -rate 5
```

Open `http://127.0.0.1:8080/`. This local demo is manual-review-only.

## Academic submission and evidence

- [Final submission](reports/final_completion/submission/README.md) includes the
  corrected synopsis, technical report, presentation, requirements matrix,
  measured benchmarks, and reproduction instructions.
- [Classroom demo guide](reports/final_completion/submission/demo_guide.md) walks
  through the six-transfer example and its explanation on the dashboard.
- [Final streaming vs. batch comparison](reports/final_completion/submission/streaming_vs_batch.md)
  gives results for the corrected rules, with the same eligible information in
  all three replay modes.
- [Historical verification record](reports/verification_20261103.md) preserves
  earlier benchmark and dashboard evidence. The charts and editable UML sources
  for those runs are in [charts](reports/charts/) and [diagrams](reports/diagrams/).
  The [legacy ML dashboard example](reports/final/teacher_dashboard_demo.md)
  explains the score on a historical review candidate.

Earlier report and slide versions are available in the
[pre-cleanup Git snapshot](https://github.com/prasadjh-074/upisheild/tree/1bdb0b1961ca22d85073464c6ea156d35646d311).
Use that snapshot to resolve retired report paths in the historical evidence
or to check their original SHA-256 ledgers.

## Protected evidence and delivery limitations

The release status remains `manual_review_only`. No model was retrained and no
threshold or feature was tuned. Protected source data and prior M6/review
outputs remain unchanged; the verification record identifies their hashes.

Large transaction/feature CSVs, model artifacts, review workbooks, local agent
tooling, virtual environments, and generated QA/build outputs are excluded by
`.gitignore`. GitHub hosts the private [UPIShield repository](https://github.com/prasadjh-074/upisheild).

## Redesigned investigation console — 17 November 2026

The redesigned frontend is available on
[experiment/frontend-redesign-20261117](https://github.com/prasadjh-074/upisheild/tree/experiment/frontend-redesign-20261117).
Its ten views use the Go API and SSE. They include Overview, Live Monitor,
Transaction Explorer, Network Intelligence, Risk & Alerts,
Account Investigation, Detection Analytics, ML Research, System Health and
About / Methodology. All candidates remain **manual review only**.

To start from a new Terminal, with no Redis or Docker requirement:

```sh
cd /Users/prasadhemadri99/Desktop/upisheild
go run ./cmd/api -addr 127.0.0.1:18080 -redis-addr ""
```

Leave that Terminal open. In Chrome, open <http://127.0.0.1:18080/>. An empty
live feed is expected until a producer submits a candidate. Use another free
port if 18080 is already occupied; do not stop an unrelated service.

For a clearly labeled, isolated demonstration, use `http://127.0.0.1:18080/?demo=1`.
In a **second** Terminal, post one sample (only to the demo API you just started):

```sh
curl -i http://127.0.0.1:18080/api/flags \
  -H 'Content-Type: application/json' \
  -d '{"account_id":"90000001","from_id":"90000001","to_id":"90000002","event_timestamp":1700000000,"detection_timestamp":1700000000,"amount":1250.50,"reason_codes":["FANIN_3","PASSTHRU_96"]}'
```

Open **Live Monitor**, inspect the record, then open **Network Intelligence** or
**Account Investigation**. The amount has unknown source currency; the sample
has no ML score. The demo parameter labels the workspace and never generates
background events. Stop the API you started with `Ctrl-C`.

To use an already running local Redis instead, replace the start command with:

```sh
cd /Users/prasadhemadri99/Desktop/upisheild
go run ./cmd/api -addr 127.0.0.1:18080 -redis-addr 127.0.0.1:16379 -candidate-ttl 24h
```

The frontend adds `GET /api/network`, a bounded projection of explicit links in
active retained candidates. It is **not** the full transaction graph. Explorer
and export cover only the records actually retrieved (maximum 1,000). Currency,
payment format, model version, live transaction rate and graph-engine state are
not supplied by the existing live API and are never invented.

Prebuilt static files are served directly by Go. To change/rebuild the frontend:

```sh
cd /Users/prasadhemadri99/Desktop/upisheild
npm ci
npm run build
npm run check
npm test
npm run test:browser
go test ./...
```

Browser tests use installed Google Chrome and an isolated memory API on port
18083; they refuse to reuse an existing server. Set `UPISHIELD_CHROME` if Chrome
is installed elsewhere. The build creates a small research summary with source
hashes; it never loads weights or changes original research files. The research
view uses the later Phase 2/3 and November 16 artifacts; older benchmark values
above remain historical records, not newly measured telemetry.

See [FRONTEND_REDESIGN_REPORT.md](FRONTEND_REDESIGN_REPORT.md) for scope, endpoint
schema, exact tests, screenshots, provenance and remaining data limitations.
