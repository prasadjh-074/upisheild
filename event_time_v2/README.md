# Event-time v2 experiment

This isolated 14-feature LightGBM 4.7.0 v4 experiment leaves source-order and event-time v1 artifacts unchanged.

`sender_inbound_lag_seconds` is the current timestamp minus the latest strictly earlier inbound timestamp for the sender; it is `-1` with no prior inbound. `sender_forwarded_amount_fraction_1h` is current amount divided by strictly earlier inbound amount in the preceding 3600 seconds; it is `0` with no prior amount and clipped to `[0,1]`. Equal-timestamp rows use pre-group state and are applied afterward.

Commands: `go run ./cmd/eventtimev2 -mode batch -input HI-Small_Clean.csv -out-dir event_time_v2`; `venv/bin/python ml/train_event_time_v2_lgbm.py`; `venv/bin/python ml/finalize_event_time_v2.py`; `go run ./cmd/eventtimev2 -mode score -out-dir event_time_v2`.

Threshold policy uses validation labels only: at least 50 candidates, 90% point precision, and Wilson lower bound at least 90%. This run used the explicit fallback 1.0 because no threshold qualified. Development and confirmation holdout labels were not used for selection. Release remains `manual_review_only`.
