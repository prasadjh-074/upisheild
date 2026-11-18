# Temporal evaluation design

All 5,078,345 rows and 5,177 benchmark labels remain in the evaluation population. Reuse the original contiguous train/validation/test positions and keep timestamp groups intact. The new CLI checks the split manifest for complete coverage, equal-time boundaries and unchanged class counts before writing features. Historical test is already examined diagnostic evidence, not fresh confirmation.

| Population | Rows | Positive labels | Prevalence |
| --- | --- | --- | --- |
| ordinary_20220901_10 | 5077237 | 4522 | 0.08906% |
| sparse_pattern_tail_20220911_18 | 1108 | 655 | 59.11552% |
| split_test | 1015564 | 1797 | 0.17695% |
| split_train | 3046861 | 2297 | 0.07539% |
| split_validation | 1015920 | 1083 | 0.10660% |

The pooled historical test is the headline population. Additionally report its ordinary-period and sparse-tail subpopulations separately with sample counts, prevalence, PR-AUC and operating-point confusion matrices when a future model is trained. Do not drop either segment or select a cutoff to optimize scores. The September 11 UTC scenario boundary is fixed from prior investigation.

`late_pattern_trace.csv` provides exact 11-field raw joins for all 655 tail positives, original source/event positions and supplied attempt IDs/types. Every row maps uniquely. This establishes membership in supplied patterns; it does not establish the original generator horizon or insertion algorithm. Original generator configuration/seed remains unavailable. A normal-activity horizon ending before some attempts is a hypothesis.

Capacity reporting must state its unit: transactions or connected cases, per full split or per UTC day. Whole-day top-K rankings are retrospective day-close triage and cannot justify causal live time-to-flag claims. Sparse, high-prevalence tail days disproportionately affect fixed daily quotas: show segment-specific totals and a random-within-day expectation as context, keep the full population, and do not advertise quota changes as improved model generalization. Any live admission policy must be fixed on validation and evaluated in chronological order without future daily scores.

Do not use existing historical test/late-tail label patterns to choose new features or thresholds. Any future learned preprocessing fits train only; feature/threshold choices use validation only. Fresh independent confirmation requires later labels or a compatible independent dataset. AI reviewer outputs are not labels.
