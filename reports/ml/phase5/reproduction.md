# Reproduce frozen diagnostics

From `/Users/prasadhemadri99/Desktop/upisheild`:

```sh
PYTHONDONTWRITEBYTECODE=1 venv/bin/python -m unittest discover -s experimental/phase5 -p 'test_*.py' -v
PYTHONDONTWRITEBYTECODE=1 POLARS_MAX_THREADS=4 OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=4 \
  venv/bin/python experimental/phase5/validate.py
venv/bin/python experimental/phase5/report.py
POLARS_MAX_THREADS=4 venv/bin/python experimental/phase5/dataset_profile.py
.venv-ml-tools/bin/python experimental/phase5/plot_results.py
```

Requires the unchanged Phase4 artifact/preprocessing/memory maps and manifest hashes recorded here. The validator performs no fit(), threshold search or model selection. Protected artifacts are read-only; perturbed matrices are transient diagnostic copies. Repeated diagnostics overwrite only this phase's reports. Freeze creation preceded all Phase5 work and is recorded separately; changing a source bundle must start a different validation run rather than editing the manifest.

Four tests cover causal capacity/future independence, pre-label/false-candidate delay exclusion, grouped-permutation determinism and population-preserving metrics. An initial report write exposed a NumPy boolean serialization error in attempt coverage; converting that boolean to a native bool fixed reporting only, and the full frozen diagnostic run then completed. No model, labels, thresholds or scoring logic was changed to repair serialization.
