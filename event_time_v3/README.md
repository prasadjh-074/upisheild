# Event-time v3 feature-contract experiment

This is an isolated, exploratory feature-schema experiment. It does not replace
the existing event-time or source-order models, thresholds, feature files,
alerts, M6 outputs, or release statuses. Its release status is
`manual_review_only`, with automated actions disabled.

## Corrected feature contract

- The rolling graph window is exactly 86,400 seconds.
- Expired edges are removed before a timestamp group is scored or used to
  derive features. Every row in an equal-timestamp group sees the same
  pre-group graph state; the group is ingested only after feature emission.
- `*_InAmt24h` and `*_OutAmt24h` are rolling amounts inside that active window.
- `*_InPeerDegree24h` and `*_OutPeerDegree24h` count distinct active peers,
  rather than repeated transfer edges.
- `Sender_PassRatio24h` is sender rolling outflow divided by rolling inflow.
- `Sender_HoldMins24h` is elapsed time since the latest active inbound event;
  `999999` means no active inbound event is available.
- `Rule_Hit` means the current transaction meets the existing account-rule
  candidate condition for either endpoint. This makes its scope transaction
  level; the v1 field was sender-side only.
- Timestamp, row position, and label are traceability/target columns, not model
  inputs.

The v3 feature columns have explicit peer-degree names to prevent a model from
silently treating transaction counts as distinct degree. The timestamp and
same-group policy remain aligned with the ordered transaction mapping.

## First model result

The same LightGBM 4.7.0 training configuration and chronological 60/20/20
boundaries were used for this first combined correction. The released v1 model
used a 7-day rolling graph and transfer-edge counts; v3 changes the window,
expiration timing, degree semantics, and `Rule_Hit` scope together. This is a
diagnostic bundle, so its result cannot attribute the metric change to just one
of those changes.

| Model | Validation AP | Test AP | Validation threshold policy | Release |
|---|---:|---:|---|---|
| Existing event-time v1 | 0.10941 | 0.03273 | Historical threshold 0.77628; only 11 validation candidates, so it fails the hardened minimum-50/Wilson policy | Manual review only |
| Corrected event-time v3 | 0.02228 | 0.03519 | No eligible threshold; fallback 1.0 | Manual review only |

The v3 test AP is slightly higher in this already-examined test partition, but
validation AP is substantially lower. The test partition has been examined in
prior analyses and this experiment; it is not a fresh confirmation set. Do not
claim this as a general improvement or use the test partition for further
feature/threshold selection. At the safe fallback threshold 1.0, Go scored all
5,078,345 rows and emitted zero candidates.

## Pattern-coverage counterfactual

The account rules were also replayed on the corrected 24-hour graph with the
current two-signal gate and an offline one-signal variant. This isolates the
tradeoff from model scoring; temporal cycle/chain candidates are excluded.

| Account-rule policy | Candidate rows | Labeled precision | Labeled recall | Listed-pattern transaction recall | Rings with any candidate | Fully covered rings |
|---|---:|---:|---:|---:|---:|---:|
| Current two-signal rule | 555,733 | 0.1414% | 15.18% | 448/3,209 (13.96%) | 158/370 (42.70%) | 20/370 (5.41%) |
| One signal on either endpoint | 2,786,552 | 0.1223% | 65.85% | 2,199/3,209 (68.53%) | 310/370 (83.78%) | 85/370 (22.97%) |

The one-signal version finds many more labeled and listed-pattern transactions,
but flags **54.9% of every transaction** and has lower precision. It is not
practical for the existing review workflow as-is. Pattern coverage improves
substantially, but it comes with an approximately five-fold candidate increase.
This supports testing motif-specific signals and review-capacity controls,
rather than simply dropping the two-signal gate.

Per-type counts and hashes are in `pattern_ablation/pattern_coverage.json`; the
human-readable comparison is in `pattern_ablation/pattern_coverage.md`. The
candidate streams are in the same directory. They are experimental outputs and
do not modify the M6 files.

## Integrity and artifacts

- All 5,078,345 source rows were processed; late rows: 0.
- Source transaction SHA-256 before/after: `6b1a5d229a353bfeb0303a684c9688322052e4c2111cf1aa95c12af774e090cc`.
- The v3 ordered mapping SHA-256 is identical to the existing event-time mapping: `4a784da1097993ec917d74862113cb3a67f3a147bd757ec3432ed4cc25635606`.
- New feature SHA-256: `93254b29311de9fb7f2120ad6c347cdf455b6ce0fe3c17056e06f360e36d774f`.
- Model SHA-256: `0db12d00a455c26785c2df439a8cea6babea0b2ca64a19b9942f34f141b2f9bc`.
- The existing v1 model, threshold, features, ordered mapping, and final M6
  streaming/daily/weekly files match their recorded hashes.

The generated feature/mapping CSVs, model, threshold, parity fixture, split
manifest, release status, and Go alert summary are in this directory. All new
CSV/model artifacts are ignored by Git; this README and the implementation
changes are reviewable source changes.

## Reproduce

From the repository root:

```sh
go run ./cmd/eventtime \
  -mode batch \
  -input HI-Small_Clean.csv \
  -out-dir event_time_v3 \
  -graph-window-seconds 86400 \
  -feature-schema event-time-v3

venv/bin/python ml/train_event_time_lgbm.py \
  --features event_time_v3/ml_features.csv \
  --mapping event_time_v3/ordered_transactions.csv \
  --source-transactions HI-Small_Clean.csv \
  --baseline-manifest event_time/split_manifest.json \
  --model-out event_time_v3/lgbm_model.txt \
  --threshold-out event_time_v3/lgbm_threshold.txt \
  --manifest-out event_time_v3/split_manifest.json \
  --parity-out event_time_v3/prediction_parity.json \
  --release-status-out event_time_v3/release_status.json \
  --graph-window-seconds 86400 \
  --exploratory-only

go run ./cmd/eventtime \
  -mode score \
  -out-dir event_time_v3 \
  -model event_time_v3/lgbm_model.txt \
  -threshold-file event_time_v3/lgbm_threshold.txt \
  -features event_time_v3/ml_features.csv \
  -mapping event_time_v3/ordered_transactions.csv \
  -alerts event_time_v3/ml_alerts.csv

go run ./cmd/patternablation \
  -mapping event_time_v3/ordered_transactions.csv \
  -out-dir event_time_v3/pattern_ablation

venv/bin/python ml/evaluate_pattern_ablation.py \
  --root . \
  --out-dir event_time_v3/pattern_ablation
```

## Connected-case workload study

`case_workload_final/` compares the existing two-signal and one-signal account
rules, a motif-focused ranking of existing event-time detector outputs, and
the saved v1/v3 LightGBM scores at 50, 100, 250, and 500 connected cases per
UTC day. Cases link transitively by same-role sender or receiver IDs, within
the same UTC day and chronological split. Ranking and grouping do not receive
labels; labels are applied after selection for coverage and precision metrics.
The report includes transactions per case because connected components can
grow far beyond a single transaction.

The 3,209 supplied pattern transactions exact-joined to 3,209 unique source
rows. The study reuses existing pre-group event-time features and preserves
same-timestamp isolation. It adds no model features or dedicated detector for
every pattern class, and does not alter models, thresholds, alerts, or release
status. Existing validation/test labels and pattern rows have been examined;
test results are retrospective, not independent confirmation. See
`case_workload_final/case_workload_report.md` and
`case_workload_final/case_workload_metrics.json`.

Reproduce in a new output directory with:

```sh
PYTHONDONTWRITEBYTECODE=1 venv/bin/python ml/analyze_case_workload.py \
  --out-dir event_time_v3/case_workload_reproduction
```

## Next evidence needed

No tested ranking method improves validation pattern/ring coverage over the
two-signal baseline at the same case budget while maintaining labeled
transaction precision. The ML rankings cover more patterns, but are far below
the baseline validation precision and often select very large connected
components. Keep the release manual-only. Better validation requires a
reviewable cap on transactions per case or better case splitting, followed by
evaluation on a newly labelled future window or an independent compatible
dataset. The existing test split must remain diagnostic-only.
