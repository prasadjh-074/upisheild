# Reproduction instructions

The study is complete. Do not rerun fitting in its completed output directory. No commands below download a dataset, use reviewer labels or alter application/release code.

## Recheck this completed study without training

Open Terminal and run these steps in order:

```bash
cd /Users/prasadhemadri99/Desktop/upisheild

PYTHONDONTWRITEBYTECODE=1 venv/bin/python -m unittest discover \
  -s experimental/nonachrecovery -p 'test_study.py' -v

venv/bin/python experimental/nonachrecovery/verify.py
```

The existing captured test logs remain the evidence of the completed run. `verify.py` rechecks protected hashes, original-source provenance, model weight hashes, selection locks and recorded admission checks. Full matrix/private model caches are required for that verification.

## Required private inputs

- Original immutable `HI-Small_Trans.csv`.
- Phase4 `reports/ml/phase4/work/features.f32` ([5078345,148], float32), aligned metadata/label arrays, Parquet, preprocessing JSON, frozen model and its validation/historical predictions.
- November16 frozen ensemble predictions and format-code array under `reports/ml/ml_recovery_20261116/work/`.
- Phase6 `reports/ml/phase6/work/pattern_rows.json` and model_comparison.json.
- Existing phase reports/submission and protection baseline, retained locally. Exact protected hashes are in protected_before.json.
- Main project Python (LightGBM4.7.0, NumPy, scikit-learn, Polars, joblib) and existing matplotlib environment. November16 runtime_environment.json records relevant library versions.

Weights, source data and caches are intentionally not bundled with these reports. Reproduction from only a source checkout is insufficient. Deleted TransXion CSVs are neither required nor permitted.

## Full experiment in a fresh research copy

Use a fresh filesystem research copy containing the source and required private inputs above. Keep the completed study intact. Output paths are fixed; `setup`, audit, shift, decision and fit guards refuse to overwrite existing evidence. The following commands apply only to that fresh copy after entering its project root.

1. Create the isolated output directory, freeze protection/experiment metadata, and complete the two prerequisite audits:

```bash
mkdir -p reports/ml/non_ach_recovery_20261116/work
venv/bin/python experimental/nonachrecovery/study.py setup
venv/bin/python experimental/nonachrecovery/study.py audit
venv/bin/python experimental/nonachrecovery/study.py shift
venv/bin/python experimental/nonachrecovery/study.py history_check
venv/bin/python experimental/nonachrecovery/decision.py
```

2. Inspect01/02/03 and the frozen training_plan.json. The current recorded evidence supports exactly two pooled controls. Run the first fit and then the coordinator, which runs B, freezes validation-only thresholds/allocation, and only then scores new-model history:

```bash
venv/bin/python -u experimental/nonachrecovery/fit.py A_nonACH
venv/bin/python -u experimental/nonachrecovery/run.py
```

The coordinator does not retrain A. It waits for A's result if that first fit is still running. B uses the same architecture with positive weight3. No other fits are authorized by this protocol.

3. Run component/queue analysis and tests:

```bash
venv/bin/python experimental/nonachrecovery/analyze.py

PYTHONDONTWRITEBYTECODE=1 venv/bin/python -m unittest discover \
  -s experimental/nonachrecovery -p 'test_study.py' -v \
  > reports/ml/non_ach_recovery_20261116/focused_tests.txt 2>&1

PYTHONDONTWRITEBYTECODE=1 venv/bin/python \
  experimental/completionphase3/python_regression.py \
  > reports/ml/non_ach_recovery_20261116/regression_tests.txt 2>&1
```

4. Verify, generate all reports, and produce the scientific figures:

```bash
venv/bin/python experimental/nonachrecovery/verify.py
venv/bin/python experimental/nonachrecovery/report.py
venv/bin/python experimental/nonachrecovery/plot_data.py

reports/ml/ml_recovery_20261116/work/cat_runtime/bin/python \
  experimental/nonachrecovery/figures.py
```

The last command uses the existing matplotlib-capable runtime; no CatBoost training occurs in this study.

## Interpretation and reproducibility limits

- Training and validation are chronological and preserve timestamp groups. Every history query uses strictly earlier timestamp groups; current transaction attributes are completed-ledger observations.
- New model thresholds and review allocation are frozen before new-model historical scoring. All historical labels were previously examined, so this is development evidence.
- Queue admission never reads labels or future scores. Independent enumeration checks the same per-day eligible arrival prefixes, not a retrospective top-K ranking.
- No transfer of unused reserved slots. The interval starts empty, with a full budget on its first partial day. Utilization uses observed days with input transactions and excludes empty calendar gaps.
- No second training run was performed to establish bit-identical model weights. The deterministic admission tests and24 independent queue comparisons passed. Hardware/library differences can change fitted weights; timestamps and verification metadata naturally differ on reproduction.
- An initial provenance assertion inherited an incorrect all-ACH claim from previous reports. Actual mapping and raw-source verification found3208 ACH and1 Bitcoin row. The failed log and initial draft are preserved privately. Current source verifies actual formats and includes the correction before a fresh run; original frozen pre-fit metadata are preserved, not silently rewritten. This textual correction does not change any feature, target, threshold or weight.
- No new Go tests or live Redis/API/SSE benchmark are claimed; application code is unchanged and these are offline Python research changes.
