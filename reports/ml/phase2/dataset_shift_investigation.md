# Sparse late-period investigation

| Segment | Rows | Positives | Prevalence | Alerts | TP | Precision | Recall | AP |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| late | 1108 | 655 | 59.1155% | 5 | 4 | 80.0000% | 0.6107% | 0.765549 |
| earlier | 5077237 | 4522 | 0.0891% | 182 | 39 | 21.4286% | 0.8625% | 0.054473 |

This fixed September 11 UTC cutoff describes the EDA finding; it was not optimized to improve metrics. All rows remain in the headline baseline. The late subset has 1,108 rows and 655 positive labels, whereas Sep 1–10 has 5,077,237 rows and 4,522 positive labels. The late tail is 0.0218% of rows but 12.65% of all positives. Overall test metrics therefore mix a large low-prevalence population with a tiny high-prevalence tail. The tail can distort intuitive claims about a stable chronological test population, but does not invalidate the arithmetic of the original full test.

Exact 11-field joins matched 655 supplied pattern records to late raw rows. Counts by attempt type: {"BIPARTITE": 22, "CYCLE": 44, "FAN-IN": 66, "FAN-OUT": 66, "GATHER-SCATTER": 254, "RANDOM": 41, "SCATTER-GATHER": 129, "STACK": 33}. These counts describe pattern-file records, not independent human cases or proof that all labels are explained.

The local pattern file supplies attempt type/hop annotations. Original generator settings, normal-activity horizon, seed and scenario insertion policy were not identified. A normal-activity horizon ending before some laundering attempts is a plausible explanation, not an established finding. No dates, labels or difficult examples were removed. Obtain generator metadata and independent compatible time coverage before claiming generalization. Do not engineer a date shortcut from this already examined tail.
