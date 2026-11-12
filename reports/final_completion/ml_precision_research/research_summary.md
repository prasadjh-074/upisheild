# ML precision research — 12 November 2026

**Decision: REJECT a new replacement or shadow advancement under the predeclared improvement gate.** Preserve the research findings. No experimental model is integrated, deployed or promoted. All existing manual-review-only releases and the completed academic submission are preserved.

Historical data and pattern labels were previously examined. These are development diagnostics, not independent confirmation. The prediction is a transaction-label risk score attached to the sender at event time; it is not an adjudicated account probability. Case budgets count new connected-case admission slots, while precision/recall use original transaction labels. No adjudicated case precision is available.

## What was executed

Two full causal feature replays of 5,078,345 transactions; four controlled LightGBM fits; two validation-only hybrid checks; locked selection; retrospective segment, format, currency, calibration, delay and causal 25/50/100/200-case/day evaluations; independent raw ordering checks; Python/Go encoded-inference parity and resource measurements; baseline Redis/API/SSE regression fixture.

## Main findings

1. Selected A_corrected_context reproduces the frozen Phase 4 model's metrics: validation precision 64.54%, recall 43.03%, F1 0.516343490, AP 0.465966363, threshold 0.095369530077729733. Historical precision 66.89%, recall 50.47%, AP 0.553963275. This is replication, not a new gain. The preserved Phase6 100-alert/day record already has168 ordinary TP; the zero-ordinary-TP premise does not apply to this frozen model/cohort.
2. Motif additions improve B's validation precision from 35.93% to 45.75%; AP increases from 0.221688523 to 0.239641486. Recall falls slightly. Neither beats the frozen contextual model. Weight 3 and rule hybrids do not solve this.
3. Selected ordinary historical precision 53.33%, recall 42.03%. All four trained candidates identify zero of the 144 historical non-ACH positives at their locked cuts. Rules identify some non-ACH positives with an excessive false-positive workload.
4. At 100 **cases**/day, selected A admits 744 TP and 195 FP: precision 79.23%, recall 41.40%. Ordinary: 317 TP / 166 FP, precision 65.63%, recall 27.76%. This does not equal 100 individual alerts/day; see alerts_vs_cases.json.
5. Official IBM AMLworld data are structurally compatible but known local variants are already examined and share synthetic generation mechanisms. SynthAML has alert-level outcomes and no compatible sender/receiver graph. No independent evaluation was executed or fabricated.
6. New inference is isolated and accepts encoded vectors only. It does not establish a shared causal live preprocessing pipeline, bounded account-state memory or timeout isolation. It is not shadow integration.

## Why the original rules are weak

The full corrected Phase 1 ledger has 178,749 account-candidate records and 178,132 unique flagged transactions, 264 true-positive transactions: 0.1482% transaction precision / 5.0995% recall. Broad graph patterns are common in benign activity; low prevalence overwhelms them. This whole-ledger number is not a matched-window ML comparison; comparison_table.md provides one. Account, transaction and case units must remain separate.

## Next evidence required

Obtain an authorized, prospectively frozen compatible ledger with original transaction labels, currency provenance and sufficient non-ACH positives across genuinely new scenarios. Validate the untouched threshold and causal queues before further integration work. Do not keep tuning against this historical test. Preserve no-review-label and no-financial-action constraints.
