# Event-time pipeline

This is a separate LightGBM 4.7.0 v4 pipeline. The original source-order model, threshold, features, alerts, review workbooks, and release status remain the baseline and were not overwritten.

## Ordering and graph state

Batch replay sorts by `Timestamp` ascending, then original zero-based `SourceRowPosition` ascending. The position is retained in `ordered_transactions.csv` and alert rows; it is excluded from the 12 model features. All rows sharing a timestamp derive features from the graph state before that timestamp group, then the complete group is applied. Timestamp groups do not cross the train, validation, or test boundary.

For live input, `-mode watermark` uses a configurable watermark `max_seen_timestamp - allowed_lateness_seconds` and a maximum buffered-event count. It releases complete timestamp groups strictly below the watermark. An event at or behind the watermark is counted in `late_rows`, written to `late_events.csv`, and never applied to graph state. A full buffer returns an explicit error for backpressure; the event is not silently dropped. The targeted fixture (timestamps 10, 13, 11; one-second allowed lateness) reported one late row. Globally sorted batch replay reported zero late rows.

## Artifacts

- `ordered_transactions.csv` — timestamp/source-row order and original row traceability.
- `ml_features.csv` — timestamp, the unchanged 12-feature schema, and label; no row-position feature.
- `lgbm_model.txt`, `lgbm_threshold.txt` — separate v4 model and validation-selected threshold.
- `split_manifest.json` — hashes, timestamp-group-preserving split boundaries, model parameters, metrics, and release-gate result.
- `prediction_parity.json` — fixed Python prediction samples used by the Go parity test.
- `ml_alerts.csv` — Go inference output with event-time and source-row positions.
- `release_status.json`, `run_summary.json`, `late_events.csv` — release decision, replay/scoring counters, and late-event output.
- `threshold_policy_report.json` — validation-only threshold-policy evidence for every score cutoff; this report does not rewrite `lgbm_threshold.txt`.

The large ordered/features CSVs, model and threshold files, and exhaustive
threshold-policy JSON are local generated artifacts excluded from GitHub.
The split manifest and experiment summary remain available here; regenerate
the omitted files from the authorized source dataset when needed.

## Reproduction commands

```sh
GOCACHE=/tmp/upisheild-go-cache go run ./cmd/eventtime -mode batch -input HI-Small_Clean.csv -out-dir event_time/replay_run -graph-window-seconds 604800
venv/bin/python ml/train_event_time_lgbm.py --features event_time/replay_run/ml_features.csv --mapping event_time/replay_run/ordered_transactions.csv --model-out event_time/replay_run/lgbm_model.txt --threshold-out event_time/replay_run/lgbm_threshold.txt --manifest-out event_time/replay_run/split_manifest.json --parity-out event_time/replay_run/prediction_parity.json --release-status-out event_time/replay_run/release_status.json --graph-window-seconds 604800
GOCACHE=/tmp/upisheild-go-cache go run ./cmd/eventtime -mode score -out-dir event_time/replay_run
GOCACHE=/tmp/upisheild-go-cache go test ./...
GOCACHE=/tmp/upisheild-go-cache go test ./cmd/eventtime -run '^TestEventTimeModelMatchesPythonPredictions$' -count=1 -v
GOCACHE=/tmp/upisheild-go-cache go test ./internal/graph -run '^$' -bench '^BenchmarkSlidingGraphIngest$' -benchmem -benchtime=3s -count=1
GOCACHE=/tmp/upisheild-go-cache go test ./internal/detectors -run '^$' -bench '^BenchmarkTemporalPatternSearchBounded$' -benchmem -benchtime=3s -count=1
```

Generation and scoring refuse to overwrite existing event-time artifacts. Use a new output directory for a new run. Watermark mode also requires a distinct empty output directory, for example `event_time/live_replay`.

## Evaluation

The event-time split contains 3,046,861 train rows, 1,015,920 validation rows, and 1,015,564 test rows. The validation-selected threshold is `0.7762833593347094`; validation precision was 90.91% on 11 candidates. Test precision was 6.54%, recall 0.56%, AUPRC 0.03273, with 153 candidates and a 95% Wilson precision interval of 3.59%–11.61%. The test failed the promotion gate, so release status is `manual_review_only` and automated actions remain disabled.

If no non-empty validation threshold reaches the 90% point-precision target, the trainer writes the explicit `1.0` fallback, records `validation_target_met: false`, and keeps the release manual-review-only. That fallback was not used for this run because validation had a qualifying point threshold.

The hardened policy is stricter than the original point-precision selection: at least 50 validation candidates, at least 90% point precision, and a two-sided 95% Wilson lower bound of at least 90% are required. The selection objective is highest validation recall with deterministic tie-breaking. The current event-time policy report evaluated 1,012,388 validation cutoffs and found no eligible threshold, so it records a failed selection and fallback `1.0`. The report is evidence only; the current model, saved threshold, alerts, and release status were not changed.

The Go full-file replay scored 5,078,345 rows and emitted 187 review candidates. Source-order replay emitted 741. These are separate pipelines with different feature ordering, feature timing (source-order features include the current transaction; event-time features use pre-group state), and split windows. The count difference is 554 fewer event-time candidates, not a paired transaction-level performance comparison.

Source-order validation/test precision, recall, and AUPRC were 90.07%/12.82%/0.26683 and 67.31%/11.19%/0.19412, respectively. Event-time validation/test values were 90.91%/0.92%/0.10941 and 6.54%/0.56%/0.03273.

For 187 ML candidates, temporal search performed 374 searches (cycle and chain search per candidate) and examined 5,268 predecessor edges. Rejection counters count failed edge extensions: 4,006 on timestamp checks and 1,250 on amount conservation. The branching cap was hit 192 times; the 4,096-edge per-event work budget was never exhausted. Maximum observed work was 64 examined edges for one candidate.

The event-time model SHA-256 is `23cbb6e6a6bed72585716d14674baa529c625cc235261d954fa0b686f362f7e5`; the feature-file SHA-256 is `a12733c1ec86d8cc7adb20e843e1ecc88ab9970fb3f8272e1b54b7739d73bc36`. Go/Python parity passed on 200 fixed rows with maximum absolute error `2.22e-16` against the `1e-12` tolerance.

## Limitations

The event-time batch path globally sorts the full input in memory. The live watermark path bounds disorder and memory; it cannot recover events at or behind the watermark and can fail explicitly when the event-count buffer fills. Temporal pattern search remains deliberately bounded to 16 incoming edges per account and 4,096 examined edges per candidate, so paths beyond those caps may be missed. Neither pipeline establishes behavior for a production feed with a different lateness distribution or future label prevalence.
