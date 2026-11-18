# Regression and existing test evidence

Go test suite: 95 passed tests; skipped integration checks: ['TestRedisBackedRiskAndCompatibleRoutes (0.00s)', 'TestRedisCandidateStorageAndTTLRefresh (0.00s)', 'TestRedisDefaultCandidateTTLIs24Hours (0.00s)', 'TestRedisCandidateExpiresAndLookupClears (0.00s)']. Redis-dependent skips are existing environment requirements, not passed integration results. The eight new regression tests all passed. Full output is in `go_suite_results.txt` and `new_regression_tests.txt`.

| Python suite | Passed tests |
| --- | --- |
| python_cross_generator_suite_results.txt | 6 |
| python_case_segmentation_suite_results.txt | 5 |
| python_temporal_suite_results.txt | 6 |
| python_suite_results.txt | 31 |

Total Python tests: 48; all reported OK. No review pilot or model training was invoked; review-workflow unit tests use synthetic fixtures only.

The CLI also refused an existing output directory as intended; see `overwrite_guard_evidence.txt`.

Covered: 1h/24h expiration, inclusive lower/exclusive upper boundaries, same-time isolation, raw bank/account identity, exact settlement currencies, self/cross-currency transfers, unseen currencies, zero denominators, fixed-point precision/overflow, chronological sorting, schema swapping, deterministic/future/label invariance, duplicate row rejection, split class-count/group guards and independent brute-force historical reference.
