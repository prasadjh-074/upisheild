# Reproduction

Use the existing isolated Python environments; no package installation or environment modification was performed. Run from the repository root:

```bash
cd /Users/prasadhemadri99/Desktop/upisheild
venv/bin/python experimental/transxioneda/download.py
venv/bin/python experimental/transxioneda/analyze.py
venv/bin/python experimental/transxioneda/checks.py
venv/bin/python experimental/transxioneda/extra_checks.py
PYTHONDONTWRITEBYTECODE=1 venv/bin/python -m unittest discover -s experimental/transxioneda -p 'test_*.py' -v
.venv-ml-tools/bin/python experimental/transxioneda/figures.py
venv/bin/python experimental/transxioneda/build_report.py
venv/bin/python experimental/transxioneda/verify.py
```

The downloader records the first acquisition commit and file hashes. It does not execute publisher code. For a new release, use a separate research output root rather than overwriting the pinned files. Raw files and private logs are ignored. Existing raw inputs, model files, thresholds and reports are not rewritten. Currency-separated native amounts are never pooled.

Analysis runtime:Python3.14.3/Polars2.0.0/NumPy2.5.4/SciPy1.18.1. Plotting uses existing .venv-ml-tools Python3.12.14/Matplotlib3.11.2/Pandas3.1.1/NumPy2.5.4 because plotting packages are absent from the bundled interpreter. No ML library is loaded and no model is trained or scored.
