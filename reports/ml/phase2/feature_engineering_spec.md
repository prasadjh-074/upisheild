# Isolated causal feature contract — proposed, not implemented

Status: blocked by Phase A integrity findings. No feature dataset generated. Existing v3 already fixes expiration timing/window/peer counts; reuse its verified ordering implementation rather than rebuilding it. The remaining currency and model-contract requirements below need a new explicit schema before optimization.

Prediction boundary: scoring a completed observed ledger transaction. Current amount/payment format/payment currency are usable only if present at that boundary. Amount received and receiving currency must be omitted for initiation-time scoring unless availability is established. Account identity is `(bank, account)`; exclude its arbitrary numeric magnitude from predictors. The raw source file provides the currency attributes discarded by the cleaned representation. No FX rates are available.

All historical windows are `[t-W,t)`, lower boundary included, current timestamp excluded. Expire old state before deriving the whole timestamp group; ingest the group only after every row is emitted. Order ties by original source row. Dataset labels, review results, model scores, IDs and split positions cannot affect historical state or feature values.

| Feature family | Exact definition | Windows / missing policy |
| --- | --- | --- |
| Sender/receiver velocity | Prior outgoing/incoming transaction count for each endpoint | 1h = 3,600s; 24h = 86,400s; 7d = 604,800s; zero without history |
| Money totals and means | Sender outgoing paid amount keyed by payment currency; receiver incoming received amount keyed by receiving currency | 1h/24h/7d, separate per currency; no cross-currency addition |
| Activity recency | Seconds since latest strictly earlier incoming/outgoing activity | 24h and 7d active histories; missing boolean plus value 0 without history |
| Unique counterparties | Distinct bank/account counterparties, with edge reference counts | 1h/24h/7d; distinguish transaction counts from peer counts |
| Pair repetition | Prior directed pair transaction count; time since latest strictly earlier pair event | 1h/24h/7d; current group excluded |
| Incoming/outgoing count ratio | Prior outgoing count / incoming count, plus zero-denominator indicator | 1h/24h; missing ratio when denominator is zero, never near-zero division |
| Monetary pass-through | Prior outflow / inflow in the same currency only | 1h/24h; missing/zero-inflow indicator; do not treat inbound funds as spendable balance |
| Amount deviation | `log1p(current paid amount)` minus training median log amount for that payment currency | Training fit only; unknown-currency indicator; fallback to unnormalized log amount; no fitted global FX equivalent |
| Payment format | Categorical value available on current event | Training-only vocabulary, unknown bucket; no full-data target encoding |
| Topological indicators | Historical fan-in/fan-out, reciprocity, bounded temporal chain/cycle | 24h; caps recorded; topology may span currencies, monetary conservation must be currency compatible |

Required validation before data generation: chronological sorting and source-row determinism; equal-time isolation; append-future noninterference; exact boundary inclusion/exclusion; reproducible outputs; USD/EUR separation on a shared account; cross-currency transfers update outgoing/incoming units correctly; held-out changes cannot affect training preprocessing; unknown categories and zero-inbound cases. Current audit fixtures cover ordering, isolation, determinism, future noninterference and window boundaries on the existing graph. **Currency separation is not implemented or passed**; it is an explicit remaining gate.

Use fixed existing timestamp-group split ranges from `event_time/split_manifest.json`; keep all rows. Cold-start events, difficult scenarios and the sparse late tail stay in the evaluation population. Any future warm-up policy must be declared before evaluation and cannot silently exclude rows.
