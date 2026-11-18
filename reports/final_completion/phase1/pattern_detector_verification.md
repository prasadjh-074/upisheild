# Pattern detector verification

The implementation reuses `SlidingGraph`, `ProjectAccountNode`, the established two-signal rule policy, and bounded temporal DFS. The adapter adds sparse currency-local account IDs, a six-hour fan-in view, recorded debit/credit amounts and explicit incomplete-side edges for FX. Legacy zero-valued optional fields retain old single-amount graph behavior. Rule-state sums use floating-point arithmetic from the existing graph; empty-side totals are explicitly reset to zero after expiration. Exact monetary exposure is computed separately with scaled arbitrary-precision integers. Threshold-adjacent floating-point effects remain a numerical limitation, not financial accounting precision. Existing frozen prediction parity tests pass; no feature exporter, training script, model, threshold, API or dashboard was edited.

| Detector | Verified semantics | Positive/negative/boundary evidence |
|---|---|---|
| Fan-in | ≥3 different senders in[t−6h,t), plus projected current row; reference counts remove a peer only after its last edge expires | `TestCurrencyDistinctPeersNotTransferCounts`, `TestCurrencySixHourBoundaryAnd24HourExpiration`, synopsis fixture |
| Fan-out | ≥3 different receivers in24h plus projected current row | distinct-peer negative and synopsis positive tests |
| Pass-through | currency-local out/in in[0.80,1.20], minimum incoming5000 native units | synopsis96%, low ratio/minimum negative, separate-currency/recorded-credit tests |
| Short hold | strictly prior credit within≤3600s; annotation on a gated candidate, not a financial action | exact3600/3601s boundary, HOLD45M synopsis |
| Chains | maximal3–5 hop same-currency paths, strictly increasing time, within24h | every supported hop count positive, six-hop truncation negative, wrong-flow/zero/FX/same-time negatives |
| Cycles | 2–5 hops, increasing timestamps,24h, returning to source | each supported hop positive, equal-time negative, cutoff inclusion/exclusion and currency-negative cases |
| Explanations | sorted unique codes; currency fields identify amount units separately from account-state currency | synopsis/CSV/schema tests; identical complete flag outputs |

Path extension allows max(0.01,2% of larger recorded amount) difference at the intermediate account. Cross-currency bridges are excluded from paths even though debit/credit state updates are retained; no FX relation is inferred. Self-transfers do not enter this detector state. The bounded search can miss paths behind branch/work caps. Matching a path is not proof of laundering.

The six-transfer example remains a positive deterministic test:60,000in,57,500out, PASSTHRU96%, HOLD45M, candidate on the last19,500 transfer and90-minute account TTF. Existing exact legacy reason-string tests remain intact; the new mode adds FANIN_3_6H and SHORT_HOLD_LE_60M.

## Known supplied-pattern coverage (development evidence only)

All3,209 supplied rows rejoin uniquely through all11 raw fields. They cover only part of5,177 positive labels. All supplied patterns are ACH. Per-type precision/AP is unavailable because the annotation contains positives only, without a type-assigned negative population. All modes have identical selection coverage; availability differs.

| Type | Listed positive rows | Detected rows | Conditional recall | Attempts | Any listed row detected | All listed rows detected |
|---|---|---|---|---|---|---|
| BIPARTITE | 263 | 5 | 1.90% | 49 | 5 | 2 |
| CYCLE | 287 | 11 | 3.83% | 54 | 7 | 0 |
| FAN-IN | 318 | 6 | 1.89% | 40 | 4 | 0 |
| FAN-OUT | 342 | 7 | 2.05% | 48 | 5 | 1 |
| GATHER-SCATTER | 716 | 10 | 1.40% | 51 | 8 | 0 |
| RANDOM | 191 | 5 | 2.62% | 41 | 4 | 1 |
| SCATTER-GATHER | 626 | 10 | 1.60% | 44 | 6 | 0 |
| STACK | 466 | 12 | 2.58% | 43 | 8 | 0 |

No unseen-pattern or independent real-world generalization is claimed. Random/bipartite/stack template classifiers were not added: the synopsis requires their recall to be reported, not a fabricated detector for every generator type. `pattern_coverage.json` retains exact counts.

Temporal work counters:

```json
{
  "searches_performed": 8969884,
  "edges_examined": 19330918,
  "branching_limit_hits": 280568,
  "work_budget_exhaustions": 0,
  "paths_rejected_by_timestamp": 117628,
  "paths_rejected_by_amount_conservation": 19081094,
  "paths_rejected_by_incomplete_currency_side": 0
}
```

Maximum examined edges per transaction: 348 against4096. Branch-cap hits remain a documented recall limitation.
