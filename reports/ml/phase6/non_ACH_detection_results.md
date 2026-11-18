# Phase 6 — Non-ACH results

All results are controlled within-dataset development diagnostics. Historical test labels were already examined before this study. No independent confirmation or production promotion is claimed. Thresholds of new models were chosen on validation only; frozen A retains exactly 0.09536953007773108. Model variants share the original chronological populations; the router fits supported formats separately and retains all other rows through B.

| Method | Population | Format/group | Rows | Positives | Alerts | TP | FP | Precision | Recall | AP | Recall Wilson 95% |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A_frozen | validation | non-ACH | 892986 | 158 | 0 | 0 | 0 | undefined | 0.00% | 0.001373 | [-1.734723475976807e-18, 0.023735937927685878] |
| A_frozen | validation | Bitcoin | 30126 | 15 | 0 | 0 | 0 | undefined | 0.00% | 0.010483 | [0.0, 0.20388330103584862] |
| A_frozen | validation | Cash | 108850 | 27 | 0 | 0 | 0 | undefined | 0.00% | 0.001391 | [0.0, 0.12455502974186705] |
| A_frozen | validation | Cheque | 418777 | 59 | 0 | 0 | 0 | undefined | 0.00% | 0.001000 | [-6.938893903907228e-18, 0.061129370526788386] |
| A_frozen | validation | Credit Card | 296572 | 57 | 0 | 0 | 0 | undefined | 0.00% | 0.001711 | [0.0, 0.06313883485297894] |
| A_frozen | validation | Wire | 38661 | 0 | 0 | 0 | 0 | undefined | undefined | — | [None, None] |
| A_frozen | historical_test | non-ACH | 876355 | 144 | 0 | 0 | 0 | undefined | 0.00% | 0.001310 | [0.0, 0.025983637143036746] |
| A_frozen | historical_test | Bitcoin | 28779 | 13 | 0 | 0 | 0 | undefined | 0.00% | 0.001296 | [0.0, 0.22809537235419838] |
| A_frozen | historical_test | Cash | 108580 | 22 | 0 | 0 | 0 | undefined | 0.00% | 0.001217 | [0.0, 0.14865487460862087] |
| A_frozen | historical_test | Cheque | 411289 | 71 | 0 | 0 | 0 | undefined | 0.00% | 0.001341 | [0.0, 0.05132795219689034] |
| A_frozen | historical_test | Credit Card | 291457 | 38 | 0 | 0 | 0 | undefined | 0.00% | 0.001673 | [0.0, 0.09180986822558396] |
| A_frozen | historical_test | Wire | 36250 | 0 | 0 | 0 | 0 | undefined | undefined | — | [None, None] |
| B_no_format | validation | non-ACH | 892986 | 158 | 473 | 0 | 473 | 0.00% | 0.00% | 0.000669 | [-1.734723475976807e-18, 0.023735937927685878] |
| B_no_format | validation | Bitcoin | 30126 | 15 | 0 | 0 | 0 | undefined | 0.00% | 0.003572 | [0.0, 0.20388330103584862] |
| B_no_format | validation | Cash | 108850 | 27 | 37 | 0 | 37 | 0.00% | 0.00% | 0.000927 | [0.0, 0.12455502974186705] |
| B_no_format | validation | Cheque | 418777 | 59 | 268 | 0 | 268 | 0.00% | 0.00% | 0.000533 | [-6.938893903907228e-18, 0.061129370526788386] |
| B_no_format | validation | Credit Card | 296572 | 57 | 154 | 0 | 154 | 0.00% | 0.00% | 0.000740 | [0.0, 0.06313883485297894] |
| B_no_format | validation | Wire | 38661 | 0 | 14 | 0 | 14 | 0.00% | undefined | — | [None, None] |
| B_no_format | historical_test | non-ACH | 876355 | 144 | 702 | 0 | 702 | 0.00% | 0.00% | 0.000523 | [0.0, 0.025983637143036746] |
| B_no_format | historical_test | Bitcoin | 28779 | 13 | 0 | 0 | 0 | undefined | 0.00% | 0.001322 | [0.0, 0.22809537235419838] |
| B_no_format | historical_test | Cash | 108580 | 22 | 72 | 0 | 72 | 0.00% | 0.00% | 0.000631 | [0.0, 0.14865487460862087] |
| B_no_format | historical_test | Cheque | 411289 | 71 | 404 | 0 | 404 | 0.00% | 0.00% | 0.000546 | [0.0, 0.05132795219689034] |
| B_no_format | historical_test | Credit Card | 291457 | 38 | 215 | 0 | 215 | 0.00% | 0.00% | 0.000482 | [0.0, 0.09180986822558396] |
| B_no_format | historical_test | Wire | 36250 | 0 | 11 | 0 | 11 | 0.00% | undefined | — | [None, None] |
| C_behaviour_graph | validation | non-ACH | 892986 | 158 | 324 | 0 | 324 | 0.00% | 0.00% | 0.000443 | [-1.734723475976807e-18, 0.023735937927685878] |
| C_behaviour_graph | validation | Bitcoin | 30126 | 15 | 16 | 0 | 16 | 0.00% | 0.00% | 0.003930 | [0.0, 0.20388330103584862] |
| C_behaviour_graph | validation | Cash | 108850 | 27 | 25 | 0 | 25 | 0.00% | 0.00% | 0.000564 | [0.0, 0.12455502974186705] |
| C_behaviour_graph | validation | Cheque | 418777 | 59 | 134 | 0 | 134 | 0.00% | 0.00% | 0.000347 | [-6.938893903907228e-18, 0.061129370526788386] |
| C_behaviour_graph | validation | Credit Card | 296572 | 57 | 139 | 0 | 139 | 0.00% | 0.00% | 0.000465 | [0.0, 0.06313883485297894] |
| C_behaviour_graph | validation | Wire | 38661 | 0 | 10 | 0 | 10 | 0.00% | undefined | — | [None, None] |
| C_behaviour_graph | historical_test | non-ACH | 876355 | 144 | 754 | 0 | 754 | 0.00% | 0.00% | 0.000369 | [0.0, 0.025983637143036746] |
| C_behaviour_graph | historical_test | Bitcoin | 28779 | 13 | 17 | 0 | 17 | 0.00% | 0.00% | 0.000887 | [0.0, 0.22809537235419838] |
| C_behaviour_graph | historical_test | Cash | 108580 | 22 | 83 | 0 | 83 | 0.00% | 0.00% | 0.000478 | [0.0, 0.14865487460862087] |
| C_behaviour_graph | historical_test | Cheque | 411289 | 71 | 328 | 0 | 328 | 0.00% | 0.00% | 0.000434 | [0.0, 0.05132795219689034] |
| C_behaviour_graph | historical_test | Credit Card | 291457 | 38 | 316 | 0 | 316 | 0.00% | 0.00% | 0.000284 | [0.0, 0.09180986822558396] |
| C_behaviour_graph | historical_test | Wire | 36250 | 0 | 10 | 0 | 10 | 0.00% | undefined | — | [None, None] |
| D_format_weighted | validation | non-ACH | 892986 | 158 | 201 | 3 | 198 | 1.49% | 1.90% | 0.002243 | [0.006478083720647766, 0.054331173019910806] |
| D_format_weighted | validation | Bitcoin | 30126 | 15 | 157 | 3 | 154 | 1.91% | 20.00% | 0.011251 | [0.07047549346981563, 0.45185448715169363] |
| D_format_weighted | validation | Cash | 108850 | 27 | 16 | 0 | 16 | 0.00% | 0.00% | 0.001469 | [0.0, 0.12455502974186705] |
| D_format_weighted | validation | Cheque | 418777 | 59 | 8 | 0 | 8 | 0.00% | 0.00% | 0.001122 | [-6.938893903907228e-18, 0.061129370526788386] |
| D_format_weighted | validation | Credit Card | 296572 | 57 | 20 | 0 | 20 | 0.00% | 0.00% | 0.001698 | [0.0, 0.06313883485297894] |
| D_format_weighted | validation | Wire | 38661 | 0 | 0 | 0 | 0 | undefined | undefined | — | [None, None] |
| D_format_weighted | historical_test | non-ACH | 876355 | 144 | 277 | 0 | 277 | 0.00% | 0.00% | 0.001375 | [0.0, 0.025983637143036746] |
| D_format_weighted | historical_test | Bitcoin | 28779 | 13 | 197 | 0 | 197 | 0.00% | 0.00% | 0.001690 | [0.0, 0.22809537235419838] |
| D_format_weighted | historical_test | Cash | 108580 | 22 | 49 | 0 | 49 | 0.00% | 0.00% | 0.001559 | [0.0, 0.14865487460862087] |
| D_format_weighted | historical_test | Cheque | 411289 | 71 | 2 | 0 | 2 | 0.00% | 0.00% | 0.001383 | [0.0, 0.05132795219689034] |
| D_format_weighted | historical_test | Credit Card | 291457 | 38 | 29 | 0 | 29 | 0.00% | 0.00% | 0.001787 | [0.0, 0.09180986822558396] |
| D_format_weighted | historical_test | Wire | 36250 | 0 | 0 | 0 | 0 | undefined | undefined | — | [None, None] |
| E_format_router | validation | non-ACH | 892986 | 158 | 46549 | 55 | 46494 | 0.12% | 34.81% | 0.001350 | [0.27822666507895627, 0.4251867844180623] |
| E_format_router | validation | Bitcoin | 30126 | 15 | 0 | 0 | 0 | undefined | 0.00% | 0.003572 | [0.0, 0.20388330103584862] |
| E_format_router | validation | Cash | 108850 | 27 | 37 | 0 | 37 | 0.00% | 0.00% | 0.000927 | [0.0, 0.12455502974186705] |
| E_format_router | validation | Cheque | 418777 | 59 | 45026 | 51 | 44975 | 0.11% | 86.44% | 0.001081 | [0.7546033919346271, 0.9296582532746629] |
| E_format_router | validation | Credit Card | 296572 | 57 | 1472 | 4 | 1468 | 0.27% | 7.02% | 0.002046 | [0.027626420229066015, 0.1670017009603369] |
| E_format_router | validation | Wire | 38661 | 0 | 14 | 0 | 14 | 0.00% | undefined | — | [None, None] |
| E_format_router | historical_test | non-ACH | 876355 | 144 | 36585 | 49 | 36536 | 0.13% | 34.03% | 0.000927 | [0.2679409517116232, 0.4209149323757358] |
| E_format_router | historical_test | Bitcoin | 28779 | 13 | 0 | 0 | 0 | undefined | 0.00% | 0.001322 | [0.0, 0.22809537235419838] |
| E_format_router | historical_test | Cash | 108580 | 22 | 72 | 0 | 72 | 0.00% | 0.00% | 0.000631 | [0.0, 0.14865487460862087] |
| E_format_router | historical_test | Cheque | 411289 | 71 | 34978 | 48 | 34930 | 0.14% | 67.61% | 0.001287 | [0.5606115705582948, 0.7734278828935044] |
| E_format_router | historical_test | Credit Card | 291457 | 38 | 1524 | 1 | 1523 | 0.07% | 2.63% | 0.001281 | [0.004660587685768783, 0.1349487611595213] |
| E_format_router | historical_test | Wire | 36250 | 0 | 11 | 0 | 11 | 0.00% | undefined | — | [None, None] |


ACH and non-ACH are not balanced or resampled for evaluation. Zero-alert precision is undefined; a numerical zero in JSON is a reporting convention accompanied by `precision_defined=false`. AP may still exceed zero at a threshold that emits no alerts.

Bitcoin has 28 training/15 validation/13 historical positives, Cash 59/27/22, Cheque 194/59/71 and Credit Card 111/57/38. These small strata support descriptive uncertainty intervals, not reliable guarantees. Wire/Reinvestment have no observed positives; their recall is undefined and their false alarms can still be counted. No synthetic positives or reviewer outcomes were introduced. Wilson intervals assume binomial observations; dependence within scenarios/accounts means uncertainty can be greater than these intervals suggest.
