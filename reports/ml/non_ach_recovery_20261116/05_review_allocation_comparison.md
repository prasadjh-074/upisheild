# Fixed 100-individual-alert/day allocation comparison

The fixed order is timestamp ascending, then original source row. Admission is first eligible arrival in each reserved queue. Budget resets at00:00UTC. No unused ACH/nonACH slots transfer; no future score sorting or retrospective filling. Each evaluation interval starts empty, including a full nominal budget on its first partial UTC day. These cold-start comparisons are not a live-system trial.

A100/0 policy keeps all100 slots available to ACH candidates from the frozen model.90/10 and75/25 reserve slots for validation-selected nonACH candidates. Reports below count individual transactions, never connected review cases or adjudicated accounts.

| Method | Period | ACH/nonACH cap | ACH TP/FP | NonACH TP/FP | Total TP/FP | Precision | Recall | ACH TP lost | Extra total FP | NonACH FP/TP | Review utilization |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| frozen_Phase4 | validation | 100/0 | 197/103 | 0/0 | 197/103 | 65.667% | 18.190% | 0 | 0 | undefined | 100.000% |
| frozen_Phase4 | validation | 90/10 | 175/95 | 0/30 | 175/125 | 58.333% | 16.159% | 22 | 22 | undefined | 100.000% |
| frozen_Phase4 | validation | 75/25 | 145/80 | 0/75 | 145/155 | 48.333% | 13.389% | 52 | 52 | undefined | 100.000% |
| November16_ensemble | validation | 100/0 | 197/103 | 0/0 | 197/103 | 65.667% | 18.190% | 0 | 0 | undefined | 100.000% |
| November16_ensemble | validation | 90/10 | 175/95 | 0/30 | 175/125 | 58.333% | 16.159% | 22 | 22 | undefined | 100.000% |
| November16_ensemble | validation | 75/25 | 145/80 | 0/75 | 145/155 | 48.333% | 13.389% | 52 | 52 | undefined | 100.000% |
| A_nonACH | validation | 100/0 | 197/103 | 0/0 | 197/103 | 65.667% | 18.190% | 0 | 0 | undefined | 100.000% |
| A_nonACH | validation | 90/10 | 175/95 | 0/30 | 175/125 | 58.333% | 16.159% | 22 | 22 | undefined | 100.000% |
| A_nonACH | validation | 75/25 | 145/80 | 0/75 | 145/155 | 48.333% | 13.389% | 52 | 52 | undefined | 100.000% |
| B_nonACH_weight3 | validation | 100/0 | 197/103 | 0/0 | 197/103 | 65.667% | 18.190% | 0 | 0 | undefined | 100.000% |
| B_nonACH_weight3 | validation | 90/10 | 175/95 | 0/30 | 175/125 | 58.333% | 16.159% | 22 | 22 | undefined | 100.000% |
| B_nonACH_weight3 | validation | 75/25 | 145/80 | 0/75 | 145/155 | 48.333% | 13.389% | 52 | 52 | undefined | 100.000% |
| frozen_Phase4 | historical | 100/0 | 536/156 | 0/0 | 536/156 | 77.457% | 29.827% | 0 | 0 | undefined | 62.909% |
| frozen_Phase4 | historical | 90/10 | 505/137 | 0/30 | 505/167 | 75.149% | 28.102% | 31 | 11 | undefined | 61.091% |
| frozen_Phase4 | historical | 75/25 | 450/112 | 0/75 | 450/187 | 70.644% | 25.042% | 86 | 31 | undefined | 57.909% |
| November16_ensemble | historical | 100/0 | 536/156 | 0/0 | 536/156 | 77.457% | 29.827% | 0 | 0 | undefined | 62.909% |
| November16_ensemble | historical | 90/10 | 505/137 | 0/30 | 505/167 | 75.149% | 28.102% | 31 | 11 | undefined | 61.091% |
| November16_ensemble | historical | 75/25 | 450/112 | 0/75 | 450/187 | 70.644% | 25.042% | 86 | 31 | undefined | 57.909% |
| A_nonACH | historical | 100/0 | 536/156 | 0/0 | 536/156 | 77.457% | 29.827% | 0 | 0 | undefined | 62.909% |
| A_nonACH | historical | 90/10 | 505/137 | 0/30 | 505/167 | 75.149% | 28.102% | 31 | 11 | undefined | 61.091% |
| A_nonACH | historical | 75/25 | 450/112 | 0/75 | 450/187 | 70.644% | 25.042% | 86 | 31 | undefined | 57.909% |
| B_nonACH_weight3 | historical | 100/0 | 536/156 | 0/0 | 536/156 | 77.457% | 29.827% | 0 | 0 | undefined | 62.909% |
| B_nonACH_weight3 | historical | 90/10 | 505/137 | 0/30 | 505/167 | 75.149% | 28.102% | 31 | 11 | undefined | 61.091% |
| B_nonACH_weight3 | historical | 75/25 | 450/112 | 0/75 | 450/187 | 70.644% | 25.042% | 86 | 31 | undefined | 57.909% |

All four tested nonACH scoring sources produced identical aggregate TP/FP counts at these capacities. Their actual admitted source rows need not be identical; each private admission trace and hash is retained. Independent prefix enumeration matched all 24 streaming admission masks. No additional nonACH true positives means FP per additional TP is undefined, not zero.

Utilization divides actual admissions by100 times the number of observed UTC days containing input transactions. It excludes calendar gaps with no input. Sparse late-cluster days and partial boundary days can make this unsuitable as a real staffing estimate. Daily transaction counts, admissions and group metrics remain in metrics.json.

## Ordinary-period outcomes

| Method | Allocation | Ordinary TP | Ordinary FP | Precision | Recall |
|---|---|---:|---:|---:|---:|
| frozen_Phase4 | 100/0 | 168 | 132 | 56.000% | 14.711% |
| frozen_Phase4 | 90/10 | 155 | 145 | 51.667% | 13.573% |
| frozen_Phase4 | 75/25 | 131 | 169 | 43.667% | 11.471% |
| November16_ensemble | 100/0 | 168 | 132 | 56.000% | 14.711% |
| November16_ensemble | 90/10 | 155 | 145 | 51.667% | 13.573% |
| November16_ensemble | 75/25 | 131 | 169 | 43.667% | 11.471% |
| A_nonACH | 100/0 | 168 | 132 | 56.000% | 14.711% |
| A_nonACH | 90/10 | 155 | 145 | 51.667% | 13.573% |
| A_nonACH | 75/25 | 131 | 169 | 43.667% | 11.471% |
| B_nonACH_weight3 | 100/0 | 168 | 132 | 56.000% | 14.711% |
| B_nonACH_weight3 | 90/10 | 155 | 145 | 51.667% | 13.573% |
| B_nonACH_weight3 | 75/25 | 131 | 169 | 43.667% | 11.471% |

## Selection and utility gate

Before new model historical scoring, validation required at least3 nonACH TP on at least2 UTC days, nonACH precision>=10%, combined TP no lower and combined FP no higher than100/0. This was a research utility criterion, not a relaxed release gate. No candidate qualified. allocation_lock.json chose frozen100/0. Historical diagnostics were not allowed to change that choice.

Historical100/0:536 ACH TP/156 FP, zero nonACH candidates.90/10:505 ACH TP/137 FP plus0 nonACH TP/30 FP;31 ACH TP lost and11 additional total FP.75/25:450 ACH TP/112 FP plus0 nonACH TP/75 FP;86 ACH TP lost and31 additional total FP. Keeping100/0 is the best supported tested allocation, while leaving nonACH detection unresolved.

![Allocation comparison](figures/allocation_tradeoff.png)

