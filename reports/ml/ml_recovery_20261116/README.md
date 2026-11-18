# Controlled ML recovery study

Start with `ML_Recovery_Report.md` and `decision.json` after the coordinator has completed. This study uses the retained original HI-Small data and corrected Phase 4 features. It does not download a new source dataset, recreate deleted TransXion CSVs, change the live application or promote a model.

## Evidence files

- `experiment_plan.json`: bounded protocol frozen before new fits.
- `research_review.md`: primary research/documentation and reasons for trying or deferring approaches.
- `development_label_support.json`: train/validation label support by transaction format.
- `behaviour_observability.json`: train/validation class comparisons for existing causal activity signals; no historical feature selection.
- `results/`: individual validation measurements and fit configurations.
- `selection_lock.json`: validation-only choice, thresholds and predeclared ensemble weights, before new historical scoring.
- `all_results.json`, `evaluations/`: complete retrospective historical diagnostics with ordinary/tail and format strata.
- `operating_points.json`: precision/recall alternatives, including unsupported targets.
- `causal_case_capacity.json`: connected-case admission at 25/50/100/200 new cases per UTC day.
- `individual_alert_capacity.json`: separate 100-individual-alert/day simulation.
- `operating_policy_capacity.json`: baseline/selected comparisons for every supported predeclared cutoff policy, at the same causal case budgets and 100 individual alerts/day. These are descriptive and do not select on historical labels.
- `execution_stages.json`, `setup_issue.json`: successes and execution problems, retained explicitly.
- `tests.txt`, `existing_python_tests.txt`, `verification.json`: tests and preservation evidence.
- `figures/`: standalone PNG/SVG measurements.

The original released 12-feature model and corrected frozen experimental model are different baselines. A new historical result is not independent confirmation, and a higher precision cutoff is not necessarily a better ranking model.

## Reproduction prerequisites

Run in a separate working copy with retained private caches, **not by deleting these completed results**. The output paths are deliberately fixed to `reports/ml/ml_recovery_20261116`; the setup, fit and selection guards refuse to overwrite existing fitted evidence.

Required unchanged private inputs:

1. `reports/ml/phase4/work/features.f32`, `features.parquet`, `preprocessing.json` and the five aligned label/time/source/account arrays.
2. `reports/ml/phase4/work/models/lgb_original.joblib` and its saved validation/historical prediction arrays.
3. Verified `reports/final_completion/ml_precision_research/work/replay1/extras.f32` and its manifest.
4. Main project Python environment and the existing XGBoost dependencies in `reports/ml/phase4/work/deps`.
5. Python 3.12 for the isolated CatBoost runtime. Exact installed packages are listed in `cat_runtime_requirements.txt`; no existing project environment was upgraded.

These source data, caches and weights are intentionally not bundled or committed. The study cannot be rerun from the small report files alone.

## Full sequence in a fresh working copy

1. Open Terminal and enter the project:

   ```bash
   cd /Users/prasadhemadri99/Desktop/upisheild
   ```

2. Freeze a new output directory and prepare the existing encoded inputs:

   ```bash
   venv/bin/python experimental/mlrecovery/setup.py
   mkdir -p reports/ml/ml_recovery_20261116/work
   printf '/work/\n' > reports/ml/ml_recovery_20261116/.gitignore
   venv/bin/python experimental/mlrecovery/prepare.py
   venv/bin/python experimental/mlrecovery/observability.py
   ```

3. Create the isolated CatBoost environment using the already available Python 3.12. Install the pinned requirements saved with this study (copy that small text file into the fresh copy first):

   ```bash
   .venv-ml-tools/bin/python -m venv reports/ml/ml_recovery_20261116/work/cat_runtime
   reports/ml/ml_recovery_20261116/work/cat_runtime/bin/python -m pip install \
     -r reports/ml/ml_recovery_20261116/cat_runtime_requirements.txt
   ```

4. Run the first fit, then the sequential coordinator. The coordinator completes the remaining fits, locks selection, then scores the previously examined history. Fits are sequential to limit memory use:

   ```bash
   venv/bin/python -u experimental/mlrecovery/worker.py lgb_budget1800
   venv/bin/python -u experimental/mlrecovery/run.py
   ```

5. Evaluate only after every successful method has its locked historical prediction file. Run the new and existing regression suites and capture the actual outputs:

   ```bash
   venv/bin/python -u experimental/mlrecovery/evaluate.py
   venv/bin/python -u experimental/mlrecovery/operating_queues.py
   PYTHONDONTWRITEBYTECODE=1 venv/bin/python -m unittest discover \
     -s experimental/mlrecovery -p 'test_recovery.py' -v \
     > reports/ml/ml_recovery_20261116/tests.txt 2>&1
   PYTHONDONTWRITEBYTECODE=1 venv/bin/python experimental/completionphase3/python_regression.py \
     > reports/ml/ml_recovery_20261116/existing_python_tests.txt 2>&1
   ```

6. Verify preservation and build the report/figures. Reports read measured JSON; they cannot fit a model or change the selection:

   ```bash
   venv/bin/python experimental/mlrecovery/verify.py
   venv/bin/python experimental/mlrecovery/report.py
   reports/ml/ml_recovery_20261116/work/cat_runtime/bin/python \
     experimental/mlrecovery/figures.py
   ```

If a fit fails or times out, its failure remains in `execution_stages.json`; never call a skipped/failed model a successful test. Read and resolve actual errors before concluding. A new run need not be bit-for-bit identical across hardware/library versions; no repeated fit determinism was measured here.

## Scope of the queue measurements

Queue simulations begin empty at each evaluation boundary, including a full nominal budget on the first partial UTC day. All decisions use only the candidate arriving at that moment and already observed connections. They do not rank a whole future day. A connected case can grow to many transactions, so daily case slots and individual alert limits are reported separately. Late synthetic clusters and days with few transactions are not representative production review workloads.

All release files remain `manual_review_only`, with automated actions disabled. Independent confirmation, live schema adaptation and real UPI transfer remain outside these historical diagnostics. No review pilot, reviewer-derived training labels, push, merge or deployment is part of this study.
