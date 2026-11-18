# Frozen baseline PR and capacity analysis

| Split | Budget unit | K | Selected transactions | TP | Precision | Recall | Random/day expected precision | Random/day expected recall |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| train | whole split | 50 | 50 | 46 | 92.0000% | 2.0026% | — | — |
| train | whole split | 100 | 100 | 86 | 86.0000% | 3.7440% | — | — |
| train | whole split | 500 | 500 | 228 | 45.6000% | 9.9260% | — | — |
| train | whole split | 1000 | 1000 | 332 | 33.2000% | 14.4536% | — | — |
| train | per UTC day | 50 | 300 | 151 | 50.3333% | 6.5738% | 0.1120% | 0.0146% |
| train | per UTC day | 100 | 600 | 227 | 37.8333% | 9.8825% | 0.1120% | 0.0292% |
| train | per UTC day | 500 | 3000 | 528 | 17.6000% | 22.9865% | 0.1120% | 0.1462% |
| train | per UTC day | 1000 | 6000 | 726 | 12.1000% | 31.6064% | 0.1120% | 0.2924% |
| validation | whole split | 50 | 50 | 33 | 66.0000% | 3.0471% | — | — |
| validation | whole split | 100 | 100 | 51 | 51.0000% | 4.7091% | — | — |
| validation | whole split | 500 | 500 | 123 | 24.6000% | 11.3573% | — | — |
| validation | whole split | 1000 | 1000 | 188 | 18.8000% | 17.3592% | — | — |
| validation | per UTC day | 50 | 150 | 63 | 42.0000% | 5.8172% | 0.1083% | 0.0150% |
| validation | per UTC day | 100 | 300 | 93 | 31.0000% | 8.5873% | 0.1083% | 0.0300% |
| validation | per UTC day | 500 | 1500 | 238 | 15.8667% | 21.9760% | 0.1083% | 0.1500% |
| validation | per UTC day | 1000 | 3000 | 317 | 10.5667% | 29.2705% | 0.1083% | 0.3000% |
| test | whole split | 50 | 50 | 3 | 6.0000% | 0.1669% | — | — |
| test | whole split | 100 | 100 | 5 | 5.0000% | 0.2782% | — | — |
| test | whole split | 500 | 500 | 34 | 6.8000% | 1.8920% | — | — |
| test | whole split | 1000 | 1000 | 79 | 7.9000% | 4.3962% | — | — |
| test | per UTC day | 50 | 476 | 261 | 54.8319% | 14.5242% | 40.8569% | 10.8224% |
| test | per UTC day | 100 | 826 | 401 | 48.5472% | 22.3150% | 37.7672% | 17.3599% |
| test | per UTC day | 500 | 2608 | 797 | 30.5598% | 44.3517% | 25.1943% | 36.5646% |
| test | per UTC day | 1000 | 4108 | 874 | 21.2756% | 48.6366% | 16.0451% | 36.6797% |

Budgets are transaction alerts, not connected review cases. Daily top-K is retrospective ranking at day close, using the full day of scores; it is not a validated causal live admission policy. The tiny high-prevalence late days make a day quota sample a much more label-dense population than global top-K. These daily figures must not be advertised as a model improvement or satisfaction of the independent confirmation objectives. The JSON also reports expected performance of random selection within each day to separate quota effects from score quality. Full-split ranking ties follow event-time order; daily ties use detection timestamp then source row. These offline rankings use scores only, never labels; their realized performance is descriptive. Historical-test capacities must not choose thresholds. No new validation threshold was selected during the audit. A top-K policy always returning K may select scores below the saved alert threshold, so it is not the deployed alert policy.

Inference measurement: {
  "scope": "single-thread Python LightGBM 1024-row batches; excludes IO/API/browser",
  "batches": 50,
  "batch_p50_ms": 33.171938,
  "batch_p95_ms": 38.0503731,
  "batch_p99_ms": 41.103808579999985,
  "amortized_per_row_p50_ms": 0.032394470703125
}

Batch p99 is not API p99 or single-transaction latency. Amortized batch time is not a single-request timing guarantee. Fifty fixed 1,024-row batches were measured after warmup, single-thread, excluding file IO, HTTP, graph computation and browser rendering.

The figure uses 2,000 curve-index samples per split for display; AP is computed from all scores. Do not estimate exact AP by integrating the displayed line. Historical test is diagnostic only.

![PR curve](baseline_precision_recall.png)
