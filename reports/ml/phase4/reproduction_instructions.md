# Reproduce Phase 4

Use an isolated experimental branch and the original raw CSV. Run from `/Users/prasadhemadri99/Desktop/upisheild`. New output directories are required; historical data/model files are never overwritten.

```sh
mkdir -p reports/ml/phase4/work/deps
venv/bin/python -m pip install --no-deps --target reports/ml/phase4/work/deps xgboost==3.1.3

go run ./experimental/phase3/cmd \
  -input HI-Small_Trans.csv \
  -split-manifest event_time/split_manifest.json \
  -out-dir reports/ml/phase4/work/full_csv \
  -sample-every 1

POLARS_MAX_THREADS=4 OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 \
  venv/bin/python experimental/phase4/prepare.py
PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=4 \
  venv/bin/python experimental/phase4/train.py
venv/bin/python experimental/phase4/summarize.py
.venv-ml-tools/bin/python experimental/phase4/plot_results.py
```

The recorded run used Python/NumPy/sklearn/LightGBM versions in each result and isolated XGBoost 3.1.3. Preparing an already-existing Parquet output is refused; choose a new workspace for a clean reproduction. Successful training resumes completed candidate files only under the identical fixed plan; failures stop the runner and remain in logs. New independent runs should use a fresh directory rather than reusing model results. Model parameters, seeds, input/model hashes, thread counts, training time, peak RSS and latency appear in the registry.

The full CSV was verified against its generator hash, converted to Zstd Parquet, cross-checked against all 526 Phase3 sample rows and then removed only as this phase's own temporary intermediate. The Parquet retains all rows. Monetary sums use exact decimals; model inputs intentionally use float32 after train-fitted transforms. Raw feature version is phase3-causal-currency-v1; model matrix has 148 encoded inputs from 83 raw features.

Large data, memory maps, dependencies, predictions and joblib models remain under ignored `work/`. Do not stage them. No production model/threshold/API/dashboard file is edited. Test scores are guarded behind `selection_lock.json`; the historical test is diagnostic, never a fresh holdout. Review-pilot execution and AI-derived labels are excluded.

Application tests: `go test -count=1 -v ./...`; existing Python suites and new Phase4 regression evidence are saved under this report directory. The one initially failed regression fixture compared different float dtypes; correcting it to compare identical float32 inputs resolved the assertion. No pipeline or model result was changed to fix that fixture.
