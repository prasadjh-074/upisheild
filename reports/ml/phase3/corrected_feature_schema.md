# Corrected recorded-ledger schema

Version `phase3-causal-currency-v1`; contract SHA-256 `17686d6d677a25fc694d2d5bfc1342cce4057f028bedceaae43563a8f66add71`. Exact ordered 83 feature names, metadata exclusions, scale and policy appear in `corrected_feature_schema.json`. The CSV has six trace/target columns plus 83 features. The version, ordered names and contract hash are checked by `ValidateContract`; legacy/v3 schemas and reordered fields are rejected in tests. This schema cannot be passed to existing 12-feature models.

Prediction occurs after a ledger transaction is observed. Current paid/received amounts, their currencies and payment format are available at that boundary. **Payment-initiation/pre-settlement scoring is not supported**: it would require excluding unavailable received-side attributes and a separately versioned contract.

Both windows are exact `[t-W,t)` for W=3,600 and 86,400 seconds. Expire before group; all equal-time rows read pre-group state; then ingest the whole group. Stable ordering uses the existing `internal/eventtime.SortTransactions` timestamp/source-row sorter.

Sender monetary features query the current payment currency; receiver monetary features query the current receiving currency. Outgoing updates use Amount Paid/Payment Currency; incoming updates use Amount Received/Receiving Currency. Counts/peer topology may span currencies, while monetary sums, means, pass ratios and amount deviations never do. Raw currency strings are retained, including unseen values; internal enum/ID magnitudes are not features.

Amounts use checked int64 arithmetic at 1,000,000 units per currency unit, preserve six fractional digits exactly in sums/CSV, and fail on overflow, negative/nonfinite values, scientific notation or unsupported nonzero precision. All supplied raw amounts passed. Means, ratios and logs are derived floating-point quantities. No FX conversion or cross-currency value comparison is performed.

| Family | Definition |
| --- | --- |
| Current context | Payment/receiving currency, payment format, log1p paid/received values in their named currencies |
| Counts/velocity | Prior incoming/outgoing event counts per endpoint and window |
| Unique peers | Reference-counted distinct counterparties per endpoint/window, distinct from transaction counts |
| Recency | Time since latest active-window inbound/outbound; missing if no such history |
| Currency money | Prior in/out amount sums and means in the endpoint's query currency |
| Pass-through/count ratios | Out/in money ratio in the same currency, and out/in event-count ratio; missing at zero denominator |
| Missing/history flags | HasPriorIn/Out counts activity; NoInboundInCurrency means zero inbound amount, including zero-value history |
| Fan-in/out | At least three distinct historical peers; descriptive flags, not automatic decisions |
| Pair | Directed prior pair count, recency and history indicator per window |
| Rapid forwarding proxy | Same-currency prior inbound amount >0, latest inbound within 3,600 seconds, current paid amount >0 and <= window inbound amount; not a balance or proven path of funds |
| Amount deviation | log1p(current paid) minus log1p(sender prior outgoing mean in payment currency); missing without that currency's outgoing history |

Legacy monetary inventory: `TxAmount` was a paid native amount without its currency feature; the four sender/receiver InAmt/OutAmt fields pooled nominal amounts, and Sender_PassRatio divided those pooled sums. The repaired monetary families above carry explicit units, use received values for inflows and paid values for outflows, and make zero-denominator ratios missing. Old Rule_Hit and production cycle/chain flow-conservation outputs are not reused because those paths do not carry currency identity. Production detectors are unchanged; new fan flags use peer counts only.

Missing numeric values are empty CSV fields, accompanied by applicable history/zero-denominator flags. Never interpret missing as an extreme duration. Future training must fit any imputation/scaling/category vocabulary on training only. No learned medians, target encodings or normalizers were fitted in this phase.
