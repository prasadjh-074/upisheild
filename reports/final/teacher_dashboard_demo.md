# UPIShield Live Dashboard Demonstration

## Purpose

This demonstration shows how an event-time model candidate reaches the UPIShield review dashboard. The sample is historical data replayed through a local API; it is not a live bank transaction. Every result remains **manual review only**. The system does not automatically approve, reject, or block transactions.

## Example candidate

This row comes from the saved event-time model output in `event_time/ml_alerts.csv`. Its score and source-row position are copied from the recorded model result, not invented for the demonstration.

| Field | Example value |
| --- | --- |
| Candidate ID in the local demo feed | `4` |
| Source row position | `527954` |
| Event time | `2022-09-03 16:24:00 UTC` |
| Account / sender | `297997` |
| Receiver | `257859` |
| Amount | `71,981.58` source units |
| Model score | `0.9264` |
| Reason codes | `ML_HIGH_IN_DEGREE`, `ML_HIGH_OUT_DEGREE` |
| Decision | `manual_review_candidate` |
| Release status | `manual_review_only` |

The source-row field links the candidate back to its input transaction. The score is the model's recorded output for that row. A high score is a ranking signal; it does not establish that the transaction is fraudulent.

## What to show

1. Open the local dashboard at `http://127.0.0.1:18080/`.
2. Point out the source row and model score on the candidate card.
3. Point out the reason codes as behavioral signals used to explain why the candidate was surfaced.
4. Point out the **Manual review only** banner and card status. Automated actions are disabled.
5. Explain that the browser receives new candidates over Server-Sent Events (SSE), while the API stores recent candidates in Redis with a time-to-live.

## Optional: demonstrate a new SSE event

Open the dashboard first. In one terminal, leave the SSE stream open:

```bash
curl --no-buffer --silent --show-error \
  http://127.0.0.1:18080/events
```

In a second terminal, submit another historical model-scored row from `event_time/ml_alerts.csv`:

```bash
curl -i -X POST http://127.0.0.1:18080/api/flags \
  -H 'Content-Type: application/json' \
  -d '{
    "source_row_position": 527955,
    "event_timestamp": 1662226080,
    "detection_timestamp": 1662226080,
    "flag_availability_timestamp": 1662226080,
    "account_id": "334934",
    "from_id": "334934",
    "to_id": "257859",
    "amount": 66492.84,
    "model_score": 0.8207005587464453,
    "reason_codes": ["ML_HIGH_IN_DEGREE", "ML_HIGH_OUT_DEGREE"],
    "release_status": "manual_review_only"
  }'
```

Expected behavior: the API returns `202 Accepted`, the SSE terminal prints one `flag` event, and the dashboard adds a card with source row `527955`, model score `0.8207`, and **Manual review only**. The transaction timestamp is historical even though its delivery through the local API/SSE is live. Press `Ctrl-C` in the SSE terminal to close the stream after the event arrives.

## Be clear about the model's limits

This example demonstrates the scoring-to-review workflow, not predictive accuracy. The event-time model failed its promotion gate: its held-out test precision at the saved threshold was **6.54%**. Its release remains `manual_review_only`, and automated actions remain disabled. Do not describe the example as a confirmed fraud case or treat it as a new training label.

## Evidence

- Verification report: `reports/verification_20261103.md`
- Live dashboard/API evidence: `reports/evidence/live_dashboard_verification_20261111.json`
- Captured SSE output: `reports/live_sse_stream_20261111.txt`
- Saved model alert rows: `event_time/ml_alerts.csv`
