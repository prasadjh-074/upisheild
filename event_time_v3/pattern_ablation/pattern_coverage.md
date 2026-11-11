# Account-rule one-signal ablation: supplied-pattern coverage

This is a retrospective offline counterfactual. Production rules and release artifacts were not changed.

## Candidate volume and labeled transaction metrics

| Variant | Candidate rows | Positive rows | Precision | Recall | Pattern transactions hit | Pattern recall | Rings with any | Fully covered rings |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| two signal | 555,733 | 786 | 0.141% | 15.18% | 448/3,209 | 13.96% | 158/370 (42.70%) | 20/370 (5.41%) |
| one signal | 2,786,552 | 3,409 | 0.122% | 65.85% | 2,199/3,209 | 68.53% | 310/370 (83.78%) | 85/370 (22.97%) |

## By pattern type

| Pattern | Two-signal transaction recall | One-signal transaction recall | One-signal rings with any | One-signal fully covered |
|---|---:|---:|---:|---:|
| BIPARTITE | 19/263 (7.22%) | 109/263 (41.44%) | 34/49 | 9/49 |
| CYCLE | 37/287 (12.89%) | 146/287 (50.87%) | 44/54 | 11/54 |
| FAN-IN | 26/318 (8.18%) | 240/318 (75.47%) | 35/40 | 8/40 |
| FAN-OUT | 99/342 (28.95%) | 297/342 (86.84%) | 44/48 | 18/48 |
| GATHER-SCATTER | 146/716 (20.39%) | 580/716 (81.01%) | 48/51 | 12/51 |
| RANDOM | 17/191 (8.90%) | 87/191 (45.55%) | 30/41 | 11/41 |
| SCATTER-GATHER | 59/626 (9.42%) | 526/626 (84.03%) | 40/44 | 6/44 |
| STACK | 45/466 (9.66%) | 214/466 (45.92%) | 35/43 | 10/43 |

## Interpretation

The relaxed one-signal variant raises pattern transaction recall substantially but flags more than half of all transactions and has very low labeled precision. It is not a viable alert policy as-is. The two-signal comparator counts account-rule candidates only, so its row totals differ from the production M6 stream, which also includes temporal detector candidates and can record separate endpoint candidates.

- The one-signal candidate volume is a counterfactual and is not a recommended production policy.
- This ablation contains account rules only; it excludes temporal cycle/chain detector candidates.
- Pattern coverage is conditional on the 3,209 rows listed in HI-Small_Patterns.txt.
- Results are retrospective and do not establish prospective precision or performance.

Exact joins and input/output hashes are recorded in `pattern_coverage.json`.
