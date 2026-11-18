# Behavioral shift investigation

Latest inbound age is calculated from aligned raw-derived transaction timestamp/account arrays, observing each timestamp group only after querying every row. It uses all available earlier history. It does not change graph state or generate model inputs. Cross-currency monetary values are never added.

| Split | Format | Label | Rows | No prior inbound | Prior inbound >24h | Within24h | Mean outbound count24h | Prior fan-out3 fraction |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| train | Cheque | 0 | 1034071 | 106037 | 258356 | 669678 | 1042.64 | 40.506% |
| train | Cheque | 1 | 194 | 7 | 68 | 119 | 8140.65 | 92.784% |
| train | Credit Card | 0 | 735184 | 71041 | 219221 | 444922 | 928.86 | 38.905% |
| train | Credit Card | 1 | 111 | 3 | 43 | 65 | 10463.68 | 100.000% |
| validation | Cheque | 0 | 418718 | 4962 | 164819 | 248937 | 1250.69 | 43.235% |
| validation | Cheque | 1 | 59 | 0 | 59 | 0 | 10141.02 | 94.915% |
| validation | Credit Card | 0 | 296515 | 3343 | 130885 | 162287 | 1120.65 | 41.495% |
| validation | Credit Card | 1 | 57 | 0 | 57 | 0 | 10801.49 | 100.000% |

## What is established

- All116 validation Cheque/Card positives have earlier inbound history outside24h. The missing recent inbound signal is not evidence of a fresh account or a stale-expiration bug. The data show aging history; why these accounts receive no further inbound cannot be established from the supplied labels.
- Positive outbound activity remains much higher than same-format legitimate activity in both train and validation. Means are descriptive and can be dominated by a few hubs; sender and day counts show limited independent support. Matched format/day group statistics are retained in behavior_shift.json.
- Global non-ACH train/validation recent inbound counts are239/392 and3/158. Recent fan-in and forwarding signals disappear for these Cheque/Card validation positives while fan-out persists.
- Underlying mapping verification found3208 ACH rows and one Bitcoin row among3209 supplied pattern records. The inherited all-ACH claim was incorrect; exhaustive non-ACH scenario membership remains unavailable. Origin/forwarding/integration roles cannot be certified; large persistent hubs may be a synthetic generation signature.
- No feature boundary is changed. Longer history could represent missing context but is not a demonstrated useful new feature. No feature or label is invented.
- All means and raw-history diagnostics use train/validation only. Historical labels remain diagnostic, not a choice input.

## Supported decision

Two bounded pooled non-ACH controls can test whether rare non-ACH behavior is underrepresented in the global objective. Existing repeated-pair and outbound features already represent some surviving signal. No new features, per-account IDs, longer-window model inputs, or format-specific model expansion are justified by this audit.

## Provenance correction discovered during final verification

The original pre-fit narrative inherited an incorrect all-ACH claim from earlier reports. The post-fit exact mapping check found one Bitcoin assignment, leaving693/694 non-ACH positives without supplied pattern membership. `pattern_provenance_check.json` supersedes that categorical statement in the immutable pre-fit `behavior_shift.json`. Original reports and the training-plan hashes are preserved. No features, fitted weights, thresholds or selections were changed in response. The original local draft and failed assertion log remain under ignored work/.

## Independent history/cache check

Latest strictly earlier inbound activity agrees with the cached 24-hour history flag on all 4,062,781 checked rows, with 0 mismatches. This independently checks history availability against the cached field, using immutable raw-derived transaction arrays; it is not a second full raw-CSV feature replay.

- Cheque: median earlier inbound age 109.88 hours; 56/59 positive transaction rows have a sender already positive in training.
- Credit Card: median earlier inbound age 111.20 hours; 57/57 positive transaction rows have a sender already positive in training.

![Prior inbound age](figures/inbound_history_age.png)
