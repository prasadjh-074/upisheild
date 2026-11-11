# AMLSim cross-generator evaluation

## Scope and protocol

This is a frozen, offline generalization check: the existing UPIShield event-time v1 and v3 models, their saved thresholds, and label-free rule/motif rankers were applied to IBM AMLSim `bank_mixed` transactions. No model was fitted, no feature or threshold was selected, and no release artifact was changed. Alert truth is read up front for schema/join integrity checks, but rankers, case grouping, ordering, and budget selection do not receive label, alert-ID, or alert-type arrays; metric labels are joined only after those selections are frozen.

Source: [AMLSim bank dataset README](https://github.com/IBM/AML-Data/blob/main/README.md) and [AMLSim project](https://github.com/IBM/AMLSim). Dataset archive SHA-256: `e36015be8c728dc0acdc437aa7ab494fdc24d3289c0090673b07de31ac12a5fa`.

## Dataset integrity

- 885,744 transactions across 720 timestamp groups and 720 UTC dates.
- 807 SAR transactions (0.091%) joined exactly to 100 pattern alert IDs.
- Pattern types: cycle (93 alert transactions; 20 patterns), gather_scatter (386 alert transactions; 50 patterns), scatter_gather (328 alert transactions; 30 patterns).
- Injected alert transaction spans are 9 days minimum, 20 days median, 28 days p90, and 29 days maximum; SAR transaction amounts range 1617.38–2996.94 (median 2665.72).
- Every AMLSim alert-member row matched one transaction ID and its account IDs, amount, type, and timestamp. No account-level aggregate feature file was used.

## Frozen-threshold results

| Model | Saved threshold | Candidates | Precision | Recall | AUPRC | Wilson 95% precision interval |
|---|---:|---:|---:|---:|---:|---:|
| event_time_v1 | 0.776283 | 0 | — | 0.00% | 0.01418 | — |
| event_time_v3 | 1 | 0 | — | 0.00% | 0.05791 | — |

A saved threshold of 1.0 is the existing v3 no-eligible-validation-threshold fallback; its zero-alert outcome is reported as saved. Capacity rankings are separate retrospective research views and do not change either threshold or release decision.

## Connected-case capacity comparison

Cases are grouped per UTC day by transitive sharing of a sender with sender or receiver with receiver, matching the project workload analysis. A case is ranked by its highest label-free transaction score; ties use earliest timestamp, source-row position, then stable event position. Daily budgets are 50, 100, 250, 500, 1,000, and 5,000 cases. Metrics count every candidate transaction inside selected cases, including unlabeled transactions.

| Method | Budget cases/day | Selected cases | Selected transactions | Precision | Recall | Pattern alerts any | Fully covered | Repeat alerts across days |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| two_signal_rules | 50 | 0 | 0 | — | 0.00% | 0/100 | 0/100 | 0 |
| two_signal_rules | 100 | 0 | 0 | — | 0.00% | 0/100 | 0/100 | 0 |
| two_signal_rules | 250 | 0 | 0 | — | 0.00% | 0/100 | 0/100 | 0 |
| two_signal_rules | 500 | 0 | 0 | — | 0.00% | 0/100 | 0/100 | 0 |
| two_signal_rules | 1,000 | 0 | 0 | — | 0.00% | 0/100 | 0/100 | 0 |
| two_signal_rules | 5,000 | 0 | 0 | — | 0.00% | 0/100 | 0/100 | 0 |
| one_signal_counterfactual | 50 | 7,052 | 8,197 | 0.72% | 7.31% | 27/100 | 0/100 | 14 |
| one_signal_counterfactual | 100 | 7,052 | 8,197 | 0.72% | 7.31% | 27/100 | 0/100 | 14 |
| one_signal_counterfactual | 250 | 7,052 | 8,197 | 0.72% | 7.31% | 27/100 | 0/100 | 14 |
| one_signal_counterfactual | 500 | 7,052 | 8,197 | 0.72% | 7.31% | 27/100 | 0/100 | 14 |
| one_signal_counterfactual | 1,000 | 7,052 | 8,197 | 0.72% | 7.31% | 27/100 | 0/100 | 14 |
| one_signal_counterfactual | 5,000 | 7,052 | 8,197 | 0.72% | 7.31% | 27/100 | 0/100 | 14 |
| motif_focused_signals | 50 | 7,052 | 8,197 | 0.72% | 7.31% | 27/100 | 0/100 | 14 |
| motif_focused_signals | 100 | 7,052 | 8,197 | 0.72% | 7.31% | 27/100 | 0/100 | 14 |
| motif_focused_signals | 250 | 7,052 | 8,197 | 0.72% | 7.31% | 27/100 | 0/100 | 14 |
| motif_focused_signals | 500 | 7,052 | 8,197 | 0.72% | 7.31% | 27/100 | 0/100 | 14 |
| motif_focused_signals | 1,000 | 7,052 | 8,197 | 0.72% | 7.31% | 27/100 | 0/100 | 14 |
| motif_focused_signals | 5,000 | 7,052 | 8,197 | 0.72% | 7.31% | 27/100 | 0/100 | 14 |
| event_time_v1_model_rank | 50 | 36,000 | 40,800 | 1.10% | 55.76% | 96/100 | 6/100 | 87 |
| event_time_v1_model_rank | 100 | 72,000 | 80,918 | 0.68% | 68.53% | 98/100 | 15/100 | 94 |
| event_time_v1_model_rank | 250 | 180,000 | 199,251 | 0.33% | 81.41% | 100/100 | 28/100 | 99 |
| event_time_v1_model_rank | 500 | 360,000 | 391,371 | 0.20% | 96.28% | 100/100 | 79/100 | 100 |
| event_time_v1_model_rank | 1,000 | 719,884 | 762,197 | 0.11% | 100.00% | 100/100 | 100/100 | 100 |
| event_time_v1_model_rank | 5,000 | 842,105 | 885,744 | 0.09% | 100.00% | 100/100 | 100/100 | 100 |
| event_time_v3_model_rank | 50 | 36,000 | 40,064 | 1.35% | 67.16% | 100/100 | 14/100 | 93 |
| event_time_v3_model_rank | 100 | 72,000 | 79,481 | 0.92% | 90.21% | 100/100 | 51/100 | 100 |
| event_time_v3_model_rank | 250 | 180,000 | 196,933 | 0.41% | 100.00% | 100/100 | 100/100 | 100 |
| event_time_v3_model_rank | 500 | 360,000 | 389,567 | 0.21% | 100.00% | 100/100 | 100/100 | 100 |
| event_time_v3_model_rank | 1,000 | 719,884 | 761,134 | 0.11% | 100.00% | 100/100 | 100/100 | 100 |
| event_time_v3_model_rank | 5,000 | 842,105 | 885,744 | 0.09% | 100.00% | 100/100 | 100/100 | 100 |

### Frozen ranking AUPRC

| Method | AUPRC | Lift over AMLSim SAR prevalence |
|---|---:|---:|
| two_signal_rules | 0.00091 | 1.0× |
| one_signal_counterfactual | 0.00147 | 1.6× |
| motif_focused_signals | 0.00147 | 1.6× |
| event_time_v1_model_rank | 0.01418 | 15.6× |
| event_time_v3_model_rank | 0.05791 | 63.6× |

Repeat-alert workload is a post-hoc label diagnostic: it counts pattern alert IDs whose selected transaction members span multiple UTC review days. It did not affect candidate ranking. The one-signal and motif-focused methods have fewer than 50 eligible cases on most days, so larger budgets may select all available rule cases without using the full budget.

## Decision and limits

The two-signal baseline emitted no candidates, so its transaction precision is undefined and a precision-preserving comparison cannot be claimed. The one-signal counterfactual emitted candidates but had low precision; temporal cycle/chain detection emitted no codes on this dataset. The frozen ML score rankings recovered more injected AMLSim pattern transactions at larger review budgets, but transaction precision stayed far below the project's release gate. Keep release manual_review_only.

Observed pattern alert transactions span 9–29 days (median 20 days), but the bounded temporal cycle/chain search is limited to 24 hours and five hops. It cannot reconstruct these full injected structures as single bounded paths; zero temporal codes therefore do not mean this dataset lacked cycle alerts. The AMLSim pattern recipes configure transfer amounts at 2,700–3,000, another scale difference from UPIShield's pass-through rule.

AMLSim is synthetic and this archive injects only cycle, scatter-gather, and gather-scatter patterns. These results test transfer across generators, not real-world AML performance, and cannot validate fan-in/out/pass-through coverage beyond what this benchmark contains. Model probability calibration can shift across generators; threshold-free capacity rankings are not a deployment threshold. No independent real-world confirmation was obtained.

The event-time v1 model uses its frozen 7-day legacy feature contract; event-time v3 uses its frozen 24-hour corrected distinct-peer contract. The model feature arrays contain only the 12 declared transaction/graph features. Timestamp, row position, transaction/account/alert IDs, pattern type, and SAR label are excluded. Alert membership and SAR fields are present in the source fixture, but are not inputs to model scoring, signal generation, case grouping, ranking, or budget selection.

## Files and reproducibility

- `report.json`: machine-readable metrics and protocol.
- `capacity_summary.csv`: method/budget aggregate results.
- `capacity_by_day.csv`: per-UTC-day selected-case workload.
- `coverage_by_pattern.csv`: cycle/scatter-gather/gather-scatter coverage.
- `fixed_threshold_metrics.csv`: frozen-threshold model metrics.
- `rankings.svg` and `precision.svg`: capacity curves.
- `candidate_spec.json`: frozen rankers, model hashes, thresholds, and budgets.
- `hash_ledger.json`: inputs, generated outputs, and protected artifact hashes before/after.
- `work/`: normalized input and generated features/signals; not required for report review.

Re-run from the repository root in a fresh output folder:

```sh
venv/bin/python event_time_v3/causal_transaction_attribute_ablation/amlsim_cross_generator/run_study.py \
  --archive event_time_v3/causal_transaction_attribute_ablation/amlsim_cross_generator/input/amlsim_banks_v2.1.zip \
  --out-dir event_time_v3/causal_transaction_attribute_ablation/amlsim_cross_generator/results/reproduction_01
```
