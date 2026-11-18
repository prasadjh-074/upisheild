# Phase1 measurement semantics audit

The preserved Phase1 source, evidence and metric definitions were reviewed before benchmarking. This phase rechecks every key count, TTF quantile and currency exposure map through three fresh complete runs; each of the three CSV flag files matches its Phase1 SHA-256. Historical files are not rewritten.

TTF begins at the first **labeled transaction involving either account endpoint** in the observation window. A credit requires detection_timestamp >= first_labeled_timestamp; a detection before that onset is not retroactively credited because its daily/weekly availability was delayed. Measure availability−onset in event time. This is defensible observed-labeled-activity timing, not proof of first lifetime fraud, initiation-time prevention or universal seconds-to-discovery. Quantiles condition on detected accounts;6181 of6357 involved accounts remain undetected in the baseline. Left/right censoring and unequal detected cohorts matter. Phase1B separately reports first-observed activity and completion timing for supplied attempts.

Every mode uses the same causal24h currency-aware graph, six-hour fan-in, bounded path rules and identical transaction population. Expire before each timestamp group; project only the current transaction; commit all group edges afterward. Daily/weekly candidates become available at next UTC day/Monday boundaries, including final partial batches. This compares **availability schedules**, not intrinsic batch CPU speed. No later row influences an earlier detection.

| Mode | Candidate records | Unique flagged tx | Unique tx TP | Tx precision | Tx recall | Flagged accounts | TTF accounts | Median(s) | p90(s) |
|---|---|---|---|---|---|---|---|---|---|
| streaming | 178749 | 178132 | 264 | 0.0014820470213100397 | 0.05099478462429979 | 7631 | 176 | 41700 | 381300 |
| daily_batch | 178749 | 178132 | 264 | 0.0014820470213100397 | 0.05099478462429979 | 7631 | 176 | 96480 | 427320 |
| weekly_batch | 178749 | 178132 | 264 | 0.0014820470213100397 | 0.05099478462429979 | 7631 | 176 | 345540 | 714300 |

Candidate records count(account,source-row) pairs and may flag both endpoints. Precision264/178132 =0.1482047%; recall264/5177 =5.0994785%. Distinct accounts7631 and detected account timing176 use different units and cannot become transaction denominators. Candidate-record TP/FP is a separate statistic. Per-pattern positive-only recall does not create a labeled negative population or adjudicated case precision.

Four exact per-payment-currency exposure maps distinguish all vs labeled flow and generic earlier flags vs eligible post-onset flags. Received graph amounts retain receiving currency; outgoing amounts retain payment currency. Flag availability must be strictly earlier than a transaction to reduce exposure; same-time detections do not prevent same-group transactions. These are **simulated exposure proxies, not proven financial loss, recovered money or actually blocked transfers**. Observed flows end at the last recorded transaction. Do not add currencies or relabel the sum as rupees; no FX rates or future transactions were invented. Old pre-repair mixed-currency M6 amounts remain historical and are not used as corrected results.

Binary unranked rule candidates do not have a meaningful ranking AUPRC in this comparison. Experimental LightGBM AP, scored thresholds and base rates are separate historical metrics. The engineering fixtures below use label0 for every row and must never be used as fraud-accuracy evidence.
