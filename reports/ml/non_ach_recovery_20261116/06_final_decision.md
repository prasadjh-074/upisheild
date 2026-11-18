# Final decision: REJECT

Reject the tested targeted nonACH routing/models and slot reservations for advancement. Keep the existing frozen manual-review baseline. No live integration, threshold replacement, model promotion or automatic financial action is authorized or performed.

## Evidence

- The main limitation is poor ranking and temporal transfer at low prevalence. Global thresholds suppress candidates, but lowering them produces excessive false alarms.
- Two new models were trained using the existing verified features. The unweighted pooled model improved nonACH validation AP to 0.002697, but historical AP was 0.001417; the weighted model yielded 0.001655/0.001499. No extra fitting followed these results.
- None of the existing or new controls captured a nonACH true positive within 10 or 25 reserved daily slots. Every reservation lost ACH detections and increased total false positives.
- For Cheque/Card specifically, unconstrained historical A recovers48/71 and11/38 at32364 and9687 FP; B recovers28/71 and11/38 at14988 and9360 FP. This is not useful detection at the required workload.
- All 116 validation Cheque/Card positives have older inbound history outside24h. The history computation and existing cached flags agree across 4,062,781 rows. The observed disappearance of recent inbound signals is explained by history aging; the true laundering roles and scenario-generation cause remain unknown.
- Validation positive sender accounts overlap earlier positive senders:56/59 Cheque rows and57/57 Card rows. These counts are transactions belonging to previously positive senders, not independent account counts. Even these cohorts do not establish unseen-account/scenario generalization.

## Provenance correction

The original mapping contains 3,208 ACH and 1 Bitcoin structured-pattern transaction; all 3,209 source joins are unique and labels positive. The Bitcoin STACK record is source 3,742,893 / event 4,549,492. Direct raw CSV verification confirms Bitcoin, positive label and matching timestamp. 693/694 nonACH positives lack supplied pattern membership. Earlier all-ACH reports and the initial immutable pre-fit shift narrative were inaccurate on that categorical point. This task preserves historical files and publishes the correction. No training parameters, model inputs, thresholds or choices changed because of the correction.

## Remaining evidence required

Obtain compatible independently labeled nonACH scenarios and legitimate lookalikes with stable account roles, exact label provenance, and sufficiently long preceding history. Prioritize Cheque/Card and multiple unrelated accounts/scenarios. Longer-duration behavioral inputs could be studied only in a separately frozen causal feature experiment; this result does not establish that enlarging the graph window solves detection. Preserve24h synopsis semantics and assess memory/serving parity before any later engineering work.

## Verification

- 1069 protected files unchanged, including frozen models, thresholds, academic submission and review-workflow files.
- 69 Python tests passed:10 focused,59 existing regressions.24 independently verified admission masks; daily100-alert limits and label-free admission checked.
- Two new private model weight hashes verified;256-sample saved-weight reload checks have zero maximum error. All four release-status files remain manual_review_only, automated actions false.
- No Go/API/dashboard code changed. This task does not claim a new live-stack or production benchmark. No review pilot, reviewer-derived labels, deleted dataset download, push, merge or deployment.
- Git branch: `experiment/non-ach-recovery-20261116`; existing HEAD: `9db03188d86cbde2222172254ebded2060736443`. Study files are saved locally and uncommitted; no new commit created.

Completed 17 November 2026 (Asia/Kolkata); study directory retains the requested20261116 identifier. See reproduction_commands.md and verification_evidence.json.

