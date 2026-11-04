# Locked source-order threshold: untouched test evaluation

## Provenance

- Locked threshold: `0.63427989650476246`, read from `ml/source_order_threshold_policy_report.json`.
- Selection used validation labels only. Validation candidate: 73 candidates, 71 TP, 2 FP, precision 97.2603%, recall 6.6918%, 95% Wilson interval [90.5499%, 99.2454%].
- Model SHA-256: `d0e057fd13acd802d5c1f2dd9f6bb22ae86c9886f992e00e098b6689b7399084`
- Feature SHA-256: `e7468079940e1b1e1b1e14b1bf3a2ee5143d219da6a78fdaa726bd61191d97d0`
- Test source-row positions: `[4062676, 5078345)` (1,015,669 rows); CSV lines 4,062,678–5,078,346 inclusive.

## Locked-threshold test result

- Candidates: 79; TP: 68; FP: 11
- Precision: 86.0759%; recall: 5.4357%; AUPRC: 0.194117
- 95% Wilson precision interval: [76.7627%, 92.0435%]
- Promotion-quality criteria (at least 25 candidates, precision at least 90%, Wilson lower bound at least 90%): **FAIL**

## Historical baseline (deployed threshold)

This is a labelled historical comparison only. It was not used to select or revise the locked threshold.

- Deployed threshold: `0.3778567393053992`; candidates 208; TP 140; FP 68
- Precision 67.3077%; recall 11.1910%; AUPRC 0.194117; Wilson interval [60.6692%, 73.3184%]

This is a single untouched test evaluation. It does not authorize production automation. No alternative thresholds were evaluated or tuned against test labels.
