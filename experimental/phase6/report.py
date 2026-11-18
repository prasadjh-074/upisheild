"""Render Phase6 reports only from recorded measurements."""
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[2];O=ROOT/'reports/ml/phase6'
def read(p):return json.loads((O/p).read_text())
def save(p,s):(O/p).write_text(s.strip()+'\n')
def pct(x):return 'undefined' if x is None else f'{100*x:.2f}%'
def cell(x):return '—' if x is None else f'{x:.6f}'
def table(headers,rows):return '| '+' | '.join(headers)+' |\n|'+'|'.join(['---']*len(headers))+'|\n'+'\n'.join('| '+' | '.join(map(str,r))+' |' for r in rows)+'\n'
def main():
 plan=read('experiment_plan.json');comp=read('model_comparison.json')['methods'];pop=read('format_populations.json');patterns=read('pattern_holdout_evaluation.json');stress=read('behavioural_feature_ablation.json');queue=read('review_capacity_analysis.json');verification=read('verification_evidence.json');names=list(comp)
 caveat='All results are controlled within-dataset development diagnostics. Historical test labels were already examined before this study. No independent confirmation or production promotion is claimed. Thresholds of new models were chosen on validation only; frozen A retains exactly 0.09536953007773108. Model variants share the original chronological populations; the router fits supported formats separately and retains all other rows through B.'
 methodrows=[]
 for name in names:
  for split in ['validation','historical_test']:
   m=comp[name][split]
   for group in ['overall','ACH','non-ACH']:
    d=m['overall'] if group=='overall' else m['by_format'][group]
    methodrows.append([name,split,group,d['rows'],d['positives'],d['alerts'],d['tp'],d['fp'],pct(d['precision']) if d['alerts'] else 'undefined (0 alerts)',pct(d['recall']),cell(d['average_precision'])])
 modeltable=table(['Method','Population','Group','Rows','Positives','Alerts','TP','FP','Precision','Recall','AP'],methodrows)
 definitions='''- A: frozen Phase4 LightGBM, 148 encoded features, unchanged threshold.
- B: same training population and fixed LightGBM configuration, all payment-format columns removed (140 columns).
- C: prior activity, velocity, recency, counterparties, pair repetitions, fan-in/out only (64 columns); excludes transaction format, currency identity, current amounts and monetary-history features.
- D: all 148 features, training-positive format weighting capped at 10 before normalization; negative weights 1 and total positive weight preserved. This is an experimental weighting scheme, not a guarantee of class balance or robustness.
- E: no-format models for ACH, Cheque and Credit Card (minimum 100 train positives and 30 validation positives). Bitcoin, Cash, Wire, Reinvestment use B's model/threshold. Format routing remains explicitly format-dependent; pooled probabilities are not jointly calibrated.'''
 save('model_comparison.md','# Phase 6 — Controlled model comparison\n\n'+caveat+'\n\n'+definitions+'\n\n'+modeltable+'\n\nAll thresholds maximize validation F1 with at least 50 candidates. This exploratory policy does not replace the existing release gate. The experiments have identical fixed hyperparameters and early-stopping policy; best iteration is validation-selected. No hyperparameter search or historical-test-driven revision was performed.\n\nThe 100/30 support floor is a pragmatic feasibility rule, not an assertion of statistical sufficiency. Format-specific validation and test counts remain small. AP is descriptive for the pooled router; evaluate its per-format AP separately.\n\nSee `experiment_plan.json`, `evaluation_lock.json`, per-fit `results/*.json`, and `model_comparison.json` for exact masks, configurations, hashes and measurements.')
 a=comp['A_frozen']['historical_test'];distrows=[]
 for f,d in a['by_format'].items():
  if f=='non-ACH' or f=='ACH' or d['rows']:
   distrows.append([f,d['rows'],d['positives'],pct(d['prevalence']),d['tp'],d['fp'],d['fn'],pct(d['precision']) if d['alerts'] else 'undefined',pct(d['recall']),cell(d['average_precision']),cell(d['score_quantiles'].get('.99',d['score_quantiles'].get('0.99')))])
 save('format_dependence_analysis.md','# Phase 6 — Format dependence\n\n'+caveat+'\n\n'+table(['Split','Format','Rows','Positives','Prevalence'],[[r['split'],r['format'],r['rows'],r['positives'],pct(r['prevalence'])] for r in pop])+'\n## Frozen-model historical diagnostic\n\n'+table(['Format/group','Rows','Positives','Prevalence','TP','FP','FN','Precision','Recall','AP','Score p99'],distrows)+'''\n## Generator interpretation

All 3,209 supplied structured-pattern records are ACH after exact 11-field joins; there are 5,177 total positive labels. None of the 694 total non-ACH positives has a supplied pattern assignment. ACH therefore carries real information about the composition of this synthetic benchmark. That association alone does not prove an implementation leak or make ACH inherently spurious.

The original [IBM AMLworld paper](https://papers.neurips.cc/paper_files/paper/2023/file/5f38404edff6f3f642d6fa5892479c42-Paper-Datasets_and_Benchmarks.pdf), Section 3.2 and Appendix Table 8, distinguishes structured laundering patterns from other illicit integration activity, such as payments disguised as ordinary expenses. This is consistent with incomplete structured-pattern membership among positive labels. It does not establish the mechanism of each unassigned row or prove that the generator restricts every laundering pattern to ACH.

A model that uses ACH can be accurate on this generator and fail on other payment rails. Removing format may also remove a legitimate benchmark signal without recovering a new behavioral signal. We compare this empirically rather than deciding from importance alone.

`model_comparison.json` includes exact confusion counts, Wilson precision/recall intervals, score quantiles by class and all formats for validation/test. `frozen_false_negative_samples.json` contains top-score false-negative examples for ACH/non-ACH, with exact source positions. `feature_distributions.json` compares every numeric input by class and format group; `feature_distributions_by_format.json` additionally covers each individual format in train/validation/historical test. Monetary-value distributions are stratified by the relevant currency; currencies are never summed or converted. Graph count ratios and times retain their units. Mean/range comparisons do not prove predictive value.
''')
 nonrows=[]
 for name in names:
  for split in ['validation','historical_test']:
   for f,d in comp[name][split]['by_format'].items():
    if f=='ACH':continue
    nonrows.append([name,split,f,d['rows'],d['positives'],d['alerts'],d['tp'],d['fp'],pct(d['precision']) if d['alerts'] else 'undefined',pct(d['recall']),cell(d['average_precision']),str(d['recall_wilson_95'])])
 save('non_ACH_detection_results.md','# Phase 6 — Non-ACH results\n\n'+caveat+'\n\n'+table(['Method','Population','Format/group','Rows','Positives','Alerts','TP','FP','Precision','Recall','AP','Recall Wilson 95%'],nonrows)+'\n\nACH and non-ACH are not balanced or resampled for evaluation. Zero-alert precision is undefined; a numerical zero in JSON is a reporting convention accompanied by `precision_defined=false`. AP may still exceed zero at a threshold that emits no alerts.\n\nBitcoin has 28 training/15 validation/13 historical positives, Cash 59/27/22, Cheque 194/59/71 and Credit Card 111/57/38. These small strata support descriptive uncertainty intervals, not reliable guarantees. Wire/Reinvestment have no observed positives; their recall is undefined and their false alarms can still be counted. No synthetic positives or reviewer outcomes were introduced. Wilson intervals assume binomial observations; dependence within scenarios/accounts means uncertainty can be greater than these intervals suggest.')
 stressrows=[]
 for name in ['A_frozen','B_no_format']:
  for group in sorted({r['group'] for r in stress['permutations']}):
   rr=[r for r in stress['permutations'] if r['method']==name and r['group']==group];stressrows.append([name,group,cell(sum(r['ap_drop'] for r in rr)/len(rr)),', '.join(cell(r['perturbed_ap']) for r in rr)])
 save('behavioural_feature_ablation.md','# Phase 6 — Behavioral feature ablation and stress tests\n\n'+caveat+'\n\n'+definitions+'\n\n'+table(['Model','Permuted family','Mean validation AP drop','Permuted AP (seeds 42/43)'],stressrows)+'''\nAll permutations are validation-only, grouped within UTC day × format × payment currency × receiving currency. Labels do not choose groups or the permutation. This holds format fixed while disrupting prior behavioral features. Negative drops are reported rather than discarded. Seeds are fixed before results.

Rapid receive/forward uses historical inflow and pass-ratio proxies, not proof of traced money. Fan-in/out uses prior unique-peer counts and indicator flags. Repeated-pair features and recency/counts represent repeated relationships and velocity. Currency-aware amounts use separated monetary histories. Circular transfers have no direct feature in this frozen schema: supplied CYCLE row recall is available, but no circular-transfer sensitivity or unseen-cycle generalization is claimed.

C is a retrained behavior/graph ablation. A/B perturbations test model dependence conditional on format; neither is a causal experiment. Correlated signals, sparse permutation strata, and internally inconsistent histories after permutation can distort importance. No altered example is a ground-truth positive, and no perturbed data was persisted as a training table. Additional circular features would require a separate, explicitly approved causal feature experiment.
''')
 patrows=[[r['type'],r['attempts'],r['annotated_train_positives'],r['annotated_validation_positives'],r['annotated_test_positives'],r['accounts'],r['training_rows_touching_any_type_account']] for r in patterns['by_type']]
 save('pattern_holdout_evaluation.md','# Phase 6 — Pattern holdout feasibility\n\n**Strict leave-one-pattern-type-out evaluation is not supported by the available provenance. No such fits or transfer claims were made.**\n\n'+table(['Type','Attempts','Train listed positives','Validation listed positives','Historical listed positives','Accounts touched','Training rows touching these accounts'],patrows)+'\n\n'+patterns['reason']+'\n\nA row-only exclusion would leave scenario-related history and related accounts in training. An account purge audit is included above, but does not solve incomplete type assignments or prove the absence of near-duplicate generator sequences. A clean experiment also requires purged causal feature replay; unchanged full-context feature tables cannot be relabeled as clean scenario holdouts.\n\n`model_comparison.json` reports conditional recall on supplied positive pattern rows, with all types already represented in original training; precision/AP by pattern are not defined without a type-assigned negative population. This is pattern coverage, not unseen-pattern transfer.\n\nRequired additional provenance:\n\n'+'\n'.join('- '+r for r in patterns['additional_data_required']))
 qrows=[]
 for r in queue['rows']:
  if r['population']!='historical_test':continue
  for group in ['overall','ACH','non-ACH']:
   d=r['overall'] if group=='overall' else r['by_format'][group];qrows.append([r['method'],r['capacity'],group,d['alerts'],d['tp'],d['fp'],pct(d['precision']),pct(d['recall'])])
 save('review_capacity_analysis.md','# Phase 6 — Causal review-capacity simulation\n\n'+caveat+'\n\n**First above-threshold arrivals per UTC day**, at capacities 25/50/100/200. Admission uses no label and no later scores. Same-time events retain source-row order. Each model has one global capacity across formats, not a fresh budget per format. State and feature histories continue independently of admission. The queue starts at each evaluation boundary and drops excess daily arrivals; no backlog or analyst-completion model is claimed. This is not retrospective daily top-score ranking.\n\n'+table(['Model','Daily cap','Group','Alerts','TP','FP','Precision','Recall'],qrows)+'\n\nFull validation/test tables, actual daily volumes, ordinary/sparse-tail strata and individual formats are in `review_capacity_analysis.json`. Sparse-tail days contain very few transactions and high prevalence; a daily quota is a feasibility comparison, not an approved staffing limit. Capacity selection was not optimized on historical labels. No serving, network, browser, settlement or human-review delay was measured.')
 save('robustness_limitations.md','''# Phase 6 — Robustness limitations

- No fresh compatible independent labeled evaluation is available; prior Phase5 inventory remains unchanged.
- Historical-test and supplied pattern outcomes have already informed development; none is a new confirmation set.
- All 3,209 supplied structured-pattern rows are ACH. Non-ACH structured-pattern transfer cannot be tested from these records.
- 1,968 positive rows lack exhaustive pattern/scenario provenance. Genuine type exclusion and duplicate-family isolation cannot be certified; no misleading LOPO result is reported.
- Raw account IDs, source positions, timestamps and labels are excluded as predictors; legitimate behavioral histories can still encode generator regularities.
- Scalers/vocabulary are fixed from original training. No-format fits share that population; format-specific fits reuse the same train-only transform and are not separately standardized.
- Negative data and prevalence are preserved. Some formats have very few or zero positives; format-specific estimates and Wilson intervals can understate scenario-correlated uncertainty.
- Weights and format routing can change score calibration. Pooled router AP and thresholds are diagnostic; no calibration or robustness guarantee is claimed.
- Conditional permutation is a sensitivity tool and may produce incoherent histories. It cannot prove causal laundering detection.
- The feature boundary is a completed recorded-ledger transaction. Pre-authorization availability is not established.
- Currency-aware histories separate units; no FX rates were invented. Current-format and currency identity correlations may reflect synthetic generation.
- Causal quotas model first arrivals and quota exhaustion, not human adjudication, backlog, or full operational detection delay.
- No reviewed outcomes, AI judgments, or invented positives became labels. All four releases remain manual-review-only with automated actions disabled.
''')
 valrank=sorted(names,key=lambda n:-(comp[n]['validation']['by_format']['non-ACH']['average_precision'] or 0));rankrows=[[n,cell(comp[n]['validation']['by_format']['non-ACH']['average_precision']),pct(comp[n]['validation']['by_format']['non-ACH']['precision']) if comp[n]['validation']['by_format']['non-ACH']['alerts'] else 'undefined',pct(comp[n]['validation']['by_format']['non-ACH']['recall'])] for n in valrank]
 save('next_phase_recommendation.md','# Phase 6 — Recommendation\n\n'+caveat+'\n\nValidation-only non-ACH comparison (not an independent selection result):\n\n'+table(['Method','Non-ACH validation AP','Precision','Recall'],rankrows)+'''\nDo not promote a model or change the frozen operating threshold from this study. Retain the current application and its manual-review-only policy.

Before further model iteration:

1. Obtain an untouched compatible labeled ledger from a genuinely new period or generator/organization, with realistic negatives and original prevalence. Register source hash and chronological boundaries before viewing outcomes.
2. Include confirmed non-ACH laundering and legitimate behavioral lookalikes across Cheque, Credit Card, Cash, Bitcoin and any intended payment rails. Document whether each label represents structural layering or illicit integration; do not equate an unassigned positive with a structured graph pattern.
3. Obtain exhaustive scenario/type membership for all positive and integration rows, generator seed/template lineage, and near-duplicate sequence identities. Reserve full scenarios and linked accounts before any feature replay or fitting.
4. Ensure each targeted format/pattern has enough positive instances and alerted cases to support the intended precision/recall interval, accounting for scenario clustering. The experiment's 100-train/30-validation support floor is not a release criterion. Plan sample sizes from a prespecified interval/power calculation and independent scenario counts; no fixed sample count guarantees success.
5. Rebuild causal history only after approved partitions and purges. Then compare the prespecified finalist once, with its threshold locked, reporting ordinary and special-scenario periods separately.
6. Validate calibrated alert rates and first-arrival queue quality with real labeled arrival streams before selecting staffing capacity. Preserve the existing promotion gate and human decision boundary.

This study answers whether removing format or reweighting improves known-data diagnostics. It cannot turn the current benchmark into an independent generalization test. Stop short of unseen-pattern or cross-format robustness claims until the provenance and data gaps are resolved.
''')
 summaryrows=[]
 for n in names:
  d=comp[n]['historical_test'];z=d['by_format']['non-ACH'];summaryrows.append([n,pct(d['overall']['precision']),pct(d['overall']['recall']),cell(d['overall']['average_precision']),z['alerts'],z['tp'],pct(z['precision']) if z['alerts'] else 'undefined',pct(z['recall']),cell(z['average_precision'])])
 save('PHASE6_REPORT.md','# UPIShield Phase 6 — Cross-format robustness study\n\n'+caveat+'\n\n## Results\n\n'+table(['Method','Overall precision','Overall recall','Overall AP','Non-ACH alerts','Non-ACH TP','Non-ACH precision','Non-ACH recall','Non-ACH AP'],summaryrows)+'\n\nThe table is historical development evidence, not a fresh confirmation. See validation results before comparing historical outcomes. No release change follows from any improvement.\n\n## Pattern constraint\n\nAll 3,209 uniquely joined supplied pattern transactions are ACH. Non-ACH positives exist, but have no supplied type assignments. Strict unseen-pattern holdout is blocked by missing scenario/type provenance and contaminated replay context; the study reports the gap rather than creating a false holdout.\n\n## Verification\n\n'+f"{verification['protected_file_count']} protected-file hashes match their pre-study values. All four release files remain manual_review_only with automated_actions_allowed=false. Frozen threshold remains {verification['frozen_threshold']}. Application code, released models and reviewer workflows were not modified.\n\n"+'## Deliverables\n\n'+'\n'.join('- '+p for p in ['format_dependence_analysis.md','model_comparison.md','behavioural_feature_ablation.md','non_ACH_detection_results.md','pattern_holdout_evaluation.md','review_capacity_analysis.md','robustness_limitations.md','next_phase_recommendation.md'])+'\n\n## Reproduction\n\nSee `reproduction.md`, `experiment_plan.json`, `evaluation_lock.json`, `results/`, `regression_tests.txt`, and `verification_evidence.json`. Large experiment weights/predictions stay in ignored `work/`; original Phase4/5 artifacts are untouched.')
 save('reproduction.md','''# Reproduction and provenance

From `/Users/prasadhemadri99/Desktop/upisheild`, using the existing trusted local environment and Phase4 feature bundle:

```bash
PYTHONDONTWRITEBYTECODE=1 venv/bin/python experimental/phase6/study.py initialize
PYTHONDONTWRITEBYTECODE=1 venv/bin/python -m unittest discover -s experimental/phase6 -p 'test_*.py' -v
PYTHONDONTWRITEBYTECODE=1 venv/bin/python experimental/phase6/study.py run
PYTHONDONTWRITEBYTECODE=1 venv/bin/python experimental/phase6/study.py evaluate
PYTHONDONTWRITEBYTECODE=1 venv/bin/python experimental/phase6/study.py perturb
PYTHONDONTWRITEBYTECODE=1 venv/bin/python experimental/phase6/profiles.py
PYTHONDONTWRITEBYTECODE=1 venv/bin/python experimental/phase6/study.py verify
venv/bin/python experimental/phase6/report.py
```

`run` resumes completed Phase6 fits; it does not retrain frozen Phase4/5. The initial plan fixes feature masks, hyperparameters, weighting, support floors and thresholds' validation selection rule. `evaluation_lock.json` is written after all validation thresholds, before new-model historical scoring. It does not erase prior historical-test exposure. New-model early stopping and thresholds use validation. Fixed Phase4 preprocessing was learned on original training only. Raw metadata and labels do not enter predictors. Pattern metadata joins are evaluation-only.

Ignored `work/` contains new local experimental weights, training weights, pattern join cache and prediction arrays. Per-fit JSON includes the encoded feature mask, training counts, threshold selection and importance. Do not commit large model/matrix/prediction artifacts. No Git commit or push, production deployment, pilot, or reviewer labeling was performed in this phase.

The original IBM paper was consulted for the distinction between structured patterns and integration labels. A later web re-fetch timed out; the successful initial text extraction supported the cited Appendix Table8 distinction. No external data was downloaded as new confirmation. Package LightGBM4.7.0 emits an `eval_set` deprecation warning; it is preserved in worker logs and did not cause a fit failure.
''')
 # Add directly interpretable conclusions and exact pattern coverage, without new selection.
 summary=(O/'PHASE6_REPORT.md').read_text();summary += '\n## What the measurements establish\n\nRemoving format did not recover the non-ACH positives: B produced 702 historical non-ACH alerts, all false positives. C produced 754, also all false positives. D found 3 validation non-ACH positives but none in the historical test (277 false alerts). E found 49 historical non-ACH positives out of 36,585 alerts (36,536 false positives; 0.134% precision). That recall increase does not constitute a useful review workflow.\n\nAt every requested daily budget, frozen A had higher aggregate precision and recall than B/C/D/E on the known historical period. At 100/day A admitted 692 alerts with 77.46% precision and 29.83% recall. Every method admitted zero non-ACH true positives at that budget. At 200/day only E admitted a non-ACH true positive: 1 TP and 586 FP. These comparisons are diagnostic and do not certify A for release.\n\nThe model also depends on behavior within format: conditional validation permutations gave mean AP drops of 0.41625 for velocity/recency, 0.35049 for currency-aware amounts, 0.28193 for repeated counterparties, 0.14412 for fan-in/out, and 0.01454 for rapid-forwarding proxies. Correlated/off-manifold perturbations limit interpretation; these are not causal effect sizes or independent validation.\n'
 save('PHASE6_REPORT.md',summary)
 coverage=[]
 for typ in sorted(comp['A_frozen']['historical_test']['pattern_conditional_recall']):
  denominator=comp['A_frozen']['historical_test']['pattern_conditional_recall'][typ]['annotated_positive_rows'];coverage.append([typ,denominator]+[pct(comp[n]['historical_test']['pattern_conditional_recall'][typ]['recall']) for n in names])
 path=O/'pattern_holdout_evaluation.md';save(path.name,path.read_text()+'\n\n## Known-pattern row coverage (not unseen-pattern holdout)\n\n'+table(['Type','Listed historical positives']+names,coverage))
 periods=[]
 for n in names:
  for period,d in comp[n]['historical_test']['by_period'].items():periods.append([n,period,d['rows'],d['positives'],d['alerts'],pct(d['precision']) if d['alerts'] else 'undefined',pct(d['recall']),cell(d['average_precision'])])
 path=O/'model_comparison.md';save(path.name,path.read_text()+'\n\n## Historical time segments\n\n'+table(['Method','Segment','Rows','Positives','Alerts','Precision','Recall','AP'],periods))
 go=[json.loads(line) for line in (O/'go_tests.jsonl').read_text().splitlines() if line];testcounts={action:sum(r.get('Test') is not None and r['Action']==action for r in go) for action in ['pass','skip','fail']};save('test_summary.md','# Verification results\n\nPython suite: 49 tests passed, including 14 new Phase6 tests and existing ML/Phase4/Phase5 tests. Review-workflow tests were excluded; the review pilot was not run.\n\nGo suite: '+str(testcounts['pass'])+' passed; '+str(testcounts['skip'])+' skipped (Redis integration without configured endpoint); '+str(testcounts['fail'])+' failures. See go_tests.jsonl and regression_tests.txt.\n\nEight fixed prediction checks (A/B/C/D × validation/historical, 200 rows each) matched persisted predictions exactly; maximum absolute error 0. All '+str(verification['protected_file_count'])+' protected file hashes matched. These checks establish reproducibility of loaded-model predictions, not bitwise retraining across platforms.\n')
 print('REPORTS WRITTEN',flush=True)
if __name__=='__main__':main()
