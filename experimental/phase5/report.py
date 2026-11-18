"""Render frozen validation evidence; no model fitting or tuning."""
from pathlib import Path
import json,csv,statistics,hashlib
from collections import defaultdict
from datetime import datetime,timezone
import numpy as np
import polars as pl
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'reports/ml/phase5'
def pct(x):return '—' if x is None else f'{100*x:.2f}%'
def prevalence(x):return '—' if x is None else f'{100*x:.5f}%'
def table(head,rows):return '\n'.join(['| '+' | '.join(head)+' |','| '+' | '.join(['---']*len(head))+' |']+['| '+' | '.join(str(v).replace('|','/') for v in row)+' |' for row in rows])
def main():
 freeze=json.loads((OUT/'frozen_model_manifest.json').read_text());gen=json.loads((OUT/'generalization_diagnostic_metrics.json').read_text());shortcut=json.loads((OUT/'shortcut_diagnostics.json').read_text());patterns=json.loads((OUT/'known_pattern_diagnostics.json').read_text());queue=json.loads((OUT/'causal_review_queue.json').read_text());verify=json.loads((OUT/'verification_evidence.json').read_text());phase4=json.loads((ROOT/'reports/ml/phase4/error_analysis.json').read_text());pop=gen['populations'];threshold=freeze['threshold']
 li=json.loads((ROOT/'event_time_v3/causal_transaction_attribute_ablation/confirmation_20261105/confirmation_report.json').read_text())['source'];amlpath=ROOT/'event_time_v3/causal_transaction_attribute_ablation/amlsim_cross_generator/results/run_20261106/dataset_manifest.json';aml=json.loads(amlpath.read_text());amldata=pl.read_csv(amlpath.parent/'work/amlsim_transactions.csv',columns=['from_id','to_id']);amlaccounts=len(np.union1d(amldata['from_id'].to_numpy(),amldata['to_id'].to_numpy()))
 availability=[{'source':'HI-Small full known history','rows':5078345,'positives':5177,'prevalence':5177/5078345,'accounts':515088,'schema':'11 raw fields; complete frozen 83-feature mapping','currency':'15 native currencies','time':'2022-09-01 through 2022-09-18; no supplied later extension','scenarios':'8 supplied types; every test type occurs in train','status':'already examined repeatedly; no independent confirmation'}, {'source':'LI-Small local raw/clean','rows':li['raw_rows'],'positives':li['label_counts']['1'],'prevalence':li['label_counts']['1']/li['raw_rows'],'accounts':li['unique_account_ids'],'schema':'same 11 raw fields exist in Downloads; cleaned table alone loses context','currency':'raw currency fields exist; new frozen-model input mapping not executed','time':datetime.fromtimestamp(li['min_timestamp'],timezone.utc).strftime('%Y-%m-%d')+' through '+datetime.fromtimestamp(li['max_timestamp'],timezone.utc).strftime('%Y-%m-%d'),'scenarios':'same synthetic virtual-world family; overlap not independently cleared','status':'labels used in Nov5 confirmation/development; not untouched'}, {'source':'AMLSim bank_mixed v2.1 local benchmark','rows':aml['transaction_rows'],'positives':aml['sar_transaction_rows'],'prevalence':aml['sar_prevalence'],'accounts':amlaccounts,'schema':'local normalized table has 5 fields; currency/format/received-side contract not established','currency':'not present in normalized file; must not invent units/FX','time':'2017-01-01 to '+datetime.fromtimestamp(aml['timestamp_end_epoch'],timezone.utc).strftime('%Y-%m-%d')+' in prior normalization; coarse step convention','scenarios':'cycle, gather_scatter, scatter_gather; 100 configured attempts','status':'already used in Nov6 cross-generator study; not untouched'}]
 (OUT/'independent_data_inventory.json').write_text(json.dumps({'independent_evaluation_performed':False,'available_qualifying_untouched_local_sources':0,'local_sources':availability,'reviewed_primary_sources':['https://github.com/IBM/AML-Data/blob/main/README.md','https://github.com/IBM/AMLSim/blob/master/paramFiles/schema.json','https://github.com/MITIBMxGraph/Elliptic2','https://arxiv.org/abs/2404.19109']},indent=2)+'\n')
 (OUT/'independent_data_assessment.md').write_text('''# Independent-data availability assessment

**No qualifying untouched compatible dataset/window was identified or evaluated.** This is a limit of the supplied data and assessed compatibility/provenance, not a claim that no independent dataset exists anywhere. No random historical subset, different split of known patterns, or reused confirmation file was relabeled independent.

'''+table(['Source','Rows','Positive labels','Prevalence','Account population','Disposition'],[[r['source'],r['rows'],r['positives'],prevalence(r['prevalence']),r['accounts'],r['status']] for r in availability])+'''\n\n'''+ '\n\n'.join(f"**{r['source']}** — schema: {r['schema']}. Currency: {r['currency']}. Time: {r['time']}. Scenarios: {r['scenarios']}." for r in availability)+'''

Numeric account IDs are local encodings, so equal HI/LI numeric IDs do not establish shared identity and different values do not establish disjointness. Bank/account source keys and scenario membership must be checked before any external independence claim. The available LI account metadata is not a new transaction-label population. No supplied later HI period exists beyond the already examined final timestamp.

Primary-source review on 2026-11-11:

- [IBM AML-Data](https://github.com/IBM/AML-Data/blob/main/README.md) describes synthetic virtual-world transactions and transaction-level laundering tags. Other public sizes/scenarios may be useful candidates, but no new file was acquired and cleared for account/scenario duplication or prior exposure here. Same generator is not evidence of real-world independence.
- [AMLSim schema](https://github.com/IBM/AMLSim/blob/master/paramFiles/schema.json) is a separate simulator interface. Newly generated documented seeds might support an external synthetic transport study, but the previously used normalized local file is not fresh, and its frozen feature/target compatibility must not be assumed.
- [Elliptic2 official repository](https://github.com/MITIBMxGraph/Elliptic2) and [paper](https://arxiv.org/abs/2404.19109) concern labeled Bitcoin subgraphs. This differs from the frozen ledger-transaction prediction unit and input contract. Subgraph labels must not be broadcast to transaction rows or missing currency/format fields fabricated to produce a score.

No independent precision, recall, F1 or AP is reported. New compatible data must be genuinely unexamined, have documented sampling/labels and prediction-time field availability, and undergo a prospective locked evaluation.
''')
 metrics_rows=[[name,m['rows'],m.get('positives',0),prevalence(m.get('prevalence')),m.get('alerts',0),pct(m.get('precision')),pct(m.get('recall')),pct(m.get('f1')),f"{m['average_precision']:.6f}" if m.get('average_precision') is not None else '—',pct(m.get('alert_rate')),f"{m['fp_per_1000']:.6f}" if 'fp_per_1000' in m else '—'] for name,m in pop.items()]
 (OUT/'generalization_evaluation.md').write_text('# Generalization evaluation status\n\n**Independent generalization: not established. No independent-data evaluation was performed.** The measurements below reproduce the frozen model on already known development/history at the unchanged threshold.\n\n'+table(['Known population','Rows','Positives','Prevalence','Alerts','Precision','Recall','F1','AP','Alert rate','FP / 1000'],metrics_rows)+'\n\n'+table(['Known supplied pattern type','Type occurs in training','Listed test positives','Detected','Conditional recall'],[[r['type'],r['present_in_training_records'],r['test_listed_positive_rows'],r['detected_listed_rows'],pct(r['conditional_recall'])] for r in patterns['by_type']])+f"\n\nAll {len(patterns['train_pattern_types'])} test pattern types also occur in training; there is no unseen-type test. There are {patterns['test_attempts_without_listed_train_rows']} test attempt IDs without listed training rows, but these same-source scenario records were already examined and cannot establish independent pattern generalization. Attempt coverage is in `known_pattern_diagnostics.json`.\n\nExact joins cover 3,209 listed pattern transactions, not all 5,177 labels. Pattern membership enumerates positives only: precision/AP by pattern are not identifiable without an assigned negative population, so they are intentionally null. Conditional recall is legitimate within the listed positive denominator. An attempt with all its listed test rows flagged is not necessarily a fully detected ring across its whole history.\n\nCurrency, receiving currency, payment format and per-day metrics with counts/prevalence appear in `generalization_diagnostic_metrics.json`; they remain diagnostics, not independent confirmation. The selected artifact reproduced 200 saved prediction rows within absolute tolerance 1e-12. The model was not fitted, altered or retuned.\n")
 aggregate=defaultdict(list)
 for r in shortcut['group_permutations']:aggregate[(r['population'],r['group'])].append(r)
 permrows=[]
 for (population,group),items in aggregate.items():permrows.append([population,group,items[0]['strata'],f"{items[0]['baseline_ap']:.6f}",f"{statistics.mean(r['permuted_ap'] for r in items):.6f}",f"{statistics.mean(r['ap_drop'] for r in items):.6f}",len(items)])
 formatstats=gen['by_currency_and_format']['historical_test']['PaymentFormat'];nonach=[r for r in formatstats if r['PaymentFormat']!='ACH'];miss=sum(r['positives'] for r in nonach);alerts=sum(r['alerts'] for r in nonach);top=shortcut['importance'][:15];formatshare=sum(r['gain_share'] for r in shortcut['importance'] if r['source_feature']=='PaymentFormat')
 (OUT/'shortcut_learning_investigation.md').write_text(f'''# Frozen-model shortcut investigation

**Material transaction-format dependence is present; broad unseen-pattern robustness is not established.** PaymentFormat contributes {100*formatshare:.2f}% of aggregate training split gain. All {pop['historical_test']['alerts']} historical test alerts and all {pop['historical_test']['tp']} true positives are ACH at the fixed threshold. The {miss} positives in other formats receive {alerts} alerts. This is a coverage gap, not proof that non-ACH laundering is impossible.

{table(['Format','Rows','Positives','Prevalence','Alerts','TP','FP','Precision','Recall','AP'],[[r['PaymentFormat'],r['rows'],r['positives'],prevalence(r['prevalence']),r['alerts'],r['tp'],r['fp'],pct(r['precision']),pct(r['recall']),f"{r['average_precision']:.6f}" if r['average_precision'] is not None else '—'] for r in formatstats])}

Grouped permutation results (fixed seeds 42/43, no label-conditioned shuffling):

{table(['Known population','Permuted block','Strata','Baseline AP','Mean perturbed AP','Mean AP drop','Repeats'],permrows)}

Format permutation on ordinary historical rows preserves UTC-day and paid/receiving-currency strata, yet AP falls from about 0.419 to 0.026. History blocks also matter substantially. Phase4's fixed-family ablation showed basic context AP 0.050 versus all-feature validation AP 0.466, so the evidence does not support calling the model purely a format-only classifier. It appears to learn format-conditioned historical behavior in this synthetic benchmark.

**Interpretation limits:** gain and permutation dependence are not causal explanations or proof of genuine criminal intent. Correlated/coupled features mean block drops are not additive; jointly perturbing one family can break realistic cross-family relationships. Currency-identity permutation deliberately creates unit/context mismatches and is stress-only. These are offline interventions, may exchange features across times within a stratum, and must never become causal production features or a fabricated validation dataset. Two repeats describe sensitivity, not a formal confidence interval.

{table(['Source feature','Training gain share'],[[r['source_feature'],pct(r['gain_share'])] for r in top])}

Timestamp, account identifiers, row positions, label, split and scenario identity are absent from model inputs. This rules out direct use, not every indirect shortcut: history/cold-start statistics and observed payment format can reflect generator construction. The sparse tail has 59.12% prevalence and substantially better AP than ordinary periods; it boosts pooled scores and cannot establish a stable future distribution. Most evaluation endpoints also occur in training; the Phase4 unseen-endpoint subset has only 70 positives and is not an independent dataset.

No feature removal, threshold change or retraining followed these diagnostics. A future revised model would require a new development cycle and fresh sequestered confirmation.
''')
 qrows=[];delays=[]
 for row in queue['rows']:
  cap='unlimited' if row['daily_capacity'] is None else row['daily_capacity'];d=row['delay'];qrows.append([cap,row['selected_alerts'],row['tp'],row['fp'],pct(row['precision']),pct(row['recall']),f"{row['false_positive_per_1000_transactions']:.6f}"]);delays.append([cap,d['incident_sender_accounts'],d['accounts_with_correct_flag'],d['accounts_right_censored_without_correct_flag'],pct(d['detected_fraction']),d['median_seconds_detected_only'],d['p90_seconds_detected_only'],d['zero_delay_accounts']])
 (OUT/'review_capacity_analysis.md').write_text('''# Causal manual-review capacity evaluation

These queues use original historical-test rows in event-time/source order, fixed threshold and first-K admission per UTC day. They never sort by future scores, refill below threshold or use labels to admit candidates. All history still updates regardless of queue admission. Capacities were predefined comparison points and are not operationally approved limits. The unit is candidate transactions, not connected cases or completed analyst decisions.

'''+table(['Daily cap','Alerts admitted','TP','FP','Precision','Recall','FP / 1000 original transactions'],qrows)+'''

Daily TP/FP and alert counts appear in `causal_daily_alerts.csv` and `causal_review_queue.json`. Populations remain unrebalanced; partial boundary days and the sparse tail remain included. Do not substitute retrospective daily top-K for this causal queue or infer production throughput from it.

Simulated account detection delay:

'''+table(['Cap','Incident sender accounts','Correctly flagged','Right-censored','Coverage','Detected-only median s','Detected-only p90 s','Zero-delay accounts'],delays)+'''

The incident cohort consists of 1,089 sender accounts whose first-ever laundering-labeled row occurs inside the historical test; prior history was checked across all source labels. Delays start at that first label timestamp and count only an admitted, correctly labeled sender alert at or after onset. Pre-onset flags and false candidates receive no correct-detection credit. Transaction precision/recall still includes every test row; the incident-account cohort applies only to delay analysis.

Zero median/p90 among detected accounts is **not universal instant detection**. Unlimited admission detects 494/1,089 incident accounts and leaves 595 right-censored; most detected accounts flag on the onset transaction. At cap 100, 281 are detected and 808 remain censored. Conditional quantiles conceal these misses unless coverage is shown.

Delay is an optimistic event-time simulation assuming the completed ledger record is immediately available at its stored timestamp. The source lacks actual arrival, settlement-availability and analyst-completion timestamps. Therefore real serving latency, queue waiting time, human review completion and actual time-to-flag are unmeasured. These results cannot support “blocked before transfer” or “caught every mule within seconds” claims. No API, dashboard or financial action was invoked.
''')
 (OUT/'model_limitations.md').write_text('''# Model limitations

- No compatible untouched confirmation dataset/window was evaluated; no independent unseen-pattern generalization claim is supported.
- All eight supplied test pattern families occur in training. Different attempt IDs under the same previously analyzed generator are not independent families or a fresh holdout.
- Strong ACH dependence: every historical test alert is ACH, and 144 positive transactions in other formats are missed at the frozen threshold. Format dependence can be predictive context and a synthetic artifact; causal relevance is unresolved.
- History blocks add benchmark information, but permutation interventions can leave the data manifold. Importance measures do not establish causality or real criminal intent.
- Synthetic scenario templates, restricted amount ranges and sparse late-period prevalence can create shortcuts. The tail must not be dropped or used as the sole headline result.
- Account identity fields are excluded, but most evaluation endpoints already appear in training. New-entity performance has limited support and is not an external cohort.
- Pattern annotations cover only 3,209 of 5,177 positives and enumerate no pattern-specific negative population. Pattern precision/AP cannot be honestly reconstructed.
- Currency and format shifts require documented compatibility. Absent received amounts, native units or timestamp granularity must not be filled using invented FX or schema assumptions.
- Scoring requires completed observed ledger transactions, including received-side context. Payment-initiation use is outside the frozen schema.
- Causal candidate queues do not measure analyst workload in connected cases, actual review service time or human adjudication quality. Simulated delay assumes immediate record availability and is heavily censored.
- The frozen experimental threshold optimizes validation F1; it is not the release promotion policy and does not authorize automatic financial actions.
''')
 (OUT/'release_recommendation.md').write_text('''# Release recommendation

**Do not promote the Phase4 experimental model to production. Keep it development-only/manual-review-only.** The model has reproducible known-benchmark detection signal, but independent generalization to unseen laundering families or real-world traffic is not established. No artifact, threshold, policy or application was changed.

Minimum evidence before a release proposal:

1. Preserve the frozen model/preprocessing/schema/threshold hashes already recorded. Define the target and review policy before observing confirmation outcomes.
2. Obtain a genuinely untouched, compatible later window or independent dataset, with documented entity/scenario overlap checks, native currencies, timestamp/availability conventions, sampling policy and trustworthy transaction labels. Do not reuse HI/LI/AMLSim records already examined or turn AI opinions into labels.
3. Include ordinary traffic, non-ACH positives, multiple currencies, new entities and genuinely new or independently sourced scenarios. Evaluate the original negative population. As a planning floor, aim for at least 200 independently confirmed positive transactions and 200 above-threshold candidates, with support per subgroup; this is a precision-of-estimation target, not a guarantee or a replacement gate. More data may be required for rare patterns and tight intervals.
4. Supply real pre-window history where available to derive 24h features; keep all scored-window rows, including cold starts. Any warm-up convention must be prospectively fixed, not used to discard hard examples.
5. Score exactly once with the frozen bundle/threshold. Report precision, recall, F1, AP, alert rate, FP/1000, calibration, per-segment confidence intervals, account overlap and scenario coverage. Keep pattern precision undefined where negative assignment is absent.
6. Validate causal admission under the intended review cap and measure actual arrival/feature-ready/API/analyst timestamps. Report missed accounts and censoring alongside delay quantiles.
7. Retain the existing promotion gates and human final decisions. The experimental 20/40% research goals do not relax the existing precision/Wilson release requirements. No automatic financial actions are authorized. Production compatibility for the new encoded model would require a separately authorized implementation and verification.

If independent confirmation fails, report that failure without retuning on it. Any revised model starts a new development/versioning cycle and needs another untouched confirmation population.
''')
 final={'independent_validation_performed':False,'unseen_pattern_generalization_established':False,'known_benchmark_reproduction_passed':True,'material_format_dependence':True,'release_recommendation':'retain development-only/manual-review-only; no promotion','frozen_model_sha256':freeze['model_sha256'],'fixed_threshold':threshold,'protected_hashes_unchanged':verify['frozen_hashes_unchanged'],'independent_dataset_sources_qualified':0,'test_pattern_types_unseen_in_training':patterns['test_types_not_in_training_records'],'phase5_regression_tests_passed':4}
 (OUT/'validation_conclusion.json').write_text(json.dumps(final,indent=2)+'\n')
 (OUT/'PHASE5_REPORT.md').write_text(f'''# UPIShield Phase 5 frozen validation

**Conclusion: independent generalization is not established.** No qualifying untouched compatible dataset/window was evaluated. This phase does not turn the already examined historical test into independent validation.

The selected bundle is frozen at SHA-256 `{freeze['model_sha256']}`, raw schema `phase3-causal-currency-v1`, 83 raw / 148 encoded inputs, fixed threshold `{threshold:.17g}`, original train positions [0,3046861), seed 42. Exact preprocessing, experiment parameters and data hashes are in `frozen_model_manifest.json`. All frozen/protected hashes match after diagnostics, and 200 archived predictions reproduce within 1e-12. No fitting or threshold tuning occurred.

Known-history diagnostics retain Phase4's 66.89% precision / 50.47% recall, but do not establish new-pattern performance. All eight supplied test types appear in training. There are 155 attempt IDs without listed train rows, but same-source reuse and prior analysis prevent an independence claim. Per-pattern output is conditional positive-row recall, not fabricated precision/AP.

Material shortcut risk: all 1,356 test alerts are ACH, so 144 non-ACH positives are missed at the frozen threshold. Conditional ordinary-period format permutation lowers AP from 0.419 to approximately 0.026; historical temporal/graph/currency blocks also matter. Dependence is measured, causal legitimacy is unresolved, and off-manifold perturbations are explicitly diagnostic.

A causal first-100-above-threshold queue admits 692 test candidates: 536 TP / 156 FP, 77.46% precision and 29.83% recall. It correctly flags 281 of 1,089 incident sender accounts; 808 remain censored. Zero median detected-only event delay does not mean universal instant detection. No actual serving or analyst delay was measured.

Recommendation: retain the experimental model as development-only/manual-review-only; require fresh compatible independent labels and subgroup support before a release proposal. All four release-status files remain manual-review-only, with automated actions disabled. No production model/API/dashboard, reviewer labels, pilot or deployment was involved.

Deliverables: [frozen manifest](frozen_model_manifest.json), [independent data](independent_data_assessment.md), [generalization evaluation](generalization_evaluation.md), [shortcut investigation](shortcut_learning_investigation.md), [causal capacity](review_capacity_analysis.md), [limitations](model_limitations.md), [release recommendation](release_recommendation.md), [conclusion JSON](validation_conclusion.json), [verification](verification_evidence.json), [four regression tests](regression_tests.txt).
''')
 (OUT/'reproduction.md').write_text('''# Reproduce frozen diagnostics

From `/Users/prasadhemadri99/Desktop/upisheild`:

```sh
PYTHONDONTWRITEBYTECODE=1 venv/bin/python -m unittest discover -s experimental/phase5 -p 'test_*.py' -v
PYTHONDONTWRITEBYTECODE=1 POLARS_MAX_THREADS=4 OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=4 \\
  venv/bin/python experimental/phase5/validate.py
venv/bin/python experimental/phase5/report.py
.venv-ml-tools/bin/python experimental/phase5/plot_results.py
```

Requires the unchanged Phase4 artifact/preprocessing/memory maps and manifest hashes recorded here. The validator performs no fit(), threshold search or model selection. Protected artifacts are read-only; perturbed matrices are transient diagnostic copies. Repeated diagnostics overwrite only this phase's reports. Freeze creation preceded all Phase5 work and is recorded separately; changing a source bundle must start a different validation run rather than editing the manifest.

Four tests cover causal capacity/future independence, pre-label/false-candidate delay exclusion, grouped-permutation determinism and population-preserving metrics. An initial report write exposed a NumPy boolean serialization error in attempt coverage; converting that boolean to a native bool fixed reporting only, and the full frozen diagnostic run then completed. No model, labels, thresholds or scoring logic was changed to repair serialization.
''')
 print(json.dumps(final,indent=2))
if __name__=='__main__':main()
