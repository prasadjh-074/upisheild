# Event-time v2 experiment

This is a separate 14-feature LightGBM 4.7.0 v4 experiment. Existing source-order, event-time v1, M6, dashboard, alert, review, model, threshold, and release-status artifacts were not modified.

## Frozen artifacts

- Feature rows: 5,078,345; ordered mapping SHA-256: `4a784da1097993ec917d74862113cb3a67f3a147bd757ec3432ed4cc25635606`.
- v2 feature SHA-256: `36ed7d9ffe6ea75086265134794a62dafe5bea900300908dab537323e72a6667`.
- v2 LightGBM v4 model SHA-256: `51c1dc36bbd887033b85679d496d2ca0e96dce33020d06a7b3ca3d9f1d9f5700`.
- LightGBM version: `4.7.0`; best iteration: `884`; the v1 training parameters were reused unchanged.
- Frozen threshold: `1.0`. Validation policy selection failed closed: no candidate met 50 candidates, 90% point precision, and 90% Wilson lower bound. This is an explicit safe fallback, not a qualifying threshold.

## Causal definitions

`sender_inbound_lag_seconds` is the current timestamp minus the sender's most recent strictly earlier inbound timestamp, or `-1` when no such transaction exists.

`sender_forwarded_amount_fraction_1h` is current outgoing amount divided by inbound amount received by the sender in the preceding 3,600 seconds, using strictly earlier transactions only. It is `0` when the denominator is zero and clipped to `[0, 1]`. Equal-timestamp rows use the same pre-group state.

## Results

| Split | v2 candidates | v2 precision (Wilson 95%) | v2 recall | v2 AUPRC | v1 candidates | v1 precision (Wilson 95%) | v1 recall | v1 AUPRC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Validation | 0 | 0.00% ([0.00%, 0.00%]) | 0.00% | 0.113733 | 11 | 90.91% ([62.26%, 98.38%]) | 0.92% | 0.109412 |
| Development | 0 | 0.00% ([0.00%, 0.00%]) | 0.00% | 0.015309 | 55 | 1.82% ([0.32%, 9.61%]) | 0.23% | 0.016030 |
| Confirmation holdout | 0 | 0.00% ([0.00%, 0.00%]) | 0.00% | 0.043960 | 98 | 9.18% ([4.91%, 16.54%]) | 0.66% | 0.044368 |

All v2 candidate counts are zero because the frozen safe fallback is `1.0`; Wilson intervals are therefore `[0, 0]`. The confirmation holdout was evaluated once after feature and threshold freezing and was not used for any selection.

The added features produced a small validation AUPRC increase but no consistent development or confirmation improvement. They did not materially improve early detection under the hardened operating policy.

Go scoring processed all 5,078,345 rows and produced zero v2 alerts at the fallback threshold. The fixed 256-row Go/Python prediction parity fixture passed with maximum absolute error `8.67e-19`, below the `1e-12` tolerance. The release remains `manual_review_only` and automated actions remain disabled.

## Commands

```bash
go run ./cmd/eventtimev2 -mode batch -input HI-Small_Clean.csv -out-dir event_time_v2
venv/bin/python ml/train_event_time_v2_lgbm.py
venv/bin/python ml/finalize_event_time_v2.py
go run ./cmd/eventtimev2 -mode score -out-dir event_time_v2
go test ./...
```

Remaining limitations: this is a globally timestamp-sorted replay with source-row tie-breaking. It does not establish behavior under live late arrivals or strict event-time deployment. The safe threshold fallback gives no operating candidates, so the experiment cannot support automated high-precision decisions. Pattern labels remain transaction-level laundering labels rather than a verified causal pattern taxonomy.
