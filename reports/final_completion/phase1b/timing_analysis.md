# Three distinct timing measurements

1. **Relevant activity to flag:** account-first-observed activity and first-labeled account activity are both reported in JSON. The former is not laundering onset and is left-censored by the dataset. First-labeled timing credits only detections at/after onset; a delayed pre-onset batch candidate cannot be credited retroactively. Medians/p90 are nearest-rank, conditional on detected accounts, with censored counts.
2. **Observable supplied-pattern completion to flag:** completion is the last timestamp of each exact-joined supplied attempt. This external evaluation timestamp is not renamed to the rule's trigger time. We seek the first account-associated flag detected at/after completion; earlier associated flags are recorded separately. Association is not proof of exact motif attribution or case guilt. Missing pattern membership limits coverage. Trigger-time zero by definition is never advertised as an independently measured discovery improvement.
3. **Processing delay:** actual monotonic detector-call-entry→candidate-object-construction duration from separate instrumented Go replays. It includes projection/snapshot/DFS/predicate/cooldown/explanation, and excludes pre-group expiration, graph insertion, input/output, store/API/browser and analyst delay. It is neither laundering-onset TTF nor a full production-path SLA. Different profiles produce different candidate populations, so percentiles are not a controlled matched-event speed comparison.

All ledger detection/event timestamps stay unchanged. Daily/weekly availability is the same next fixed UTC boundary as Phase1. Undetected accounts/attempts remain censored, not assigned fabricated delays. The first labeled timing baseline reproduces Phase1 exactly.

| Profile | Mode | Detected accounts | Censored accounts | TTF median(s) | TTF p90(s) |
|---|---|---|---|---|---|
| baseline | streaming | 176 | 6181 | 41700.0 | 381300.0 |
| baseline | daily_batch | 176 | 6181 | 96480.0 | 427320.0 |
| baseline | weekly_batch | 176 | 6181 | 345540.0 | 714300.0 |
| coverage | streaming | 1464 | 4893 | 36360.0 | 254700.0 |
| coverage | daily_batch | 1464 | 4893 | 80880.0 | 299220.0 |
| coverage | weekly_batch | 1464 | 4893 | 341640.0 | 674100.0 |
| workload | streaming | 56 | 6301 | 31800.0 | 381300.0 |
| workload | daily_batch | 56 | 6301 | 102660.0 | 465240.0 |
| workload | weekly_batch | 56 | 6301 | 344880.0 | 729960.0 |

## Listed-pattern completion

| Profile | Mode | Eligible listed attempts | Post-completion associated flags | Censored attempts | Completion delay median(s) | p90(s) |
|---|---|---|---|---|---|---|
| baseline | streaming | 370 | 97 | 273 | 56040.0 | 234420.0 |
| baseline | daily_batch | 370 | 97 | 273 | 107580.0 | 287040.0 |
| baseline | weekly_batch | 370 | 97 | 273 | 413820.0 | 635400.0 |
| coverage | streaming | 370 | 230 | 140 | 21390.0 | 172200.0 |
| coverage | daily_batch | 370 | 230 | 140 | 71310.0 | 201420.0 |
| coverage | weekly_batch | 370 | 230 | 140 | 374670.0 | 634140.0 |
| workload | streaming | 370 | 20 | 350 | 152340.0 | 383100.0 |
| workload | daily_batch | 370 | 20 | 350 | 209160.0 | 460740.0 |
| workload | weekly_batch | 370 | 20 | 350 | 544830.0 | 673620.0 |

## Measured processing

| Profile | Candidate samples | p50(ms) | p95(ms) | p99(ms) |
|---|---|---|---|---|
| baseline | 178749 | 0.012666 | 0.027959 | 0.068667 |
| coverage | 229085 | 0.004083 | 0.0075 | 0.014209 |
| workload | 2712 | 0.024416 | 0.062291 | 0.198792 |

## Paired account timing

```json
[
  {
    "population": "historical_test",
    "method": "coverage",
    "shared_detected_accounts": 19,
    "newly_detected_accounts": 246,
    "lost_detected_accounts": 7,
    "median_paired_optimized_minus_baseline_seconds": 0.0,
    "p90_paired_difference_seconds": 68232.0
  },
  {
    "population": "all",
    "method": "coverage",
    "shared_detected_accounts": 167,
    "newly_detected_accounts": 1297,
    "lost_detected_accounts": 9,
    "median_paired_optimized_minus_baseline_seconds": -3360.0,
    "p90_paired_difference_seconds": 73680.00000000001
  },
  {
    "population": "historical_test",
    "method": "workload",
    "shared_detected_accounts": 7,
    "newly_detected_accounts": 0,
    "lost_detected_accounts": 19,
    "median_paired_optimized_minus_baseline_seconds": 0.0,
    "p90_paired_difference_seconds": 7776.000000000007
  },
  {
    "population": "all",
    "method": "workload",
    "shared_detected_accounts": 56,
    "newly_detected_accounts": 0,
    "lost_detected_accounts": 120,
    "median_paired_optimized_minus_baseline_seconds": 0.0,
    "p90_paired_difference_seconds": 36960.0
  }
]
```

Do not compare conditional medians as though the detected cohorts were identical. Paired differences above use shared detected accounts and report newly detected/lost accounts separately. Full per-population and attempt details are in `timing_analysis.json`.
