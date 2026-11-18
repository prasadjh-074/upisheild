# Reproduction and provenance

From `/Users/prasadhemadri99/Desktop/upisheild`, using the existing trusted local environment and Phase4 feature bundle:

```bash
PYTHONDONTWRITEBYTECODE=1 venv/bin/python experimental/phase6/study.py initialize
PYTHONDONTWRITEBYTECODE=1 venv/bin/python -m unittest discover -s experimental/phase6 -p 'test_*.py' -v
PYTHONDONTWRITEBYTECODE=1 venv/bin/python experimental/phase6/study.py run
PYTHONDONTWRITEBYTECODE=1 venv/bin/python experimental/phase6/study.py evaluate
PYTHONDONTWRITEBYTECODE=1 venv/bin/python experimental/phase6/study.py perturb
PYTHONDONTWRITEBYTECODE=1 venv/bin/python experimental/phase6/profiles.py
PYTHONDONTWRITEBYTECODE=1 venv/bin/python experimental/phase6/study.py verify
venv/bin/python experimental/phase6/report.py
```

`run` resumes completed Phase6 fits; it does not retrain frozen Phase4/5. The initial plan fixes feature masks, hyperparameters, weighting, support floors and thresholds' validation selection rule. `evaluation_lock.json` is written after all validation thresholds, before new-model historical scoring. It does not erase prior historical-test exposure. New-model early stopping and thresholds use validation. Fixed Phase4 preprocessing was learned on original training only. Raw metadata and labels do not enter predictors. Pattern metadata joins are evaluation-only.

Ignored `work/` contains new local experimental weights, training weights, pattern join cache and prediction arrays. Per-fit JSON includes the encoded feature mask, training counts, threshold selection and importance. Do not commit large model/matrix/prediction artifacts. No Git commit or push, production deployment, pilot, or reviewer labeling was performed in this phase.

The original IBM paper was consulted for the distinction between structured patterns and integration labels. A later web re-fetch timed out; the successful initial text extraction supported the cited Appendix Table8 distinction. No external data was downloaded as new confirmation. Package LightGBM4.7.0 emits an `eval_set` deprecation warning; it is preserved in worker logs and did not cause a fit failure.
