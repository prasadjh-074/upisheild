# Event-time label-timing and observability audit

This is a read-only audit. The account is the labelled transaction sender (`FromID`), matching the existing sender graph features and ML score. It uses the existing ordered mapping and aligned event-time features.

- Rows: 5078345; labelled transactions: 5177; first-labelled sender accounts: 3376.
- Source SHA-256: `6b1a5d229a353bfeb0303a684c9688322052e4c2111cf1aa95c12af774e090cc`
- Ordered mapping SHA-256: `4a784da1097993ec917d74862113cb3a67f3a147bd757ec3432ed4cc25635606`
- Feature SHA-256: `a12733c1ec86d8cc7adb20e843e1ecc88ab9970fb3f8272e1b54b7739d73bc36`
- Ordering: event_time ordered mapping: Timestamp ascending, then original zero-based SourceRowPosition ascending
- Same-timestamp policy: derive every row in a timestamp group from graph/history state before the group, then apply all group transactions

## Coverage before the first labelled event

- `no_prior_account_activity`: 116 (3.44%)
- `no_prior_inbound_activity`: 862 (25.53%)
- `fewer_than_two_prior_transactions`: 470 (13.92%)
- `no_observable_detector_signal`: 2788 (82.58%)
- `rule_signal`: 586 (17.36%)
- `fan_in_signal`: 537 (15.91%)
- `fan_out_signal`: 417 (12.35%)
- `pass_through_signal`: 275 (8.15%)
- `temporal_signal`: 3 (0.09%)

Legitimate sender transactions: 5073168. No prior activity: 8.60%; no prior inbound: 24.20%; fewer than two prior transactions: 13.89%; no existing rule signal: 63.06%.

The detector-signal comparison for legitimate rows is exact for the existing fan-in/fan-out/pass-through rule state. Bounded cycle/chain traversal was run for labelled rows; it was not run over every legitimate row, so no full legitimate temporal-pattern rate is claimed.

## Interpretation

These results describe the coverage limit of history-dependent detection: the fraction of labelled events for which prior observable behaviour existed. They are not a mathematical accuracy ceiling. Prior activity existed before 96.56% of first labelled events, prior inbound activity before 74.47%, and at least two prior transactions before 86.08%. However, 82.58% had no existing detector signal in the pre-event state; only 17.36% had an existing fan-in/fan-out/pass-through rule signal and 0.09% completed a bounded cycle or chain.

The system therefore cannot reasonably flag most events before their first labelled laundering transaction using the current history-dependent signals, even though it can inspect prior history for most accounts. The data supports account-risk assessment after several transactions, but not a claim that current rules or classifier work will cover most first labelled events. Recommendation: freeze classifier development for now and present UPIShield as a streaming manual-review prototype. Any future classifier work should first establish a separately labelled, causally timed evaluation window and a policy for events that are the account's first observable activity.

The supplied pattern records now join one-to-one to the raw source rows by exact equality on all 11 transaction columns. The final-detector retrospective pattern overlap is documented in `event_time/pattern_evaluation/pattern_recall.md`. It covers only the 3,209 transactions explicitly listed in the pattern file, not every labelled transaction, and is not a prospective performance guarantee.

## Limitations

- Account attribution is sender-only; receiver-side first-labelled histories are not included.
- Prior history counts are lifetime source-order history before the event; detector signals use the existing seven-day graph window.
- Cycle/chain results use the existing bounded detector caps. Legitimate temporal-pattern comparison is not full-population.
- Label timing is an observational property of this dataset and does not prove label noise or establish a production accuracy ceiling.
