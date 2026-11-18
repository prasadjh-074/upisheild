# Measured model cost

| Model | Fit seconds | Fit peak GiB | Worker peak GiB | 1-row p50 ms | 1-row p95 ms | 1-row p99 ms | 1024-row batch p50 ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| logreg_weighted_under100 | 55.23 | 1.877 | 2.481 | 0.0712 | 0.0831 | 0.0995 | 0.140 |
| rf_balanced_under100 | 14.32 | 1.939 | 2.611 | 15.8610 | 15.9853 | 16.0772 | 11.732 |
| xgb_original | 186.86 | 3.378 | 3.378 | 0.1413 | 0.2234 | 0.2342 | 1.519 |
| xgb_weight10 | 180.90 | 3.547 | 3.547 | 0.1375 | 0.2046 | 0.2512 | 1.422 |
| lgb_original | 126.69 | 3.687 | 3.687 | 0.3218 | 0.3359 | 0.3889 | 5.992 |
| lgb_weight10 | 133.41 | 3.528 | 3.528 | 0.1967 | 0.2251 | 0.2889 | 3.738 |
| lgb_under100 | 37.66 | 2.811 | 2.811 | 0.2013 | 0.2256 | 0.2452 | 3.451 |
| logistic_sgd_original | 13.46 | 1.842 | 2.547 | 0.0484 | 0.0620 | 0.0807 | 0.098 |
| logistic_sgd_weighted_original | 51.69 | 1.916 | 2.503 | 0.0456 | 0.0595 | 0.0887 | 0.097 |
| lgb_ablation_basic | 6.67 | 3.745 | 3.759 | 0.2116 | 0.2625 | 0.3312 | 0.407 |
| lgb_ablation_basic_temporal | 69.80 | 4.048 | 4.048 | 0.1973 | 0.2121 | 0.2297 | 3.253 |
| lgb_ablation_basic_graph | 44.40 | 4.195 | 4.195 | 0.1930 | 0.2168 | 0.2648 | 3.373 |
| lgb_ablation_basic_currency | 48.10 | 4.132 | 4.132 | 0.1918 | 0.2144 | 0.2498 | 3.686 |

RSS uses OS resource.getrusage in isolated candidate processes, including resident memory-map pages and preprocessing-loaded arrays. Fit peak is sampled after fitting; worker peak includes validation/evaluation overhead. Latencies cover predict_proba on already-preprocessed arrays: 100 single-row samples and 20 batches after warmup. They exclude feature generation, preprocessing, API and browser, and do not establish a production latency SLA. Preparation peak memory/time are reported separately in the generation manifest.
