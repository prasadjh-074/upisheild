# HI-Small to LI-Small confirmation drift diagnosis

Status: **read-only retrospective diagnosis; `manual_review_only` remains in effect.**

## Decision

The LI confirmation partition must not be used to select a replacement threshold. Both candidates failed the predeclared high-precision validation policy, so the zero-alert fallback remains correct. The confirmation data is now examined; if model development continues, it can be used as development evidence only and a new unseen source is required for a final claim.

## Dataset shift

HI reference: 1,015,920 rows, 1,083 positives (0.1066%).\
LI confirmation: 1,384,600 rows, 925 positives (0.0668%).\
LI prevalence is 62.67% of the HI reference prevalence.

### Largest numeric shifts

| Feature | PSI | KS statistic | HI median | LI median |
| --- | ---: | ---: | ---: | ---: |
| weekday_utc | 1.4381 | 0.8472 | 3.0000 | 5.0000 |
| Sender_InPeerDegree24h | 0.0747 | 0.1104 | 1.0000 | 1.0000 |
| hour_utc | 0.0711 | 0.1171 | 12.2667 | 13.7833 |
| Sender_OutAmt24h | 0.0620 | 0.0896 | 15179.7656 | 10979.9102 |
| Sender_OutPeerDegree24h | 0.0604 | 0.0830 | 2.0000 | 2.0000 |
| Sender_PassRatio24h | 0.0411 | 0.0767 | 0.0320 | 0.1310 |
| Sender_HoldMins24h | 0.0283 | 0.0560 | 1039.0000 | 917.0000 |
| Sender_InAmt24h | 0.0278 | 0.0697 | 380.5900 | 793.6300 |
| Receiver_InPeerDegree24h | 0.0219 | 0.0399 | 1.0000 | 1.0000 |
| Receiver_InAmt24h | 0.0128 | 0.0418 | 2647.1101 | 2411.8000 |
| log_amount_received | 0.0009 | 0.0114 | 7.1537 | 7.1330 |
| TxAmount | 0.0009 | 0.0114 | 1280.6200 | 1254.9550 |

### Categorical shift and novelty

| Feature | Categorical PSI | JS divergence | LI novelty rate |
| --- | ---: | ---: | ---: |
| To Bank | 28.9207 | 0.6402 | 92.29% |
| From Bank | 24.2676 | 0.5379 | 77.90% |
| Receiving Currency | 0.1197 | 0.0146 | 0.00% |
| Payment Currency | 0.1163 | 0.0142 | 0.00% |
| Payment Format | 0.0078 | 0.0010 | 0.00% |

### Largest category-specific laundering-rate changes

| Feature | Category | HI positive rate | LI positive rate | Delta |
| --- | --- | ---: | ---: | ---: |
| To Bank | 0041215 | 0.0000% | 0.6757% | +0.6757% |
| From Bank | 0018324 | 0.7246% | 0.0000% | -0.7246% |
| Receiving Currency | Saudi Riyal | 0.4191% | 0.0495% | -0.3696% |
| Payment Currency | Saudi Riyal | 0.4243% | 0.0503% | -0.3740% |
| Payment Format | ACH | 0.7524% | 0.3924% | -0.3600% |

## Confirmation ranking and calibration

| Candidate | Confirmation AP | Brier score | 10-bin ECE | Precision at 50 reviews/day |
| --- | ---: | ---: | ---: | ---: |
| numeric_transaction_context | 0.012811 | 0.000664 | 0.000233 | 41.04% |
| ↳ highest score decile | — | mean score 0.2823% | observed 0.4167% | observed/predicted 1.48× |
| currency_payment_benchmark | 0.087876 | 0.000644 | 0.000226 | 47.69% |
| ↳ highest score decile | — | mean score 0.3873% | observed 0.5756% | observed/predicted 1.49× |

### Largest confirmation-model gain importances

- `numeric_transaction_context`: Sender_OutPeerDegree24h (18.3%), Sender_OutAmt24h (14.2%), received_currency_log_amount_minus_train_median (11.4%), weekday_cos (8.6%), self_transfer (7.3%)
- `currency_payment_benchmark`: Payment Format (31.0%), Sender_OutPeerDegree24h (16.3%), payment_currency_log_amount_minus_train_median (8.6%), received_currency_log_amount_minus_train_median (5.9%), Sender_OutAmt24h (5.6%)

AUPRC can improve over the base rate while the release gate fails: ranking highlights some suspicious rows, but the top scored population still contains too many false positives to establish 90% precision with a 90% Wilson lower bound. Calibration plots are diagnostic only; no replacement calibration or threshold was fitted.

## Listed pattern composition

Pattern-file counts describe supplied synthetic laundering attempts; they are not a transaction-to-pattern join for all labels.

| Pattern type | HI rings | HI listed transactions | LI rings | LI listed transactions |
| --- | ---: | ---: | ---: | ---: |
| BIPARTITE | 49 | 263 | 16 | 129 |
| CYCLE | 54 | 287 | 12 | 83 |
| FAN-IN | 40 | 318 | 12 | 73 |
| FAN-OUT | 48 | 342 | 19 | 149 |
| GATHER-SCATTER | 51 | 716 | 12 | 150 |
| RANDOM | 41 | 191 | 15 | 77 |
| SCATTER-GATHER | 44 | 626 | 13 | 182 |
| STACK | 43 | 466 | 18 | 180 |

## Recommendation

Keep the project as a manual-review streaming prototype. Do not integrate these candidates into the live Go scorer or lower the promotion gate. If further research is desired, use LI-Small only as examined development evidence, then evaluate the frozen numeric-only and currency/payment candidates once on a different, later compatible source.

## Artifacts

- `drift_report.json`: complete machine-readable diagnosis.
- `numeric_feature_drift.csv` and `category_share_changes.csv`: underlying drift tables.
- `plots/`: standalone SVG charts for feature shift, category shift, precision-recall, and calibration.
- `hash_ledger.json`: input and protected-artifact hashes.
