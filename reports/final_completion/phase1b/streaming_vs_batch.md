# Fair three-mode comparison

All comparisons use the immutable 5,078,345-row synthetic ledger and original timestamp-group-preserving train/validation/historical boundaries. Configurations were chosen using train/validation only. The historical test was already examined in earlier phases and remains diagnostic, not independent confirmation. No production replacement or financial action is authorized.

| Profile | Population | Candidate records | Unique flagged tx | Tx TP | Tx FP | Precision | Recall | F1 | Accounts |
|---|---|---|---|---|---|---|---|---|---|
| baseline | train | 97934 | 97557 | 128 | 97429 | 0.1312% | 5.5725% | 0.002564 | 5929 |
| baseline | validation | 8648 | 8638 | 18 | 8620 | 0.2084% | 1.6620% | 0.003703 | 2373 |
| baseline | historical_test | 72167 | 71937 | 118 | 71819 | 0.1640% | 6.5665% | 0.003201 | 3134 |
| baseline | all | 178749 | 178132 | 264 | 177868 | 0.1482% | 5.0995% | 0.002880 | 7631 |
| coverage | train | 127534 | 125872 | 212 | 125660 | 0.1684% | 9.2294% | 0.003308 | 60734 |
| coverage | validation | 48877 | 47941 | 104 | 47837 | 0.2169% | 9.6030% | 0.004243 | 32479 |
| coverage | historical_test | 52674 | 51625 | 201 | 51424 | 0.3893% | 11.1853% | 0.007525 | 40286 |
| coverage | all | 229085 | 225438 | 517 | 224921 | 0.2293% | 9.9865% | 0.004484 | 70683 |
| workload | train | 1422 | 1421 | 3 | 1418 | 0.2111% | 0.1306% | 0.001614 | 693 |
| workload | validation | 330 | 330 | 8 | 322 | 2.4242% | 0.7387% | 0.011323 | 210 |
| workload | historical_test | 960 | 959 | 7 | 952 | 0.7299% | 0.3895% | 0.005080 | 429 |
| workload | all | 2712 | 2710 | 18 | 2692 | 0.6642% | 0.3477% | 0.004564 | 1122 |

## Full observation-period three-mode metrics

| Profile | Mode | Candidate records | Unique accounts | Tx precision | Tx recall | TTF median(s) | TTF p90(s) |
|---|---|---|---|---|---|---|---|
| baseline | streaming | 178749 | 7631 | 0.1482% | 5.0995% | 41700 | 381300 |
| baseline | daily_batch | 178749 | 7631 | 0.1482% | 5.0995% | 96480 | 427320 |
| baseline | weekly_batch | 178749 | 7631 | 0.1482% | 5.0995% | 345540 | 714300 |
| coverage | streaming | 229085 | 70683 | 0.2293% | 9.9865% | 36360 | 254700 |
| coverage | daily_batch | 229085 | 70683 | 0.2293% | 9.9865% | 80880 | 299220 |
| coverage | weekly_batch | 229085 | 70683 | 0.2293% | 9.9865% | 341640 | 674100 |
| workload | streaming | 2712 | 1122 | 0.6642% | 0.3477% | 31800 | 381300 |
| workload | daily_batch | 2712 | 1122 | 0.6642% | 0.3477% | 102660 | 465240 |
| workload | weekly_batch | 2712 | 1122 | 0.6642% | 0.3477% | 344880 | 729960 |

Each profile uses the same original5,078,345 transactions,15,018 timestamp groups,5,177 labels and continuous24h currency-local graph. Within a profile all three modes share exactly the same candidates; only availability changes. Daily closes at next UTC00:00 and weekly at next Monday00:00. Final partial batches close at their fixed boundaries even beyond the final observed event. No unobserved transactions are invented. This tests availability delay, not a claim that batch CPU compute is intrinsically slower.

Simulated exposure maps below are exact scaled-integer paid amounts per currency, **not proven financial loss, recoverability or money prevented by intervention**. No transactions are blocked. A flag must be available strictly before the transaction timestamp to reduce exposure. This account-level proxy applies to later activity in any currency of that account, without converting monetary values. The first proxy counts labeled flows before either endpoint has an earlier flag, including pre-label flags. The second ignores pre-label detections when attributing labeled flows from observed suspicious activity until an eligible later flag. All-flow counterparts are retained in `streaming_vs_batch.json`. Never sum currencies or relabel the mixed total as rupees. These are causal simulated-availability proxies, not inferred FX conversions.


## labeled_money_moved_before_any_endpoint_flag_by_payment_currency

| Profile | Payment currency | Streaming | Daily | Weekly |
|---|---|---|---|---|
| baseline | Australian Dollar | 179542678.960000 | 179564751.260000 | 179625690.090000 |
| baseline | Bitcoin | 28.406107 | 29.428692 | 30.594458 |
| baseline | Brazil Real | 2344458.630000 | 2344577.340000 | 2354475.790000 |
| baseline | Canadian Dollar | 22820270500.420000 | 22820272345.900000 | 22820279137.230000 |
| baseline | Euro | 1154539059.560000 | 1155115043.370000 | 1250516281.450000 |
| baseline | Mexican Peso | 11728723.150000 | 11729404.630000 | 13036182.740000 |
| baseline | Ruble | 84922995683.120000 | 84938260645.700000 | 84940781047.440000 |
| baseline | Rupee | 68926100247.000000 | 68927016246.930000 | 68929740854.230000 |
| baseline | Saudi Riyal | 2940624205.330000 | 2940998082.240000 | 2941732197.730000 |
| baseline | Shekel | 217153923.840000 | 217153923.840000 | 217170691.540000 |
| baseline | Swiss Franc | 2762609485.670000 | 2762671976.970000 | 2762723063.870000 |
| baseline | UK Pound | 488190968.460000 | 488192667.530000 | 488222163.920000 |
| baseline | US Dollar | 1158789552.810000 | 1180273634.720000 | 1200776058.850000 |
| baseline | Yen | 503322367.670000 | 504938605.070000 | 512618129.350000 |
| baseline | Yuan | 419104888.900000 | 419234327.370000 | 419490023.280000 |
| coverage | Australian Dollar | 593272.170000 | 24820729.960000 | 24993040.660000 |
| coverage | Bitcoin | 10.520406 | 12.876677 | 29.939798 |
| coverage | Brazil Real | 1583591.370000 | 1657638.040000 | 1841395.290000 |
| coverage | Canadian Dollar | 1268678581.650000 | 22769536092.270000 | 22769711512.800000 |
| coverage | Euro | 378867419.860000 | 1073035656.430000 | 1100615936.660000 |
| coverage | Mexican Peso | 6814183.630000 | 7352225.790000 | 9491027.070000 |
| coverage | Ruble | 34743182.170000 | 84912523650.190000 | 84923885072.240000 |
| coverage | Rupee | 68699656013.800000 | 68713004469.750000 | 68900198904.970000 |
| coverage | Saudi Riyal | 1133506.910000 | 1407977.250000 | 179106787.080000 |
| coverage | Shekel | 213900359.300000 | 216679966.870000 | 216826719.470000 |
| coverage | Swiss Franc | 156390986.160000 | 2653535316.000000 | 2672840410.910000 |
| coverage | UK Pound | 9766107.450000 | 9798047.450000 | 9936873.780000 |
| coverage | US Dollar | 478983122.860000 | 567845915.840000 | 795075764.590000 |
| coverage | Yen | 294134854.940000 | 349325600.770000 | 364341137.250000 |
| coverage | Yuan | 414261343.520000 | 415526055.410000 | 416810516.080000 |
| workload | Australian Dollar | 179601413.610000 | 179602366.850000 | 179625690.090000 |
| workload | Bitcoin | 28.483704 | 29.506289 | 30.594458 |
| workload | Brazil Real | 2344458.630000 | 2344577.340000 | 2354475.790000 |
| workload | Canadian Dollar | 22820277291.750000 | 22820279137.230000 | 22820279137.230000 |
| workload | Euro | 1158623185.540000 | 1159090315.500000 | 1251181345.620000 |
| workload | Mexican Peso | 12963971.890000 | 13378385.530000 | 14346336.620000 |
| workload | Ruble | 84925381480.940000 | 84940546505.020000 | 84943066906.760000 |
| workload | Rupee | 68930118693.310000 | 68931034693.240000 | 68932935514.820000 |
| workload | Saudi Riyal | 3029200437.750000 | 3029211296.890000 | 3043783779.810000 |
| workload | Shekel | 217153923.840000 | 217153923.840000 | 217170691.540000 |
| workload | Swiss Franc | 2762657986.210000 | 2762716430.460000 | 2762736875.130000 |
| workload | UK Pound | 488201880.240000 | 488203579.310000 | 488222163.920000 |
| workload | US Dollar | 1159558635.370000 | 1180984400.500000 | 1201274313.660000 |
| workload | Yen | 505345682.210000 | 506961919.610000 | 514641443.890000 |
| workload | Yuan | 419503343.750000 | 419632782.220000 | 419759001.710000 |

## labeled_money_from_first_labeled_activity_until_eligible_flag_by_payment_currency

| Profile | Payment currency | Streaming | Daily | Weekly |
|---|---|---|---|---|
| baseline | Australian Dollar | 179572274.570000 | 179594346.870000 | 179625690.090000 |
| baseline | Bitcoin | 28.483704 | 29.506289 | 30.594458 |
| baseline | Brazil Real | 2344577.340000 | 2344577.340000 | 2354475.790000 |
| baseline | Canadian Dollar | 22820277291.750000 | 22820279137.230000 | 22820279137.230000 |
| baseline | Euro | 1155026924.790000 | 1155604300.310000 | 1250930621.000000 |
| baseline | Mexican Peso | 12385314.000000 | 13164172.030000 | 14448652.420000 |
| baseline | Ruble | 84926661327.830000 | 84941805885.060000 | 84943066906.760000 |
| baseline | Rupee | 68928939936.250000 | 68929855783.600000 | 68931854526.610000 |
| baseline | Saudi Riyal | 2940744405.760000 | 2941107423.530000 | 2941733238.350000 |
| baseline | Shekel | 217167312.290000 | 217167312.290000 | 217174463.320000 |
| baseline | Swiss Franc | 2762657986.210000 | 2762716430.460000 | 2762736875.130000 |
| baseline | UK Pound | 488190968.460000 | 488192667.530000 | 488222163.920000 |
| baseline | US Dollar | 1159551426.900000 | 1181009813.030000 | 1201415353.550000 |
| baseline | Yen | 506870819.870000 | 508487057.270000 | 516166581.550000 |
| baseline | Yuan | 419635587.100000 | 419761856.280000 | 419761856.280000 |
| coverage | Australian Dollar | 878093.990000 | 25065103.060000 | 25255998.760000 |
| coverage | Bitcoin | 14.150338 | 29.506289 | 30.594458 |
| coverage | Brazil Real | 1935683.730000 | 1940535.760000 | 1990120.130000 |
| coverage | Canadian Dollar | 22806875497.770000 | 22806923074.620000 | 22807025018.490000 |
| coverage | Euro | 839499463.570000 | 1137790209.970000 | 1230749422.170000 |
| coverage | Mexican Peso | 12117489.750000 | 12825950.080000 | 13964291.570000 |
| coverage | Ruble | 84930186053.410000 | 84931872031.340000 | 84938209555.470000 |
| coverage | Rupee | 68721049090.400000 | 68732472786.150000 | 68915830058.450000 |
| coverage | Saudi Riyal | 31769944.310000 | 2629238404.410000 | 2777981151.250000 |
| coverage | Shekel | 216878131.580000 | 216935747.050000 | 217062813.970000 |
| coverage | Swiss Franc | 2643557805.220000 | 2653754808.450000 | 2762654570.180000 |
| coverage | UK Pound | 410867679.710000 | 410875982.420000 | 410992430.600000 |
| coverage | US Dollar | 1029201155.950000 | 1073544567.260000 | 1171388889.880000 |
| coverage | Yen | 364940042.750000 | 377647773.080000 | 395950257.030000 |
| coverage | Yuan | 417048317.560000 | 417949387.490000 | 418923710.340000 |
| workload | Australian Dollar | 179601413.610000 | 179602366.850000 | 179625690.090000 |
| workload | Bitcoin | 28.483704 | 29.506289 | 30.594458 |
| workload | Brazil Real | 2344577.340000 | 2346599.960000 | 2354475.790000 |
| workload | Canadian Dollar | 22820277291.750000 | 22820279137.230000 | 22820279137.230000 |
| workload | Euro | 1158752740.700000 | 1159183360.830000 | 1251231027.720000 |
| workload | Mexican Peso | 13263814.340000 | 14042672.370000 | 14710781.010000 |
| workload | Ruble | 84926661327.830000 | 84941805885.060000 | 84943066906.760000 |
| workload | Rupee | 68931261769.250000 | 68932177616.600000 | 68932935514.820000 |
| workload | Saudi Riyal | 3029212337.510000 | 3029212337.510000 | 3043784820.430000 |
| workload | Shekel | 217167312.290000 | 217167312.290000 | 217174463.320000 |
| workload | Swiss Franc | 2762657986.210000 | 2762716430.460000 | 2762736875.130000 |
| workload | UK Pound | 488201880.240000 | 488203579.310000 | 488222163.920000 |
| workload | US Dollar | 1159736726.970000 | 1181162492.100000 | 1201430730.710000 |
| workload | Yen | 508428684.430000 | 510044921.830000 | 517724446.110000 |
| workload | Yuan | 419635587.100000 | 419761856.280000 | 419761856.280000 |
