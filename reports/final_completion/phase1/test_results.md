# Actual test and integrity results

- Full Go suite: 120 test cases passed; 4 skipped; 0 failed. The skipped cases require live Redis and were not presented as passing integration tests. Raw log:`go_tests.jsonl`.
- Python ML/regression suite: 49 passed; no fitting was invoked. Review-workflow tests were excluded and the pilot was not run. Raw log:`python_tests.txt`.
- Race detector: graph, detectors, batchsim and replayer packages passed. Raw log:`race_tests.txt`.
- Two final complete replays:5,078,345 rows each; identical semantic metrics and all3 flag-file hashes. Both use the final compiled detector version.
- 248 protected artifact/report/review-file hashes match the pre-change snapshot. All4 release files remain manual_review_only and automated_actions_allowed=false. ML weights, thresholds, feature tables, original datasets and unrelated reviewer files were not edited.
- Native RSS/full-process wall time measured for the compiled command, separately from replay-only fields. No Redis/API/browser measurement was performed in this phase.

## Failed and intermediate attempts

The initial full replay failed at source row674491 because a decimal166061714364.73 was compared after two different float-rounding paths. Exact scaled-decimal alignment fixed the check without adding a loose tolerance. Regression tests cover this amount and distinguish a one-cent change. The failed console/resource log and partial outputs remain in `failed_run_float_alignment/`; they are not accepted final results.

A completed intermediate run preceded final zero-amount exclusion and currency-rejection counter hardening. It remains under `intermediate_run_before_edge_hardening/` and is not used as either determinism run. Its stored creation-time output paths were retained unchanged when archived. Two additional pre-reset runs are archived under `pre_zero_reset_run1/` and `pre_zero_reset_run2/`. A new regression exposed a9.765625e-6 residual after the final large/small monetary edges expired; `rounded_expiration_before_fix.txt` preserves the failing test. Zero-count sides now reset their amounts exactly to zero. Final evidence comes only from run1/run2, built after that graph repair. The separately repaired rule replayer defaults to24h and expires before detection; precomputed ML configuration is preserved.

The optional local pypdf module was unavailable; installed Poppler successfully extracted/rendered the actual synopsis. No missing-source assumption or substituted planning PDF was used.

This is engineering verification, not an accuracy promotion: current rule recall and precision remain poor, and the existing independent-data/model limitations are not solved by passing tests.
