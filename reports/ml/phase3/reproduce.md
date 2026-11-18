# Reproduce Phase 3

Run from the project directory. Existing output directories are refused. Use a new suffix for reruns.

```sh
cd /Users/prasadhemadri99/Desktop/upisheild
go test -count=1 -v ./experimental/phase3/...
go test -count=1 -v ./...
PYTHONDONTWRITEBYTECODE=1 venv/bin/python -m unittest discover -s ml -p 'test_*.py' -v

go run ./experimental/phase3/cmd \
  -input HI-Small_Trans.csv \
  -split-manifest event_time/split_manifest.json \
  -out-dir reports/ml/phase3/sample_new_run \
  -sample-every 10000
```

The input is the immutable original eleven-column source, not the currency-free cleaned CSV. The generator sorts by event time/source position and processes all rows. Sampling controls retained outputs only, never the historical state. Output is committed atomically from a partial CSV only after successful completion and an unchanged source hash. An interrupted run is marked INCOMPLETE; partial outputs are never training-ready.

For an eventual full feature table (not produced in this phase), use a fresh ignored directory and `-sample-every 1`:

```sh
go run ./experimental/phase3/cmd \
  -input HI-Small_Trans.csv \
  -split-manifest event_time/split_manifest.json \
  -out-dir reports/ml/phase3/full_features_new_run \
  -sample-every 1
```

This generates features only; it does not fit a model. Full tables can be large and must not be staged in Git. All generated sampled tables in this phase are small evidence artifacts, not a substitute for the complete training population. `build_validation_report.py` reproduces the joins, schema copy and reports from the three recorded replay outputs and immutable source artifacts.
