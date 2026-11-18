# Final Completion — Phase1

**Core detector and three-mode comparison verified; whole-project completion is not claimed.**

| Mode | Candidate records | Transaction precision | Transaction recall | TTF median / p90(s) |
|---|---|---|---|---|
| streaming | 178749 | 0.1482% | 5.0995% | 41700 / 381300 |
| daily_batch | 178749 | 0.1482% | 5.0995% | 96480 / 427320 |
| weekly_batch | 178749 | 0.1482% | 5.0995% | 345540 / 714300 |

248 protected hashes unchanged;4 releases manual_review_only; no retraining, deployment or push.

- [requirements_audit.md](requirements_audit.md)
- [pattern_detector_verification.md](pattern_detector_verification.md)
- [streaming_vs_batch.md](streaming_vs_batch.md)
- [test_results.md](test_results.md)
- [reproduction_commands.md](reproduction_commands.md)
- [remaining_gaps_phase2.md](remaining_gaps_phase2.md)
- [verification_evidence.json](verification_evidence.json)

Use run1/run2 for final evidence only. Failed/intermediate attempts are preserved and identified. Exposure is a per-currency simulation proxy, not proven loss.
