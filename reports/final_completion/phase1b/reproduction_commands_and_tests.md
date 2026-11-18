# Reproduction and tests

All new source is under `experimental/phase1b/`. The original Phase1 simulator/currency adapter was copied as a versioned observation-only study scaffold so private state could be instrumented without changing production. Public graph/path engines are reused. Baseline file hashes prove the copied adapter retains original detections. Fixed source hashes and all preserved artifact hashes are checked before report generation.

From Terminal:

```bash
cd /Users/prasadhemadri99/Desktop/upisheild
GOCACHE=/tmp/upisheild-go-cache go test -count=1 ./...
GOCACHE=/tmp/upisheild-go-cache go test -race -count=1 ./experimental/phase1b/...
PYTHONDONTWRITEBYTECODE=1 venv/bin/python -m unittest discover -s experimental/phase1b -p 'test_*.py' -v
```

The source-ledger snapshot export was produced with:

```bash
GOCACHE=/tmp/upisheild-go-cache go run ./experimental/phase1b/cmd
```

It refuses an existing probe/flag output. Do not rerun into completed paths. `work/probes.bin` is a packed little-endian118-byte record per non-self endpoint; its manifest carries currency identity and explicit schema. Metadata labels never enter rule predicates. `study.py diagnose` and `study.py select` reproduce development analysis; `select` refuses an existing selection lock. Do not erase a lock to tune against historical results. The secondary validation-only workload lock was recorded transparently after the original precision/recall winner was found to increase false-alert volume.

To replay the frozen finalists again, use new directories:

```bash
GOCACHE=/tmp/upisheild-go-cache go run ./experimental/phase1b/runner   reports/final_completion/phase1b/selected_rule.json   reports/final_completion/phase1b/work/coverage_new
GOCACHE=/tmp/upisheild-go-cache go run ./experimental/phase1b/runner   reports/final_completion/phase1b/workload_rule.json   reports/final_completion/phase1b/work/workload_new
PYTHONDONTWRITEBYTECODE=1 venv/bin/python experimental/phase1b/analyze.py
PYTHONDONTWRITEBYTECODE=1 venv/bin/python experimental/phase1b/baseline_details.py
PYTHONDONTWRITEBYTECODE=1 venv/bin/python experimental/phase1b/report.py
```

Reports use the official first/repeat runs, both immutable original datasets, exact annotation re-joins, saved test logs and candidate-key parity. Changing a reproduction directory does not redirect official evidence automatically. Large snapshots, local CSVs and experimental run artifacts remain in ignored `work/`; no source dataset/model weight should be committed.

Tests cover rule boundaries, recency, signal union, no all-feature requirement, repeat/diversity conditions, label/ID independence, cooldown boundary/currency/rejection behavior, future invariance and same-timestamp isolation. Full Go/offline candidate-key parity is checked for both finalists; each mode's repeat CSV is byte-identical and repeat semantic metrics match excluding clocks/paths. Original Phase1 flags reproduce exactly. There is no model fitting or production deployment.

## Actual results

Go test cases: 128 passed, 4 skipped (live Redis not configured), 0 failed. The new Python rule/analysis tests passed; experimental race tests passed. All 362 protected files match. The full Python ML/regression run passed 59 tests, recorded in `python_regression_tests.txt`. Native processing durations are measurements, not functional-determinism fields. No Git commit or push was performed. A final report-only quoting error was corrected before successful generation; `logs/report_syntax_failure.txt` retains it. No measurements or locks changed.
