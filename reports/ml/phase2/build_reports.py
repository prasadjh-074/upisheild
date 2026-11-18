from pathlib import Path
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
OUT=Path(__file__).resolve().parent
x=json.loads((OUT/'audit_evidence.json').read_text());b=x['baseline_reproduction'];g=x['generation_metadata'];c=x['currency_dev_only']

def pct(n):return f'{n*100:.4f}%'
def tab(headers,rows):return '\n'.join(['| '+' | '.join(headers)+' |','| '+' | '.join(['---']*len(headers))+' |']+['| '+' | '.join(map(str,r))+' |' for r in rows])
rows=[[s,v['rows'],v['positives'],pct(v['prevalence']),v['alerts'],v['tp'],v['fp'],v['fn'],pct(v['precision']),pct(v['recall']),pct(v['f1']),f"{v['average_precision']:.6f}",f"{v['roc_auc']:.6f}",f"{v['fp_per_1000']:.6f}"] for s,v in b.items()]
base=tab(['Split','Rows','Positives','Prevalence','Alerts','TP','FP','FN','Precision','Recall','F1','AP','ROC-AUC','FP / 1000'],rows)
(OUT/'baseline_comparison.md').write_text('# Frozen baseline reproduction\n\n'+base+'\n\nThe existing model was loaded without fitting and evaluated at its unchanged saved threshold. Validation/test precision, recall, candidate count and TP reproduce the saved manifest. Full confusion matrices including TN appear in `audit_evidence.json`. Training metrics are in-sample descriptions. Historical test is diagnostic only.\n\n'+tab(['Comparison candidate','Status'],[['Existing v1 LightGBM','Reproduced in this phase'],['Logistic Regression','Not run — integrity gate closed'],['Class-weighted Random Forest','Not run — integrity gate closed'],['XGBoost','Not run — integrity gate closed'],['New LightGBM','Not run — integrity gate closed'],['Existing corrected v3','Prior experiment; not rerun or selected using historical test']])+'\n\nExisting v3 previously reported validation AP 0.02228 and historical-test AP 0.03519; this is cited from `event_time_v3/README.md`, not a fresh measurement or controlled single-feature comparison. No target was met or promoted by this audit.\n')
capacity=[]
for s,v in b.items():
 for k,z in v['precision_recall_at_k_split_total'].items():capacity.append([s,'whole split',k,z['selected'],z['tp'],pct(z['precision']),pct(z['recall']),'—','—'])
 for k,z in v['daily_top_k'].items():capacity.append([s,'per UTC day',k,z['selected_transactions'],z['tp'],pct(z['precision']),pct(z['recall']),pct(z['random_within_day_expected_precision']),pct(z['random_within_day_expected_recall'])])
lat=x['latency']
(OUT/'precision_recall_analysis.md').write_text('# Frozen baseline PR and capacity analysis\n\n'+tab(['Split','Budget unit','K','Selected transactions','TP','Precision','Recall','Random/day expected precision','Random/day expected recall'],capacity)+'\n\nBudgets are transaction alerts, not connected review cases. Daily top-K is retrospective ranking at day close, using the full day of scores; it is not a validated causal live admission policy. The tiny high-prevalence late days make a day quota sample a much more label-dense population than global top-K. These daily figures must not be advertised as a model improvement or satisfaction of the independent confirmation objectives. The JSON also reports expected performance of random selection within each day to separate quota effects from score quality. Full-split ranking ties follow event-time order; daily ties use detection timestamp then source row. These offline rankings use scores only, never labels; their realized performance is descriptive. Historical-test capacities must not choose thresholds. No new validation threshold was selected during the audit. A top-K policy always returning K may select scores below the saved alert threshold, so it is not the deployed alert policy.\n\nInference measurement: '+json.dumps(lat,indent=2)+'\n\nBatch p99 is not API p99 or single-transaction latency. Amortized batch time is not a single-request timing guarantee. Fifty fixed 1,024-row batches were measured after warmup, single-thread, excluding file IO, HTTP, graph computation and browser rendering.\n\nThe figure uses 2,000 curve-index samples per split for display; AP is computed from all scores. Do not estimate exact AP by integrating the displayed line. Historical test is diagnostic only.\n\n![PR curve](baseline_precision_recall.png)\n')
shift=tab(['Segment','Rows','Positives','Prevalence','Alerts','TP','Precision','Recall','AP'],[[s,v['rows'],v['positives'],pct(v['prevalence']),v['alerts'],v['tp'],pct(v['precision']),pct(v['recall']),f"{v['average_precision']:.6f}"] for s,v in x['late_period_scoring_diagnostic'].items()])
(OUT/'dataset_shift_investigation.md').write_text('# Sparse late-period investigation\n\n'+shift+'\n\nThis fixed September 11 UTC cutoff describes the EDA finding; it was not optimized to improve metrics. All rows remain in the headline baseline. The late subset has 1,108 rows and 655 positive labels, whereas Sep 1–10 has 5,077,237 rows and 4,522 positive labels. The late tail is 0.0218% of rows but 12.65% of all positives. Overall test metrics therefore mix a large low-prevalence population with a tiny high-prevalence tail. The tail can distort intuitive claims about a stable chronological test population, but does not invalidate the arithmetic of the original full test.\n\nExact 11-field joins matched '+str(g['tail_pattern_records_exact_raw_join'])+' supplied pattern records to late raw rows. Counts by attempt type: '+json.dumps(g['tail_pattern_types'],sort_keys=True)+'. These counts describe pattern-file records, not independent human cases or proof that all labels are explained.\n\nThe local pattern file supplies attempt type/hop annotations. Original generator settings, normal-activity horizon, seed and scenario insertion policy were not identified. A normal-activity horizon ending before some laundering attempts is a plausible explanation, not an established finding. No dates, labels or difficult examples were removed. Obtain generator metadata and independent compatible time coverage before claiming generalization. Do not engineer a date shortcut from this already examined tail.\n')
(OUT/'recommendations.md').write_text('''# Next phase and stop criteria

1. Keep the saved v1 baseline as a historical reference. Freeze a schema identifier binding feature order, graph window, expiration policy, current-event timing, peer/count semantics, currency keys and float conversion to each model.
2. Start from the existing corrected v3 walker, which already expires at group start. Do not repeat its combined correction as a new experiment. Preserve the legacy implementation for reproduction.
3. Resolve currency-free monetary pooling before training. Historical monetary state must be keyed by account and currency. Use paid/payment units for outgoing state and received/receiving units for incoming state. No invented FX conversion; topology/count signals may remain currency-independent if documented.
4. Establish the scoring boundary (recorded transaction versus payment initiation); exclude settled received fields if unavailable at prediction time. Add currency separation, schema-swap rejection, zero-denominator, and unknown-category fixtures to the new isolated pipeline before emitting features.
5. Prespecify a small training/validation ablation and candidate set using `experiment_configurations.json`. Report PR-AUC, confusion matrices and review capacities on identical full populations. Retain all difficult examples. Release gates and manual review remain unchanged.
6. Treat all old test/confirmation studies as development diagnostics. Reserve a genuinely new labeled window or independent compatible dataset for confirmation. Do not use AI reviews as labels. Human adjudication is distinct from benchmark labels.

Aspirational precision/recall/F1 of 20% and stretch precision/recall 40% are research goals. No new attainment is claimed. A completed audit is not evidence of improved model performance.

Audit scope limitations: no original generator configuration was available; fresh model comparisons, new causal feature dataset, currency-separation implementation/tests and isolated ablations are deferred. Full endpoint identity encoding was not independently rebuilt in this audit. Latency measured here covers batched model inference only. No production deployment, review pilot, commit or GitHub push was performed.
''')
report=f'''# Phase 2 pipeline audit

Branch: `experiment/ml-phase2-audit-20261111`. Audit gate: **closed; new model optimization stopped** under the requested integrity stop condition. Zero new models trained; no new feature dataset generated.

## Verified findings

1. **Legacy expiration defect reproduced.** V1 derives timestamp-group features before expiration advances; after an idle gap, past events outside the configured window can still contribute. The real Go fixture emits 10 legacy inbound units versus 0 in corrected v3. This is stale historical state, not future-event leakage.
2. **Window and degree names are misleading.** V1 uses 604,800 seconds despite `24h` names. Its degree columns count active transfer edges, including repeat peers. V3 already uses 86,400 seconds, distinct peers and pre-group expiration. This correction predates this audit.
3. **Currency context is lost in graph sums.** The cleaned file drops currency fields; `CompactTx` stores one amount with no unit. Raw fields include paid/received amounts, payment/receiving currencies, and format. Development data contains **{c['nodes_with_multiple_currencies']:,} account nodes using multiple currencies out of {c['account_nodes']:,} observed nodes**. Existing monetary sums/ratios cannot be interpreted as conserved common-currency funds. No FX rates were invented.
4. **No observed mismatch in the frozen artifact scorer.** Saved v1 CSV ordering, manifest, model and float32 conversion remain paired, and Go/Python parity passes. The source-order live streamer is a different post-ingest pipeline; swapping v1/v3/root models across these paths without an explicit schema contract would be unsafe. The model stores `Column_i` names, so the hashed manifest is the feature-order authority.
5. **Temporal ordering/isolation checks passed.** All 5,078,345 mapped rows are ordered deterministically, source positions are a permutation, labels/timestamps align, and split groups stay intact. Existing tests and new audit fixtures cover equal-time isolation, future noninterference, determinism and inclusive lower window boundaries. No future-feature leakage was demonstrated.
6. **Late label regime confirmed descriptively.** Sep 11–18 contains 655 positives in 1,108 rows. {g['tail_pattern_records_exact_raw_join']} supplied pattern records joined exactly to late raw transactions. Pattern annotations exist; original generator configuration was not located. A scenario/horizon explanation remains a hypothesis.
7. **Frozen baseline reproduced.** Saved validation/test precision, recall, candidate and TP counts agree with the manifest. This reproduces scoring, not stochastic retraining. No historical-test information selected a new threshold or feature.

## Measured baseline

{base}

## Acceptance and release

The existing test operating point fails the 20% precision/recall/F1 objectives; no claim is made about whether a corrected future model can attain them. Test remains historical diagnostic evidence. Validation's original threshold rested on 11 candidates and does not satisfy the later hardened minimum-50/Wilson policy. No threshold was changed.

All four release documents remain `manual_review_only` with automated actions false (see `release_checks.json`, including v2). AI review files were not read as labels. Production application and training scripts were only inspected. The hash ledger confirms **{len(x['integrity']['protected_hashes_before'])} inputs/code/artifacts unchanged** before/after this audit.

## Deliverables and phase status

- Phase A: completed with reproducible evidence in `audit_evidence.json` and `temporal_test_evidence.txt`.
- Feature-window findings: `feature_window_consistency.md`.
- Temporal audit: `temporal_leakage_audit.md`.
- Dataset shift: `dataset_shift_investigation.md`.
- Phase B: contract specified in `feature_engineering_spec.md`; implementation and currency tests deferred by the integrity gate.
- Phase C: frozen baseline reproduced; fresh LR/RF/XGBoost/LightGBM comparisons deferred, explicitly listed in `baseline_comparison.md`.
- Phase D: baseline metrics/capacities/latency and PR figure in `precision_recall_analysis.md`; no new operating policy deployed.
- Phase E: goals preserved, not guaranteed or relaxed.
- Phase F: `experiment_configurations.json`, `feature_ablation_results.md`, `recommendations.md` and this report document completed/deferred work honestly.

Reproduce with the existing Python environments: `venv/bin/python reports/ml/phase2/reproduce_audit.py`; `.venv-ml-tools/bin/python reports/ml/phase2/build_reports.py`; `go test -count=1 -v ./reports/ml/phase2 ./internal/eventtime ./cmd/eventtime`. Neither Python command calls model fitting. Original EDA/source data are preserved. New reports may be regenerated only inside this phase2 directory.
'''
(OUT/'pipeline_audit.md').write_text(report)
for s,cv in x['pr_curves'].items():plt.plot(cv['recall'],cv['precision'],label=f'{s}: AP={b[s]["average_precision"]:.4f}')
plt.xlabel('Recall');plt.ylabel('Precision');plt.title('Sampled PR curves; exact AP in legend');plt.legend();plt.tight_layout();plt.savefig(OUT/'baseline_precision_recall.png');plt.close()
print('Generated audit, baseline, shift, PR and recommendation reports.')
