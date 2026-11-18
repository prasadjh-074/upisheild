# Release recommendation

**Do not promote the Phase4 experimental model to production. Keep it development-only/manual-review-only.** The model has reproducible known-benchmark detection signal, but independent generalization to unseen laundering families or real-world traffic is not established. No artifact, threshold, policy or application was changed.

Minimum evidence before a release proposal:

1. Preserve the frozen model/preprocessing/schema/threshold hashes already recorded. Define the target and review policy before observing confirmation outcomes.
2. Obtain a genuinely untouched, compatible later window or independent dataset, with documented entity/scenario overlap checks, native currencies, timestamp/availability conventions, sampling policy and trustworthy transaction labels. Do not reuse HI/LI/AMLSim records already examined or turn AI opinions into labels.
3. Include ordinary traffic, non-ACH positives, multiple currencies, new entities and genuinely new or independently sourced scenarios. Evaluate the original negative population. As a planning floor, aim for at least 200 independently confirmed positive transactions and 200 above-threshold candidates, with support per subgroup; this is a precision-of-estimation target, not a guarantee or a replacement gate. More data may be required for rare patterns and tight intervals.
4. Supply real pre-window history where available to derive 24h features; keep all scored-window rows, including cold starts. Any warm-up convention must be prospectively fixed, not used to discard hard examples.
5. Score exactly once with the frozen bundle/threshold. Report precision, recall, F1, AP, alert rate, FP/1000, calibration, per-segment confidence intervals, account overlap and scenario coverage. Keep pattern precision undefined where negative assignment is absent.
6. Validate causal admission under the intended review cap and measure actual arrival/feature-ready/API/analyst timestamps. Report missed accounts and censoring alongside delay quantiles.
7. Retain the existing promotion gates and human final decisions. The experimental 20/40% research goals do not relax the existing precision/Wilson release requirements. No automatic financial actions are authorized. Production compatibility for the new encoded model would require a separately authorized implementation and verification.

If independent confirmation fails, report that failure without retuning on it. Any revised model starts a new development/versioning cycle and needs another untouched confirmation population.
