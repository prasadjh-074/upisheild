# Independent LI-Small confirmation experiment

Status: **complete; research-only; manual review only**.

Input SHA-256: `f7a9940339c78b5d1476071505b5867c0f5319640b9c4279d13f531bf965319d`. The confirmation partition was scored exactly once after train-only preprocessing and validation-only threshold selection.

## Final candidate results

| Candidate | Confirmation AUPRC | Precision | Recall | Alerts | Wilson 95% lower | Gate |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `numeric_transaction_context` | 0.012811 | 0.0000% | 0.0000% | 0 | 0.0000% | not passed |
| `currency_payment_benchmark` | 0.087876 | 0.0000% | 0.0000% | 0 | 0.0000% | not passed |

All releases remain `manual_review_only`; no automated action is enabled.

## Reproduction

See `reproducible_command.txt` for the exact conversion, 24-hour graph replay, and confirmation command.

## Evidence

- Rows: 6,924,049; unique mapped accounts: 705,907.
- Chronological split: train 4,154,408, validation 1,385,041, confirmation 1,384,600; timestamp groups were kept intact.
- Category vocabularies and currency medians were fitted on train rows only; unknown later categories map to -1.
- AUPRC is reported for probabilistic LightGBM candidates. It would be inapplicable to deterministic binary rules.
- Existing HI-Small development results are used only for post hoc drift comparison, not candidate selection.
