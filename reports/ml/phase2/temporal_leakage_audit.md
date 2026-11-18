# Temporal and leakage audit

The complete saved mapping is checked for contiguous event positions, unique complete source-row permutation, nondecreasing timestamps and ascending source-row ties. Feature timestamps and labels match mapping rows. Split boundaries fall strictly between timestamp groups. Results and source hashes are in `audit_evidence.json`.

The real event-time walkers emit every member of a timestamp group before ingesting any member; append-future and equal-time fixtures pass. Thus the identified stale-window defect is **not future leakage**: old events survive too long before a group's features are read. V3 fixes this by advancing expiration before extraction. Source-order streaming ingests current events before extraction, so it belongs to a different feature contract; current-event fields can be valid, but future-in-source-order timestamps make its graph unsuitable as strict historical state.

Training code excludes labels, timestamps, source positions and event positions from predictors. Early stopping and threshold selection use validation, with chronological splits. Reuse of validation for iteration/threshold selection increases selection uncertainty; it is not an independent confirmation sample. The historical test has been examined repeatedly and must be called diagnostic. Today's audit does not tune a feature, model or threshold on it.

New audit fixtures are in `window_audit_test.go`. Existing event-time and saved Go/Python parity checks were rerun; exact output appears in `temporal_test_evidence.txt`. Currency-separation tests for a new pipeline are deferred until that pipeline exists, and must not be represented as passing today.
