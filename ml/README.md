# Threshold policy

Both the source-order trainer (`train_lgbm.py`) and event-time trainer (`train_event_time_lgbm.py`) use the shared policy in `threshold_policy.py`.

A validation threshold is eligible only when it has at least 50 validation candidates, point precision of at least 90%, and a two-sided 95% Wilson lower bound for precision of at least 90%. The defaults are configurable with `--minimum-validation-candidates`, `--target-precision`, and `--minimum-wilson-lower-bound`. Among eligible candidates, selection maximizes validation recall; ties use the lower threshold, then higher candidate count, then fewer false positives.

The selector receives validation labels and scores only. Final test labels are not inputs to selection. If no candidate qualifies, selection is marked failed and the explicit safe fallback threshold `1.0` is returned. That fallback is not described as a qualifying threshold and the release must remain `manual_review_only`.

The reports below were generated from the existing model and feature files by `generate_threshold_policy_reports.py`; they did not retrain, regenerate features, rewrite thresholds, or change alerts or release status:

- `source_order_threshold_policy_report.json`: evaluated 926,951 source-order validation score cutoffs; 21 qualified. The selected threshold is `0.6342798965047625` with 73 candidates, 97.26% point precision, 6.69% recall, and a 90.55% Wilson lower bound. This is evidence only; it does not replace the saved source-order threshold.
- `../event_time/threshold_policy_report.json`: evaluated 1,012,388 event-time validation score cutoffs. No candidate qualified under all three requirements; the report records failed selection and the explicit fallback `1.0`.

Run the report generator with:

```sh
PYTHONDONTWRITEBYTECODE=1 venv/bin/python ml/generate_threshold_policy_reports.py
```

The reports include every score cutoff evaluated, candidate volume, TP/FP, precision, recall, Wilson interval, eligibility, split range, model and feature hashes, and an explicit statement that test labels did not influence selection.

The exhaustive threshold JSON reports are generated local artifacts and are
excluded from GitHub because they are hundreds of megabytes each. The
selection summaries above remain in this README; regenerate the detailed
reports locally when the required source features and models are available.
