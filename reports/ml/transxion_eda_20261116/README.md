# TransXion research EDA

Start with [UPIShield_TransXion_EDA_Report.md](UPIShield_TransXion_EDA_Report.md). It contains actual measured findings, ten priorities, figures and modeling limitations.

- raw/: pinned author files and licenses, ignored by Git; transaction 245159741 bytes. Never overwrite or commit these files.
- summary.json and tables/: measured aggregates; no model scores.
- download_manifest.json: provenance, commit, hashes and licensing caveat.
- schema_compatibility.json: contract/OOV checks; no raw adapter or model change.
- shortcut_diagnostics.json and focused_artifact_diagnostics.json: generator-signature warnings.
- verification_checks.json, protected_hashes_after.json and test_results.txt: verification evidence.
- eda_figures/:10 standalone scientific PNGs. Chart units and populations are stated.

This is development EDA, not untouched external validation. All model releases remain manual-review-only. No training, scoring, review pilot, deployment, commit or push is performed in this task.

Dataset availability: the three downloaded raw CSV files were deleted at the user’s request. The EDA report, charts and provenance records are retained as historical analysis. Reproduction would require a new explicit download. See dataset_deletion_record.json.
