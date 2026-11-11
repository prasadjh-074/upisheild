# Event-time temporal-window sensitivity

This isolated offline study compares 24-hour, 7-day, and 30-day graph windows
using the existing event-time v3 split. It does not train a model, select or
write a threshold, regenerate production features, or change alert/release
files. All releases stay `manual_review_only`.

## Study design

- Replays the immutable, timestamp/source-row ordered v3 mapping through the
  end of validation only. The replay does not parse the label field and does
  not request the first test row.
- Derives validation rows from pre-timestamp-group graph state, then applies
  the full equal-timestamp group. Window-specific account rule state and
  temporal cycle/chain search use the same 24h, 7d, or 30d window.
- Compares the current two-signal rules, the one-signal counterfactual, a
  label-free motif-focused union, and frozen v1/v3 LightGBM score rankings.
  The saved model scores are capacity rankings across all validation rows;
  saved thresholds are not used or changed.
- Groups candidate transactions into connected cases per UTC day using
  transitive same-role sender/sender or receiver/receiver links. A case ranks
  by its maximum transaction score, then earliest time, source row, and stable
  event position. Budgets are 50, 100, 250, and 500 cases per day.
- Freezes candidate selection and case ordering before validation labels or
  validation pattern records are opened. Pattern rows are exact-joined on the
  ten non-label raw transaction attributes. The source-label column is not
  used in this join.
- Reports transaction precision/recall, Wilson lower bound, exact pattern-row
  recall, validation-visible ring coverage, pattern type, case size, and
  repeated case workload. “Fully covered ring” means every pattern row for
  that ring visible in validation was selected; it does not claim coverage of
  ring rows outside validation.

This is exploratory use of a previously examined validation period, not
independent confirmation. The existing 24h five-hop, branching, work, and flow
bounds remain in force for 7d/30d searches. Increased-window cap hits are
reported and can reduce the completeness of those motif signals.

## Reproduce

Run these commands from the repository root. Use a new `RUN_ID` each time;
every output directory refuses overwrite.

```sh
RUN_ID=rerun_01
STUDY=event_time_v3/causal_transaction_attribute_ablation/temporal_window_sensitivity
SIGNALS="$STUDY/signals/$RUN_ID"
mkdir -p "$SIGNALS"

GOCACHE=/tmp/upishield-go-cache go run ./event_time_v3/causal_transaction_attribute_ablation/temporal_window_sensitivity/cmd/windowreplay \
  -mapping event_time_v3/ordered_transactions.csv \
  -train-end 3046861 -validation-end 4062781 -window-seconds 86400 \
  -out-dir "$SIGNALS/window_24h"

GOCACHE=/tmp/upishield-go-cache go run ./event_time_v3/causal_transaction_attribute_ablation/temporal_window_sensitivity/cmd/windowreplay \
  -mapping event_time_v3/ordered_transactions.csv \
  -train-end 3046861 -validation-end 4062781 -window-seconds 604800 \
  -out-dir "$SIGNALS/window_7d"

GOCACHE=/tmp/upishield-go-cache go run ./event_time_v3/causal_transaction_attribute_ablation/temporal_window_sensitivity/cmd/windowreplay \
  -mapping event_time_v3/ordered_transactions.csv \
  -train-end 3046861 -validation-end 4062781 -window-seconds 2592000 \
  -out-dir "$SIGNALS/window_30d"

PYTHONDONTWRITEBYTECODE=1 ./venv/bin/python \
  event_time_v3/causal_transaction_attribute_ablation/temporal_window_sensitivity/analyze.py \
  --signals-root "$SIGNALS" \
  --out-dir "$STUDY/results/$RUN_ID"
```

## Tests

```sh
go test ./internal/detectors \
  ./event_time_v3/causal_transaction_attribute_ablation/temporal_window_sensitivity/cmd/windowreplay

PYTHONDONTWRITEBYTECODE=1 ./venv/bin/python -m unittest \
  event_time_v3.causal_transaction_attribute_ablation.temporal_window_sensitivity.test_analyze -v
```

## Outputs

- `results/<run-id>/report.md`: readable comparison and limitations.
- `results/<run-id>/report.json`: full metrics, exact pattern joins, model and
  input hashes, split boundary, and protected-artifact ledger.
- `results/<run-id>/budget_summary.csv`: one row per window, method, and daily
  case budget.
- `signals/<run-id>/window_*/signals.csv`: label-free validation candidate
  signals; local generated CSVs are ignored by Git.
- `signals/<run-id>/window_*/summary.json`: row-boundary and bounded-search
  counters for each replay.

If a method improves pattern/ring coverage against a baseline, examine its
transaction precision and case sizes together. A small case count can still
contain a very large number of transactions. These development results do not
change the release gate or authorize automated actions.
