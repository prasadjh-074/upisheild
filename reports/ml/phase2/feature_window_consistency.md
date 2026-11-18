# Feature-window consistency findings

| Pipeline | Window | Expiration relative to feature extraction | Degree semantics | Model pairing |
| --- | --- | --- | --- | --- |
| Source-order streamer | 604,800s | Ingest/expire current event, then extract | Transfer-edge counts | Root source-order artifact; invalid strict event-time interpretation on unsorted input |
| Event-time v1 | 604,800s | Extract group, then ingestion expires old edges | Transfer-edge counts | `event_time/` model trained on saved v1 rows |
| Event-time v3 | 86,400s | Advance time, extract pre-group, then ingest group | Distinct peer counts | Separate `event_time_v3/` model |
| Replayer ML | Saved feature rows | Reads precomputed feature input | Input schema dependent | Loads event-time v1 model; runtime contract must stay paired with those features |

Classification: **legacy naming + configuration + expiration-timing problem**. It is not solely a 24h label typo. The frozen v1 feature/model scorer is numerically paired: Go casts inputs through float32 as Python training does; parity is verified. A genuine train/inference mismatch is a risk if an event-time model is sent through the source-order feature extractor or corrected v3 rows are fed to v1. This audit did not observe such a swap in the saved v1 baseline; dimensionality alone is insufficient protection against it.

Regression fixture: an inbound 10-unit event at t=100 with a 86,400-second window must be expired at t=86,501. Legacy emits sender inbound amount 10; corrected emits 0. At t=86,500, corrected retains the event, matching `[t-W,t)` semantics. See `window_audit_test.go` and captured test evidence.

The original EDA noted the recorded window mismatch but did not prove expiration correctness. The audit narrows that uncertainty using the real feature walkers. Corrected v3 already exists and must not be advertised as a new correction from this phase.
