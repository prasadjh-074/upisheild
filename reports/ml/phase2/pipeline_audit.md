# Phase 2 pipeline audit

Branch: `experiment/ml-phase2-audit-20261111`. Audit gate: **closed; new model optimization stopped** under the requested integrity stop condition. Zero new models trained; no new feature dataset generated.

## Verified findings

1. **Legacy expiration defect reproduced.** V1 derives timestamp-group features before expiration advances; after an idle gap, past events outside the configured window can still contribute. The real Go fixture emits 10 legacy inbound units versus 0 in corrected v3. This is stale historical state, not future-event leakage.
2. **Window and degree names are misleading.** V1 uses 604,800 seconds despite `24h` names. Its degree columns count active transfer edges, including repeat peers. V3 already uses 86,400 seconds, distinct peers and pre-group expiration. This correction predates this audit.
3. **Currency context is lost in graph sums.** The cleaned file drops currency fields; `CompactTx` stores one amount with no unit. Raw fields include paid/received amounts, payment/receiving currencies, and format. Development data contains **8,474 account nodes using multiple currencies out of 513,896 observed nodes**. Existing monetary sums/ratios cannot be interpreted as conserved common-currency funds. No FX rates were invented.
4. **No observed mismatch in the frozen artifact scorer.** Saved v1 CSV ordering, manifest, model and float32 conversion remain paired, and Go/Python parity passes. The source-order live streamer is a different post-ingest pipeline; swapping v1/v3/root models across these paths without an explicit schema contract would be unsafe. The model stores `Column_i` names, so the hashed manifest is the feature-order authority.
5. **Temporal ordering/isolation checks passed.** All 5,078,345 mapped rows are ordered deterministically, source positions are a permutation, labels/timestamps align, and split groups stay intact. Existing tests and new audit fixtures cover equal-time isolation, future noninterference, determinism and inclusive lower window boundaries. No future-feature leakage was demonstrated.
6. **Late label regime confirmed descriptively.** Sep 11–18 contains 655 positives in 1,108 rows. 655 supplied pattern records joined exactly to late raw transactions. Pattern annotations exist; original generator configuration was not located. A scenario/horizon explanation remains a hypothesis.
7. **Frozen baseline reproduced.** Saved validation/test precision, recall, candidate and TP counts agree with the manifest. This reproduces scoring, not stochastic retraining. No historical-test information selected a new threshold or feature.

## Measured baseline

| Split | Rows | Positives | Prevalence | Alerts | TP | FP | FN | Precision | Recall | F1 | AP | ROC-AUC | FP / 1000 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| train | 3046861 | 2297 | 0.0754% | 23 | 23 | 0 | 2274 | 100.0000% | 1.0013% | 1.9828% | 0.149659 | 0.962173 | 0.000000 |
| validation | 1015920 | 1083 | 0.1066% | 11 | 10 | 1 | 1073 | 90.9091% | 0.9234% | 1.8282% | 0.109412 | 0.925529 | 0.000984 |
| test | 1015564 | 1797 | 0.1769% | 153 | 10 | 143 | 1787 | 6.5359% | 0.5565% | 1.0256% | 0.032730 | 0.902398 | 0.140808 |

## Acceptance and release

The existing test operating point fails the 20% precision/recall/F1 objectives; no claim is made about whether a corrected future model can attain them. Test remains historical diagnostic evidence. Validation's original threshold rested on 11 candidates and does not satisfy the later hardened minimum-50/Wilson policy. No threshold was changed.

All four release documents remain `manual_review_only` with automated actions false (see `release_checks.json`, including v2). AI review files were not read as labels. Production application and training scripts were only inspected. The hash ledger confirms **22 inputs/code/artifacts unchanged** before/after this audit.

## Deliverables and phase status

- Phase A: completed with reproducible evidence in `audit_evidence.json` and `temporal_test_evidence.txt`.
- Feature-window findings: `feature_window_consistency.md`.
- Temporal audit: `temporal_leakage_audit.md`.
- Dataset shift: `dataset_shift_investigation.md`.
- Phase B: contract specified in `feature_engineering_spec.md`; implementation and currency tests deferred by the integrity gate.
- Phase C: frozen baseline reproduced; fresh LR/RF/XGBoost/LightGBM comparisons deferred, explicitly listed in `baseline_comparison.md`.
- Phase D: baseline metrics/capacities/latency and PR figure in `precision_recall_analysis.md`; no new operating policy deployed.
- Phase E: goals preserved, not guaranteed or relaxed.
- Phase F: `experiment_configurations.json`, `feature_ablation_results.md`, `recommendations.md` and this report document completed/deferred work honestly.

Reproduce with the existing Python environments: `venv/bin/python reports/ml/phase2/reproduce_audit.py`; `.venv-ml-tools/bin/python reports/ml/phase2/build_reports.py`; `go test -count=1 -v ./reports/ml/phase2 ./internal/eventtime ./cmd/eventtime`. Neither Python command calls model fitting. Original EDA/source data are preserved. New reports may be regenerated only inside this phase2 directory.
