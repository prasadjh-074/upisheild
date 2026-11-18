# UPIShield Phase 5 frozen validation

**Conclusion: independent generalization is not established.** No qualifying untouched compatible dataset/window was evaluated. This phase does not turn the already examined historical test into independent validation.

The selected bundle is frozen at SHA-256 `6f898ce56aee84451e0f0c587a27f6a9d9caa59ea911427cfe84fc1c1f801164`, raw schema `phase3-causal-currency-v1`, 83 raw / 148 encoded inputs, fixed threshold `0.095369530077731079`, original train positions [0,3046861), seed 42. Exact preprocessing, experiment parameters and data hashes are in `frozen_model_manifest.json`. All frozen/protected hashes match after diagnostics, and 200 archived predictions reproduce within 1e-12. No fitting or threshold tuning occurred.

Known-history diagnostics retain Phase4's 66.89% precision / 50.47% recall, but do not establish new-pattern performance. All eight supplied test types appear in training. There are 155 attempt IDs without listed train rows, but same-source reuse and prior analysis prevent an independence claim. Per-pattern output is conditional positive-row recall, not fabricated precision/AP.

Material shortcut risk: all 1,356 test alerts are ACH, so 144 non-ACH positives are missed at the frozen threshold. Conditional ordinary-period format permutation lowers AP from 0.419 to approximately 0.026; historical temporal/graph/currency blocks also matter. Dependence is measured, causal legitimacy is unresolved, and off-manifold perturbations are explicitly diagnostic.

A causal first-100-above-threshold queue admits 692 test candidates: 536 TP / 156 FP, 77.46% precision and 29.83% recall. It correctly flags 281 of 1,089 incident sender accounts; 808 remain censored. Zero median detected-only event delay does not mean universal instant detection. No actual serving or analyst delay was measured.

Recommendation: retain the experimental model as development-only/manual-review-only; require fresh compatible independent labels and subgroup support before a release proposal. All four release-status files remain manual-review-only, with automated actions disabled. No production model/API/dashboard, reviewer labels, pilot or deployment was involved.

Deliverables: [frozen manifest](frozen_model_manifest.json), [independent data](independent_data_assessment.md), [generalization evaluation](generalization_evaluation.md), [shortcut investigation](shortcut_learning_investigation.md), [causal capacity](review_capacity_analysis.md), [limitations](model_limitations.md), [release recommendation](release_recommendation.md), [conclusion JSON](validation_conclusion.json), [verification](verification_evidence.json), [four regression tests](regression_tests.txt).
