# Corrected streaming / daily / weekly comparison

All5,078,345 rows,15,018 timestamp groups and5,177 laundering labels were retained; prevalence 0.1019%. One canonical 24h currency-aware causal detector stream feeds three availability policies. Every source row is aligned on original timestamp, both bank/account-derived IDs, exact paid micro-units and label. Original currency and credit/debit fields are required. No sorting of labels or future scores chooses flags.

| Mode | Account-candidate records | Unique flagged transaction rows | Tx precision | Tx recall | Flagged accounts | TTF observed accounts | TTF median(s) | TTF p90(s) | Availability median(s) | Availability p90(s) |
|---|---|---|---|---|---|---|---|---|---|---|
| streaming | 178749 | 178132 | 0.1482% | 5.0995% | 7631 | 176 | 41700 | 381300 | 0 | 0 |
| daily_batch | 178749 | 178132 | 0.1482% | 5.0995% | 7631 | 176 | 96480 | 427320 | 45840 | 78660 |
| weekly_batch | 178749 | 178132 | 0.1482% | 5.0995% | 7631 | 176 | 345540 | 714300 | 217920 | 308220 |

6357 accounts participate in labeled rows. Only 176 have an eligible flag; 6181 remain undetected/right-censored. TTF quantiles condition on detected accounts and are not all-account detection guarantees. Account IDs mean involvement in observed labeled transfers, not confirmed mule guilt. Candidate-record precision and unique transaction precision use different denominators; main table uses unique transactions. These full-dataset rule results are not held-out ML metrics.

## Timing and exposure definitions

Streaming availability equals detection event time; daily availability is the next UTC00:00; weekly availability is the next Monday00:00. State continues across boundaries. Final partial days/weeks close at the next fixed boundary, not at the last record. Any availability after the observation end is a simulated schedule; no unobserved later transactions are invented.

TTF starts at the account's first labeled transfer timestamp. Only a flag with detection_timestamp≥first_label_timestamp is eligible. Measure availability_timestamp−first_label_timestamp. A pre-label detection is never credited merely because its batch availability was delayed. Availability delay separately means availability−detection.

Money escaped is a **simulated exposure proxy, not proven financial loss**. Transactions execute unchanged; no blocking, recovery or financial intervention is simulated. A flag can protect the next group only when available strictly before that group's timestamp. Each transaction amount is counted at most once per proxy, even if both endpoints are involved. Monetary maps use recorded paid currency and six-decimal arbitrary-precision integer totals, without summing currencies or inventing FX. Received-side monetary graph state uses recorded receiving currency/amount.

The first pair of proxies counts all/labeled paid flows while neither endpoint has an earlier available flag, including flags predating laundering labels. The onset pair counts all/labeled flows after at least one endpoint's first observed labeled activity and before either such endpoint has an eligible later detection available. This distinguishes generic prior flags from evidence tied to the observed labeled activity. Labels are used for evaluation attribution only, never to choose candidates. Exposure stops at the final observed transaction.

Batch candidates are derived causally at each historical event and revealed only at close. This is deliberately the same detector with delayed availability, not a different day-end graph or a claim of slower batch compute. No future rows are fed into earlier features. AUPRC is not used for unranked binary rule candidates; frozen-model AP remains historical Phase4/5 evidence.

## Labeled paid amount before either endpoint has an earlier available flag

| Payment currency | streaming | daily_batch | weekly_batch |
|---|---|---|---|
| Australian Dollar | 179542678.960000 | 179564751.260000 | 179625690.090000 |
| Bitcoin | 28.406107 | 29.428692 | 30.594458 |
| Brazil Real | 2344458.630000 | 2344577.340000 | 2354475.790000 |
| Canadian Dollar | 22820270500.420000 | 22820272345.900000 | 22820279137.230000 |
| Euro | 1154539059.560000 | 1155115043.370000 | 1250516281.450000 |
| Mexican Peso | 11728723.150000 | 11729404.630000 | 13036182.740000 |
| Ruble | 84922995683.120000 | 84938260645.700000 | 84940781047.440000 |
| Rupee | 68926100247.000000 | 68927016246.930000 | 68929740854.230000 |
| Saudi Riyal | 2940624205.330000 | 2940998082.240000 | 2941732197.730000 |
| Shekel | 217153923.840000 | 217153923.840000 | 217170691.540000 |
| Swiss Franc | 2762609485.670000 | 2762671976.970000 | 2762723063.870000 |
| UK Pound | 488190968.460000 | 488192667.530000 | 488222163.920000 |
| US Dollar | 1158789552.810000 | 1180273634.720000 | 1200776058.850000 |
| Yen | 503322367.670000 | 504938605.070000 | 512618129.350000 |
| Yuan | 419104888.900000 | 419234327.370000 | 419490023.280000 |


## All paid amount before either endpoint has an earlier available flag

| Payment currency | streaming | daily_batch | weekly_batch |
|---|---|---|---|
| Australian Dollar | 43378515401.220000 | 44246285077.110000 | 44546202513.580000 |
| Bitcoin | 2787601.934628 | 2900023.131214 | 2908701.728240 |
| Brazil Real | 297222963438.540000 | 299097912773.360000 | 303006233021.620000 |
| Canadian Dollar | 76579006168.410000 | 78069084308.760000 | 78580718128.030000 |
| Euro | 277172576958.540000 | 284234977109.210000 | 294345215489.510000 |
| Mexican Peso | 605406177047.550000 | 621929518256.800000 | 628474705940.890000 |
| Ruble | 5724106009820.290000 | 5773690588612.660000 | 5835911487741.670000 |
| Rupee | 6554145424174.820000 | 6644420851744.880000 | 6815707040225.190000 |
| Saudi Riyal | 57224496387.000000 | 58287598403.730000 | 59927538171.880000 |
| Shekel | 176913114686.790000 | 181514226452.240000 | 182488174793.640000 |
| Swiss Franc | 67508543862.090000 | 70973976530.650000 | 71616554171.570000 |
| UK Pound | 41324647268.850000 | 42468861886.100000 | 42727180648.450000 |
| US Dollar | 616277736210.340000 | 629824427060.150000 | 654007389843.680000 |
| Yen | 5885404226717.340000 | 6026309307924.930000 | 6203355110107.100000 |
| Yuan | 319363350488.690000 | 329980118585.470000 | 333239967005.130000 |


## All paid amount from labeled activity until an eligible endpoint flag

| Payment currency | streaming | daily_batch | weekly_batch |
|---|---|---|---|
| Australian Dollar | 308182024.320000 | 1016403649.230000 | 1147595006.790000 |
| Bitcoin | 37421.713177 | 143972.978364 | 148046.185577 |
| Brazil Real | 125330501.220000 | 509831346.960000 | 3644136667.840000 |
| Canadian Dollar | 23655956155.930000 | 24732354031.740000 | 24891174053.220000 |
| Euro | 6128007097.100000 | 11237543421.580000 | 19266986073.650000 |
| Mexican Peso | 6731803180.360000 | 21874643746.880000 | 24855158590.030000 |
| Ruble | 111566473617.030000 | 123807447357.260000 | 159190252950.000000 |
| Rupee | 76318277867.140000 | 148165924473.850000 | 256570722294.320000 |
| Saudi Riyal | 4106164712.430000 | 5474101962.340000 | 5514963876.340000 |
| Shekel | 1260060294.290000 | 5426384539.300000 | 5837716626.880000 |
| Swiss Franc | 4217842772.850000 | 7019375854.620000 | 7298905066.130000 |
| UK Pound | 1203759319.380000 | 2283776388.570000 | 2355505132.200000 |
| US Dollar | 12302658070.540000 | 20385639804.060000 | 37620353984.610000 |
| Yen | 102882523668.100000 | 190284041083.560000 | 267957530934.650000 |
| Yuan | 5449928433.880000 | 13004131437.500000 | 14159213846.020000 |


## Labeled paid amount from labeled activity until an eligible endpoint flag

| Payment currency | streaming | daily_batch | weekly_batch |
|---|---|---|---|
| Australian Dollar | 179572274.570000 | 179594346.870000 | 179625690.090000 |
| Bitcoin | 28.483704 | 29.506289 | 30.594458 |
| Brazil Real | 2344577.340000 | 2344577.340000 | 2354475.790000 |
| Canadian Dollar | 22820277291.750000 | 22820279137.230000 | 22820279137.230000 |
| Euro | 1155026924.790000 | 1155604300.310000 | 1250930621.000000 |
| Mexican Peso | 12385314.000000 | 13164172.030000 | 14448652.420000 |
| Ruble | 84926661327.830000 | 84941805885.060000 | 84943066906.760000 |
| Rupee | 68928939936.250000 | 68929855783.600000 | 68931854526.610000 |
| Saudi Riyal | 2940744405.760000 | 2941107423.530000 | 2941733238.350000 |
| Shekel | 217167312.290000 | 217167312.290000 | 217174463.320000 |
| Swiss Franc | 2762657986.210000 | 2762716430.460000 | 2762736875.130000 |
| UK Pound | 488190968.460000 | 488192667.530000 | 488222163.920000 |
| US Dollar | 1159551426.900000 | 1181009813.030000 | 1201415353.550000 |
| Yen | 506870819.870000 | 508487057.270000 | 516166581.550000 |
| Yuan | 419635587.100000 | 419761856.280000 | 419761856.280000 |


## Reproducibility and runtime

All three flag files match byte-for-byte across two complete runs; semantic metrics match after excluding timestamps, paths and runtime fields. `verification_evidence.json` records hashes.

| Run | Native full wall(s) | Full wall rows/s | Peak RSS(bytes) |
|---|---|---|---|
| 1 | 19.98 | 254171.42 | 1655308288 |
| 2 | 19.2 | 264497.14 | 1649229824 |

Full process timing includes raw load and replay/output/hash validation. Per-mode runtime fields share the same process and do not measure independently faster streaming compute. No API, Redis or browser latency was measured. This corrected study does not replace earlier immutable M6 outputs. It changes stale expiry, currency semantics, six-hour fan-in, two-hop cycle coverage and zero-amount handling, so older mixed-unit totals and detector counts are not directly comparable.
