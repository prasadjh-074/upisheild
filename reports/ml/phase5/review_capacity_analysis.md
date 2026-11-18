# Causal manual-review capacity evaluation

These queues use original historical-test rows in event-time/source order, fixed threshold and first-K admission per UTC day. They never sort by future scores, refill below threshold or use labels to admit candidates. All history still updates regardless of queue admission. Capacities were predefined comparison points and are not operationally approved limits. The unit is candidate transactions, not connected cases or completed analyst decisions.

| Daily cap | Alerts admitted | TP | FP | Precision | Recall | FP / 1000 original transactions |
| --- | --- | --- | --- | --- | --- | --- |
| unlimited | 1356 | 907 | 449 | 66.89% | 50.47% | 0.442119 |
| 50 | 412 | 339 | 73 | 82.28% | 18.86% | 0.071881 |
| 100 | 692 | 536 | 156 | 77.46% | 29.83% | 0.153609 |
| 500 | 1351 | 906 | 445 | 67.06% | 50.42% | 0.438180 |
| 1000 | 1356 | 907 | 449 | 66.89% | 50.47% | 0.442119 |

Daily TP/FP and alert counts appear in `causal_daily_alerts.csv` and `causal_review_queue.json`. Populations remain unrebalanced; partial boundary days and the sparse tail remain included. Do not substitute retrospective daily top-K for this causal queue or infer production throughput from it.

Simulated account detection delay:

| Cap | Incident sender accounts | Correctly flagged | Right-censored | Coverage | Detected-only median s | Detected-only p90 s | Zero-delay accounts |
| --- | --- | --- | --- | --- | --- | --- | --- |
| unlimited | 1089 | 494 | 595 | 45.36% | 0.0 | 0.0 | 479 |
| 50 | 1089 | 167 | 922 | 15.34% | 0.0 | 26832.000000000033 | 148 |
| 100 | 1089 | 281 | 808 | 25.80% | 0.0 | 0.0 | 262 |
| 500 | 1089 | 493 | 596 | 45.27% | 0.0 | 0.0 | 478 |
| 1000 | 1089 | 494 | 595 | 45.36% | 0.0 | 0.0 | 479 |

The incident cohort consists of 1,089 sender accounts whose first-ever laundering-labeled row occurs inside the historical test; prior history was checked across all source labels. Delays start at that first label timestamp and count only an admitted, correctly labeled sender alert at or after onset. Pre-onset flags and false candidates receive no correct-detection credit. Transaction precision/recall still includes every test row; the incident-account cohort applies only to delay analysis.

Zero median/p90 among detected accounts is **not universal instant detection**. Unlimited admission detects 494/1,089 incident accounts and leaves 595 right-censored; most detected accounts flag on the onset transaction. At cap 100, 281 are detected and 808 remain censored. Conditional quantiles conceal these misses unless coverage is shown.

Delay is an optimistic event-time simulation assuming the completed ledger record is immediately available at its stored timestamp. The source lacks actual arrival, settlement-availability and analyst-completion timestamps. Therefore real serving latency, queue waiting time, human review completion and actual time-to-flag are unmeasured. These results cannot support “blocked before transfer” or “caught every mule within seconds” claims. No API, dashboard or financial action was invoked.
