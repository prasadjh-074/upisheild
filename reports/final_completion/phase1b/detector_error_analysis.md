# Detector-level diagnosis

All comparisons use the immutable 5,078,345-row synthetic ledger and original timestamp-group-preserving train/validation/historical boundaries. Configurations were chosen using train/validation only. The historical test was already examined in earlier phases and remains diagnostic, not independent confirmation. No production replacement or financial action is authorized.

| Population | Detector | Candidate records | Unique accounts | Unique tx TP | Unique tx FP | Tx precision | Recall contribution | Exclusive positive tx |
|---|---|---|---|---|---|---|---|---|
| train | fan_in | 80115 | 832 | 110 | 79932 | 0.1374% | 4.7889% | 0 |
| train | fan_out | 97225 | 5565 | 119 | 96738 | 0.1229% | 5.1807% | 0 |
| train | pass_through | 17653 | 5165 | 14 | 17595 | 0.0795% | 0.6095% | 0 |
| train | chains | 468 | 231 | 3 | 465 | 0.6410% | 0.1306% | 3 |
| train | cycles | 11 | 10 | 4 | 7 | 36.3636% | 0.1741% | 4 |
| validation | fan_in | 807 | 270 | 8 | 799 | 0.9913% | 0.7387% | 0 |
| validation | fan_out | 8329 | 2213 | 17 | 8302 | 0.2044% | 1.5697% | 0 |
| validation | pass_through | 7745 | 2104 | 9 | 7726 | 0.1164% | 0.8310% | 0 |
| validation | chains | 218 | 98 | 0 | 218 | 0.0000% | 0.0000% | 0 |
| validation | cycles | 7 | 7 | 2 | 5 | 28.5714% | 0.1847% | 1 |

The error analysis and finite grid were built on development data. Post-lock baseline historical/full counts are in `post_lock_baseline_detector_diagnostics.json`; these never selected thresholds.

Training contains79,803 baseline records with fan-in+fan-out and no pass-through explanation, detecting107 unique labeled transactions. This broad hub-activity condition is the largest false-alert source. Fan-in/out degree alone describes ordinary concentrated activity as well as illicit activity. Pass-through alone can describe normal forwarding or business payments; train data does not support interpreting it as proof of laundering. Chains produced468 training records, only3 unique true-positive transactions; matched amount/time structure alone was weak. Cycles produced only11 training records and4 true positives: too little support to extrapolate apparent precision.

These are associations and measured failure modes, not verified causal explanations of individual accounts. The labeled benchmark does not supply customer purpose, balances, independent investigation outcomes or adjudicated case truth. High fan counts, concentrated counterparties, similar amounts and frequent legitimate traffic are plausible false-positive mechanisms; transaction-purpose claims remain hypotheses.

`detector_error_analysis.json` records overlapping signal signatures, unique positive contributions, label-separated degree/velocity/recency/repeat-sample/ratio distributions, and currency-separated amount quantiles. Family counts overlap and cannot be added as distinct detections. Baseline explanations are counted only when the established gate actually emitted them. There is no calibrated ML or scalar risk score in this study; these are binary rules and observed feature distributions, not a fabricated AUPRC.

Account counts mean unique flagged account IDs, not confirmed mules. Candidate-record TP/FP can double-count a transaction that flags both endpoints. Main precision/recall always deduplicates transaction rows. Case precision is unavailable without adjudicated cases; review-group proxies are explicitly separate.
