# UPIShield frontend redesign

Implemented 17 November 2026 on `experiment/frontend-redesign-20261117`.
This is a local academic investigation workspace, not a production deployment.

## Outcome and safeguards

Ten functioning views replace the single feed. The existing Go server, candidate
store, SSE protocol, risk lookup, detection logic and financial policy are retained.
All four release files are still `manual_review_only`, with
`automated_actions_allowed: false`. There are no approval, rejection, blocking,
freezing, model-promotion or analyst-adjudication controls. No model was loaded,
trained, tuned or replaced. No reviewer outcome was used as a label.

UI UX Pro Max was applied from
`/Users/prasadhemadri99/.codex/skills/ui-ux-pro-max/SKILL.md`, installed from
`nextlevelbuilder/ui-ux-pro-max-skill` at
`e59ff376a41f7ca47b7541ad5c116495cbade3ee`.
The verified Financial Dashboard guidance and project-specific overrides are in
`design-system/upishield/`. The first generic design query matched IoT and was
rejected; no IoT styling was used. The implementation follows the user's navy,
teal and amber operations-console direction, with system sans typography,
consistent SVG icons, light mode, reduced motion and visible keyboard focus.

## Views and available evidence

| View | Function | Scope |
|---|---|---|
| Overview | Active candidate/account/link counts, receipt-time buckets, reason families, recent evidence and connection health | Retrieved active snapshot, not total transactions or throughput |
| Live Monitor | Existing SSE, pause/resume display, search, reasons, score availability, row limit and inspect drawer | Live Candidate Feed; 1,000 retained / 25–250 displayed |
| Transaction Explorer | UTC event range, account/ID/reason query, amount range, sorting, pagination and CSV export | Only actually retrieved candidates; no full ledger search |
| Network Intelligence | Directed Cytoscape graph, receipt/event-time windows, seed account, one/two hops, node details, motif-tag highlighting, zoom/pan/layout/fit and accessible edge table | Explicit candidate endpoints only; 80 nodes / 200 edges |
| Risk & Alerts | Candidate filters and reason explanations; account and network drill-down | No invented severity scale or reviewer decisions |
| Account Investigation | Existing risk lookup, retained incoming/outgoing links, counterparties and ledger/receipt timeline | Partial candidate context, not the full account ledger |
| Detection Analytics | Corrected historical rule results, median/p90 TTF, schedule comparison, per-currency exposure and review burden | Offline original-ledger evaluation; definitions and denominators shown |
| ML Research | Frozen Phase 4 vs November 16 ensemble, operating points, ordinary/late segments, ACH/non-ACH, recovery workload and REJECT result | Previously examined research data; no independent generalization or deployment claim |
| System Health | API/store/SSE state, reconnects, subscribers, bounded-history evictions and slow-subscriber counter | Live health separated from saved benchmark evidence |
| About / Methodology | Actual flow, score/money/graph limitations and source manifest | Read-only provenance and research boundaries |

## Components and architecture

- `frontend/core.ts`: typed candidate, graph, health and filter contracts; API
  timeout/error handling; formatting, aggregation, filtering and CSV safety.
- `frontend/components.ts`: typed reusable candidate table, paging and presenter
  contracts. Compiled assets are `core.js` and `components.js`.
- `internal/api/static/views.js`: reusable escaped panels, KPIs, badges, reason
  explanations, filters, accessible SVG bars, measured PR points and source links.
- `dashboard.js`: route/controller state, modal details, account lookup, bounded
  network rendering, theme, sidebar and event delegation.
- `app.js`: preserved SSE transport with progressive-enhancement hooks, deduplication,
  snapshot recovery, explicit gap signaling, expiry pruning and cleanup. Native
  EventSource retry retains Last-Event-ID. A snapshot is not counted as session
  arrivals. New arrivals are highlighted; pause freezes only the displayed data.
- Cytoscape is vendored locally with its license; no runtime CDN or remote font.
  Browser tests use installed Chrome; TypeScript and Playwright are development
  tools. The existing static Go architecture is retained, without a framework migration.

## Data provenance and definitions

`npm run build` creates `internal/api/static/research.json` from ten existing
local artifacts. Every source has a repository path, scope and SHA-256. Build
scripts fail on absent/invalid source files or missing required benchmark fields.
The research summary contains aggregate evidence only, not model weights or raw
feature rows. Build time is explicitly not a new measurement date. Source buttons
open the exact path/hash/scope, rather than broken links to arbitrary local files.

The sources include corrected Phase 1 currency metrics, Phase 2/3 performance and
reliability evidence, Phase 4/November 16 recovery metrics and operating points,
and the targeted non-ACH recovery/provenance study. Historical benchmark cards
use these later artifacts, not earlier chat estimates.

- Candidate records, unique transactions, candidate-account IDs and detected
  accounts are distinct units. Rule transaction precision/recall is
  **0.1482% / 5.0995%**, not ML precision/recall.
- Frozen Phase 4 historical precision/recall is **66.89% / 50.47%**;
  the November 16 ensemble's larger validation improvement gate failed.
  Ordinary and late-cluster metrics remain separate. Neither model is deployed
  by this interface. Both missed all **144** historical non-ACH positives at
  the evaluated locked max-F1 cuts. The targeted recovery result is **REJECT**.
- Historical rule time-to-flag medians are 41,700 / 96,480 / 345,540 seconds for
  streaming/daily/weekly. They are conditional on eligible detected accounts;
  undetected accounts are censored. This is not processing latency.
- Saved benchmark evidence includes the three offline core runs, maximum core
  RSS, 10,000 successful lookup samples with 0 errors and **0.155 ms p99**, and
  worst repaired fixture input-to-SSE p99 **403.871 ms**. These values are loaded
  from saved sources, not remeasured by the frontend tests. Browser rendering and
  a full-data live stack remain outside those historical latency claims.
- Currency exposure is selected per payment currency and shown independently;
  no mixed-currency sum or invented FX conversion. Exposure is a simulated
  observed-ledger proxy, not proven loss or money prevented.
- Live `amount` has no currency field. It remains **source units**. Payment
  format, deployed-model identity, attribution and calibrated account-risk
  probabilities are also absent. Zero model score and missing score are distinct.
- A reason code is a producer-reported signal, not proof of guilt. A cycle/chain
  code alone does not supply its missing supporting path. Nodes without a
  candidate are labeled **observed counterparties**, never “normal” or legitimate.
- `dropped_events` reports slow-subscriber disconnections; `history_evictions`
  reports bounded retention. Neither is silently relabeled as lost accepted candidates.

Charts use actual receipt buckets and reported families, saved discrete PR
operating points (no invented interpolated curve), conditional TTF statistics,
per-currency exposure and retained counterparties. Units, scope and source are
shown next to each chart. SVG titles/labels and tables provide non-color context.

## New read-only endpoint

`GET /api/network`

| Query | Default | Limits |
|---|---|---|
| `account` | all explicit endpoints | optional numeric account ID, matched verbatim |
| `hops` | 1 | 1–2, undirected neighborhood membership; edges remain directed |
| `limit` | 120 | 1–200 candidate edges |
| `window_seconds` | 86400 | 60–86400 |
| `basis` | `received` | `received` or `event` |
| `until` | current receipt epoch / latest retained event epoch | optional positive epoch |

Unknown parameters and invalid values return 400; other methods return 405;
store failures and the five-second response deadline return 503. It scans at most
1,000 returned active candidates and never queries detector state or changes a
risk decision. Frontend JSON requests have a six-second timeout. The existing
store interface does not accept request cancellation; an underlying Redis read
still follows the existing client's I/O/retry limits after an HTTP deadline.

Response fields include:

```text
nodes: [{id, has_candidate}]
edges: [{id, candidate_id, source, target, amount, currency:null,
         event_timestamp, received_at, reason_codes}]
time_basis, window_seconds, until, seed_account, hops
scanned_candidates, eligible_edges, missing_endpoint_candidates
omitted_edges, truncated, max_nodes:80, max_edges
scope:"active_retained_candidate_edges"
currency_available:false, supporting_motif_paths_available:false
manual_review_only:true
```

Edges are newest candidate ID first; nodes are sorted. Truncation and missing
endpoints are explicit. The graph is a bounded evidence snapshot, not the full
24-hour transaction graph or an exhaustive motif reconstruction. The existing
`/api/flags`, `/events`, `/health` and `/risk/{account}` contracts are unchanged.

## Performance, accessibility and error behavior

Candidate state is capped at 1,000, dedupe IDs at 2,000, recent-arrival metadata
at 1,000 and saved graph positions at 1,000. Pausing retains one additional bounded
array of object references. Explorer/alerts use 25-row pages, live shows at most
250 rows, and the edge table is scroll-bounded. Virtualization is unnecessary at
these limits. Filtering is local over the retrieved snapshot, with debounced
inputs; no million-row downloads occur. CSV exports only matching retrieved
records and escapes spreadsheet formula prefixes.

Graphs load the local library on demand, preserve positions where possible and
refresh explicitly rather than rebuilding on each SSE event. Reason highlighting
uses supplied edge tags; it does not invent paths. Empty, loading, missing-field,
HTTP error, timeout and replay-gap states are explicit. Native dialogs manage
modal focus; the mobile sidebar traps focus and makes the background inert.
Tables and node selection provide keyboard alternatives to canvas interaction.
No required hover-only action, remote font or automatic animation loop is added.

## Verification

Final recorded evidence is under `reports/frontend_redesign_20261117/`.

- TypeScript compilation, static production build and script checks passed.
- **13 new Node tests** passed, plus the existing **6-check transport harness**.
  Covers API success/failure/JSON/timeout handling, filtering and UTC windows,
  score availability, small-amount precision, escaping/CSV, typed table consumers, source hashes,
  deduplication, reconnect/reset, expired/malformed events, buffer limits and cleanup.
- **9 Chrome browser tests** passed on 1440×1000 and 390×844 viewports with reduced
  motion. Real HTTP/SSE used a separate in-memory API on port 18083. Explicit demo
  fixtures were posted there, never to an existing Redis/live service.
  Covers all ten routes with no console/page errors, actual POST-to-feed delivery,
  pause/resume, details, export, account lookup, empty/dense graphs (80-node and
  200-edge limits), source disclosure, theme/navigation/keyboard, loading/error
  recovery and the replay-gap banner. Keyboard focus is preserved during new arrivals,
  dialog close and skip navigation. The banner UI is tested with a hook; real
  replay/cursor semantics are tested by Go HTTP tests and both JS harnesses.
- `go test ./...` passed; `go test -race ./internal/api ./cmd/api ./internal/flags`
  passed. New endpoint tests cover exact links, bounds, windows, deterministic
  ordering, expiry, parameter validation, store failure and read-only behavior.
- This task did **not** rerun Redis integration measurements, ML training,
  full-data replay, natural 24-hour expiry or Docker Compose. Historical evidence
  is preserved and labeled; these are not silently claimed as new checks.

Early checks failed on a TS 7 removed compiler option, the initial Playwright
working directory, a template typo, fixture timing/reseeding assumptions and
mobile overflow from a visually hidden table header. These were corrected.
Dense graph test expectations also required clearing its prior motif filter.
The final runs passed; final test logs are retained locally under ignored
`work/`, and the earlier failure causes are recorded here. No failing check was
counted as a pass.

## Visual evidence

Screenshots are explicitly labeled demonstration data, not research incidents:

- `reports/frontend_redesign_20261117/screenshots/01-overview-desktop.png`
- `reports/frontend_redesign_20261117/screenshots/02-live-candidate-feed.png`
- `reports/frontend_redesign_20261117/screenshots/03-network-intelligence.png`
- `reports/frontend_redesign_20261117/screenshots/04-ml-research.png`
- `reports/frontend_redesign_20261117/screenshots/05-network-mobile.png`
- `reports/frontend_redesign_20261117/screenshots/06-overview-mobile-light.png`
- `reports/frontend_redesign_20261117/screenshots/07-current-demo-preview.png`

Chrome actually rendered the application. Desktop overview/network/research and
mobile layouts were inspected; no visual-only claim relies on a mockup.

## Unavailable capabilities and remaining limits

Full historical transaction search, actual live transaction throughput, engine
node/edge counts, uptime, queue depth, calibrated severity, producer/model identity,
currency/format filtering, account balances, complete holding/forwarding history,
full motif supporting paths and adjudicated reviewer outcomes are not in the
existing APIs. They are not fabricated. Only current retained evidence can be
exported or linked. SSE recovery remains bounded by existing replay retention;
expired cursors require an explicit snapshot reset. This local single-writer API
is not an authenticated, production financial case-management platform.

Natural 24-hour Redis expiration, Docker Compose and combined full-data
transaction-to-browser p99 remain unverified. The weak rule precision, known
historical reuse, independent-generalization gap and non-ACH failure remain
visible. A frontend redesign does not repair model quality.

## Preservation and Git

`preservation_verification.json` checks **1,129 protected files** against the
pre-change SHA-256 ledger: **1,129 unchanged, zero differences**. Includes frozen
models, thresholds, datasets, detection/store logic, research evidence, completed
academic submissions, review artifacts and unrelated existing files. All four
release statuses are unchanged. The only existing backend change registers the
new bounded read-only endpoint; original risk/scoring/ingestion handlers are intact.

Existing modified files: `README.md`, `internal/api/server.go` and the three
original dashboard assets. New frontend, endpoint/test, design-system, build and
verification files are separate. Unrelated untracked research/review files were
not staged, modified or removed. No commit, push, merge or deployment was performed.

## Current isolated preview

A separate in-memory preview is running at `http://127.0.0.1:18084/?demo=1`
with eight explicit demonstration records. It does not use the existing Redis
service. Reason codes are illustrative producer inputs, not a new detector
evaluation or ground-truth labels. See `demo_preview.json` and
`preview_browser_check.json`. This preview lasts while its local process is
running; the commands below start a fresh instance.

## Exact local commands

Start in one Terminal (no npm needed for the supplied prebuilt static assets):

```sh
cd /Users/prasadhemadri99/Desktop/upisheild
go run ./cmd/api -addr 127.0.0.1:18080 -redis-addr ""
```

Open `http://127.0.0.1:18080/`. Leave the server Terminal open. If the port is in
use, choose a free port; do not stop unrelated processes. An empty feed is valid.
For an isolated sample demonstration, open `http://127.0.0.1:18080/?demo=1` and
run this in a second Terminal:

```sh
curl -i http://127.0.0.1:18080/api/flags \
  -H 'Content-Type: application/json' \
  -d '{"account_id":"90000001","from_id":"90000001","to_id":"90000002","event_timestamp":1700000000,"detection_timestamp":1700000000,"amount":1250.50,"reason_codes":["FANIN_3","PASSTHRU_96"]}'
```

Open Live Monitor, inspect the sample, then open Network Intelligence and Account
Investigation. It is a manual-review sample without currency or a model score.
Stop only this server with `Ctrl-C`. To rebuild and verify:

```sh
cd /Users/prasadhemadri99/Desktop/upisheild
npm ci
npm run build
npm run check
npm test
npm run test:browser
go test ./...
go test -race ./internal/api ./cmd/api ./internal/flags
```

Browser tests require installed Chrome and free port 18083. Node 24.16.0 and Go
1.27.3 were used here. Existing Redis is optional; use `-redis-addr
127.0.0.1:16379 -candidate-ttl 24h` only when that instance is available.
