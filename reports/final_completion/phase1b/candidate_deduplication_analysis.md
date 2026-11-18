# Candidate deduplication and cooldowns

| Profile | Population | Raw eligible records | After cooldown | Raw positive records | Retained positive records | Suppressed positive records |
|---|---|---|---|---|---|---|
| baseline | validation | 8648 | 8648 | 18 | 18 | 0 |
| baseline | historical_test | 72167 | 72167 | 120 | 120 | 0 |
| baseline | all | 178749 | 178749 | 266 | 266 | 0 |
| coverage | validation | 520192 | 48877 | 499 | 105 | 394 |
| coverage | historical_test | 506479 | 52674 | 671 | 208 | 463 |
| coverage | all | 2187851 | 229085 | 2112 | 530 | 1582 |
| workload | validation | 712 | 330 | 8 | 8 | 0 |
| workload | historical_test | 63917 | 960 | 96 | 7 | 89 |
| workload | all | 144512 | 2712 | 212 | 18 | 194 |

Exact duplicate(source row,account) records were absent and checked. Two different endpoint candidates for one transaction are not silently called duplicates. Fixed-duration cooldowns operate on account+state-currency after the last emitted candidate. Rejected arrivals do not refresh the clock; state continues through train/validation/test boundaries. A new currency does not share that cooldown. This is first-arrival suppression, not retrospective ranking.

A cooldown cannot know whether later activity is genuinely a duplicate case. It can suppress a newly labeled laundering transaction and delay or censor the first post-onset flag. Such losses are measured above. Connected review cases are a different unit; alert suppression does not guarantee one completed human case or an adjudicated decision.
