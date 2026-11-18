"""Evidence-backed Phase1B reports; no tuning or model fitting."""
from pathlib import Path
from collections import Counter
import json,hashlib,copy,re
import study as s
O=s.OUT

def read(n):return json.loads((O/n).read_text())
def doc(n,t):(O/n).write_text(t.strip()+'\n')
def tab(h,rr):return '| '+' | '.join(h)+' |\n|'+'|'.join(['---']*len(h))+'|\n'+'\n'.join('| '+' | '.join(map(str,r))+' |' for r in rr)+'\n'
def pct(v):return 'undefined' if v is None else f'{100*v:.4f}%'
def wilson(k,n):
 if not n:return 'undefined'
 import math
 z=1.95996398454;p=k/n;d=1+z*z/n;c=(p+z*z/(2*n))/d;h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d;return f'{100*(c-h):.3f}%–{100*(c+h):.3f}%'
def main():
 x=read('comparison_metrics.json');tim=read('timing_analysis.json');queues=read('review_capacity_results.json');dedup=read('candidate_deduplication.json');cases=read('case_workload.json');experiments=read('rule_threshold_experiments.json');diag=read('detector_error_analysis.json');post=read('post_lock_baseline_detector_diagnostics.json');primary=read('selection_lock.json');secondary=read('workload_selection_lock.json');names=['baseline','coverage','workload']
 # Check final repeat evidence, excluding measurement time/path variability.
 repeat={}
 def semantic(d):
  d=copy.deepcopy(d)
  for k in ['generated_utc','streaming_flags_path','daily_batch_flags_path','weekly_batch_flags_path']:d.pop(k,None)
  for mode in ['streaming','daily_batch','weekly_batch']:
   for k in ['runtime_seconds','throughput_rows_per_second']:d[mode].pop(k,None)
  return d
 fair={};latency={}
 for name,directory in [('baseline','baseline_timed_run'),('coverage','optimized_run1'),('workload','workload_run1')]:
  m=json.loads((s.W/directory/'metrics.json').read_text());assert m['rows_processed']==s.N and m['total_labeled_transactions']==5177 and m['manual_review_only'] and not m['automated_actions_allowed'];fair[name]=m;latency[name]=json.loads((s.W/directory/'processing_latency.json').read_text())
  for k in ['candidate_records','transaction_tp','transaction_fp']:
   actual={'candidate_records':m['streaming']['candidate_count'],'transaction_tp':m['streaming']['flagged_labeled_transaction_count'],'transaction_fp':m['streaming']['flagged_transaction_count']-m['streaming']['flagged_labeled_transaction_count']}[k];assert actual==x[name]['all'][k]
  if name!='baseline':
   other='optimized_run2' if name=='coverage' else 'workload_run2';m2=json.loads((s.W/other/'metrics.json').read_text());assert semantic(m)==semantic(m2);repeat[name]={}
   for filename in ['streaming_flags.csv','daily_batch_flags.csv','weekly_batch_flags.csv']:
    h=s.sha(s.W/directory/filename);assert h==s.sha(s.W/other/filename);repeat[name][filename]=h
 ledger=read('protected_hashes_before.json');assert all(s.sha(s.ROOT/p)==h for p,h in ledger.items());releases={}
 for p in ['ml/release_status.json','event_time/release_status.json','event_time_v2/release_status.json','event_time_v3/release_status.json']:
  d=json.loads((s.ROOT/p).read_text());assert d['release_status']=='manual_review_only' and d['automated_actions_allowed'] is False;releases[p]=d['release_status']
 go=[json.loads(line) for line in (O/'go_tests.jsonl').read_text().splitlines() if line];counts=Counter(r['Action'] for r in go if r.get('Test'));assert not counts['fail'];race=(O/'race_tests.txt').read_text();assert 'FAIL' not in race
 py=(O/'logs/python_rule_tests.txt').read_text();assert '\nOK\n' in py
 fullpy=(O/'python_regression_tests.txt').read_text();assert '\nOK\n' in fullpy;fullcount=int(re.search(r'Ran (\d+) tests',fullpy).group(1))
 s.write('verification_evidence.json',{'protected_files_unchanged':len(ledger),'release_statuses':releases,'original_phase1_byte_reproduction':read('baseline_reproduction.json'),'full_Go_offline_candidate_key_parity':read('offline_go_parity.json'),'repeat_flag_hashes':repeat,'repeat_semantic_metrics_identical':True,'Go_test_cases':dict(counts),'new_Python_rule_tests_passed':int(re.search(r'Ran (\d+) tests',py).group(1)),'full_Python_regression_tests_passed':fullcount,'race_tests_passed':True,'production_rule_change':False,'ML_training':False,'AI_labels_used':False,'push_or_deployment':False,'source_hashes':{str(p.relative_to(s.ROOT)):s.sha(p) for p in sorted((s.ROOT/'experimental/phase1b').rglob('*')) if p.is_file() and p.suffix in ['.py','.go']}})
 s.write('streaming_vs_batch.json',{'methods':fair,'measurement':'identical causal information, labels, currencies and observation period; only flag availability differs within each profile','review_only':True});s.write('processing_latency.json',latency)
 caution='All comparisons use the immutable 5,078,345-row synthetic ledger and original timestamp-group-preserving train/validation/historical boundaries. Configurations were chosen using train/validation only. The historical test was already examined in earlier phases and remains diagnostic, not independent confirmation. No production replacement or financial action is authorized.'
 rows=[]
 for name in names:
  for population in ['train','validation','historical_test','all']:
   d=x[name][population];rows.append([name,population,d['candidate_records'],d['unique_flagged_transactions'],d['transaction_tp'],d['transaction_fp'],pct(d['transaction_precision']),pct(d['transaction_recall']),f"{d['transaction_f1']:.6f}",d['unique_accounts']])
 comparison=tab(['Profile','Population','Candidate records','Unique flagged tx','Tx TP','Tx FP','Precision','Recall','F1','Accounts'],rows)
 detectorrows=[]
 for r in diag['detectors']:
  detectorrows.append([r['population'],r['detector'],r['candidate_records'],r['unique_accounts'],r['transaction_tp'],r['transaction_fp'],pct(r['transaction_precision']),pct(r['transaction_recall']),r['unique_positive_transaction_contribution']])
 doc('detector_error_analysis.md','# Detector-level diagnosis\n\n'+caution+'\n\n'+tab(['Population','Detector','Candidate records','Unique accounts','Unique tx TP','Unique tx FP','Tx precision','Recall contribution','Exclusive positive tx'],detectorrows)+'''\nThe error analysis and finite grid were built on development data. Post-lock baseline historical/full counts are in `post_lock_baseline_detector_diagnostics.json`; these never selected thresholds.

Training contains79,803 baseline records with fan-in+fan-out and no pass-through explanation, detecting107 unique labeled transactions. This broad hub-activity condition is the largest false-alert source. Fan-in/out degree alone describes ordinary concentrated activity as well as illicit activity. Pass-through alone can describe normal forwarding or business payments; train data does not support interpreting it as proof of laundering. Chains produced468 training records, only3 unique true-positive transactions; matched amount/time structure alone was weak. Cycles produced only11 training records and4 true positives: too little support to extrapolate apparent precision.

These are associations and measured failure modes, not verified causal explanations of individual accounts. The labeled benchmark does not supply customer purpose, balances, independent investigation outcomes or adjudicated case truth. High fan counts, concentrated counterparties, similar amounts and frequent legitimate traffic are plausible false-positive mechanisms; transaction-purpose claims remain hypotheses.

`detector_error_analysis.json` records overlapping signal signatures, unique positive contributions, label-separated degree/velocity/recency/repeat-sample/ratio distributions, and currency-separated amount quantiles. Family counts overlap and cannot be added as distinct detections. Baseline explanations are counted only when the established gate actually emitted them. There is no calibrated ML or scalar risk score in this study; these are binary rules and observed feature distributions, not a fabricated AUPRC.

Account counts mean unique flagged account IDs, not confirmed mules. Candidate-record TP/FP can double-count a transaction that flags both endpoints. Main precision/recall always deduplicates transaction rows. Case precision is unavailable without adjudicated cases; review-group proxies are explicitly separate.
''')
 valrows=[]
 for r in experiments['runs']:
  d=r['validation'];valrows.append([r['configuration']['name'],r['cooldown_seconds'],d['candidate_records'],d['transaction_tp'],d['transaction_fp'],pct(d['transaction_precision']),pct(d['transaction_recall']),f"{d['transaction_f1']:.6f}"])
 doc('rule_threshold_experiments.md','# Validation-only threshold experiments\n\n'+caution+'\n\n36 prespecified rule profiles ×3 cooldowns =108 development comparisons. Fixed choices include degree3/5; minimum1000/5000 native units; pass ratios[.8,1.2]/[.9,1.1]; recency0/15/60minutes; 6h counts/velocity; cycle inclusion2–5 or3–5; repeat-sample and diversity restrictions; signal unions and all-signal ablations. Inapplicable parameters are not implicit gates: the fan-pair workload profile does not require pass-through or an amount minimum. No FX-normalized threshold was invented. All profiles retain every evaluation row and preserve base rates.\n\nThe primary selection first sought validation precision/recall Pareto improvement, then F1, requiring≥25 unique flagged transactions and≥5 TP. It chose a single-signal union with24h account+currency cooldown. This raised validation FP from8,620 to47,837 despite slightly better precision. The original lock is retained.\n\nA transparent secondary selection amendment, using the same validation table before inspecting Phase1B historical results, chose the highest-F1 profile with fewer absolute FP and the same support floor. It selected fan-in+fan-out with1h cooldown, reducing validation FP to322 while losing recall. `workload_selection_lock.json` explains the amendment; it does not rewrite the primary lock. No tested configuration reduced validation FP while preserving both baseline precision and recall. Test outcomes were not used to choose either profile.\n\n'+tab(['Profile','Cooldown(s)','Val records','TP','FP','Precision','Recall','F1'],valrows)+'\nExact configurations, fit-free predicates and tie-breakers are in `experiment_plan.json`, `selection_lock.json`, `workload_selection_lock.json`, `selected_rule.json` and `workload_rule.json`. The support floor is not an operational release gate or evidence of statistical sufficiency.')
 multi=[]
 for kind in ['baseline','single_signal','fan_pair','pass_fan','all_three','rapid_flow','velocity','motifs']:
  rr=[r for r in experiments['runs'] if r['configuration']['kind']==kind];r=sorted(rr,key=lambda r:(-r['validation']['transaction_f1'],r['validation']['candidate_records'],r['configuration']['name'],r['cooldown_seconds']))[0];d=r['validation'];multi.append([kind,r['configuration']['name'],r['cooldown_seconds'],d['transaction_tp'],d['transaction_fp'],pct(d['transaction_precision']),pct(d['transaction_recall'])])
 doc('multi_signal_evaluation.md','# Multi-signal and motif evaluation\n\n'+tab(['Family','Best validation-F1 profile within family','Cooldown(s)','TP','FP','Precision','Recall'],multi)+'''\nRows summarize development comparisons only; all108 results remain available. Pass+either fan is tested separately from pass+both fans; no universal all-signal gate is imposed. Motifs can be an independent union branch rather than requiring every rule together. Velocity/recency checks are sender-side conditions. Stronger confirmation may improve precision while removing true positives; these losses are retained rather than suppressed.

Velocity uses prior/projected6h transfer counts; it is not a new1h feature. Repeated-pair evidence counts matches among the latest16 received edges in24h, with an explicit truncation flag; it is a bounded sample, not the exact lifetime repeat count. Diversity also uses exact6h transfer-to-distinct-peer counts. Latest-prior-credit recency is the tested forwarding-time proxy; internal path-edge lags and the fixed2% path amount tolerance were not re-tuned. Without path witnesses we do not claim identifying which funds were forwarded. Currency-local sums and recorded credit/debit sides are preserved. Existing bounded same-currency temporal paths remain available; FX bridges and self-transfer exclusions are unchanged.

Cycle/chain bit support comes from the existing bounded DFS; new profiles do not retrain a classifier or infer illicit intent from graph structure alone. Additional minimum-volume choices remain native-unit heuristics, not economically equivalent thresholds across currencies.
''')
 doc('candidate_deduplication_analysis.md','# Candidate deduplication and cooldowns\n\n'+tab(['Profile','Population','Raw eligible records','After cooldown','Raw positive records','Retained positive records','Suppressed positive records'],[[r['method'],r['population'],r['raw_eligible_candidate_records'],r['after_cooldown_candidate_records'],r['raw_positive_candidate_records'],r['retained_positive_candidate_records'],r['suppressed_positive_candidate_records']] for r in dedup['records'] if r['population'] in ['validation','historical_test','all']])+'''\nExact duplicate(source row,account) records were absent and checked. Two different endpoint candidates for one transaction are not silently called duplicates. Fixed-duration cooldowns operate on account+state-currency after the last emitted candidate. Rejected arrivals do not refresh the clock; state continues through train/validation/test boundaries. A new currency does not share that cooldown. This is first-arrival suppression, not retrospective ranking.

A cooldown cannot know whether later activity is genuinely a duplicate case. It can suppress a newly labeled laundering transaction and delay or censor the first post-onset flag. Such losses are measured above. Connected review cases are a different unit; alert suppression does not guarantee one completed human case or an adjudicated decision.
''')
 timeRows=[];scenarioRows=[]
 for r in tim['records']:
  if r['population']!='all':continue
  d=r['first_labeled_account_activity_to_eligible_flag'];z=r['listed_pattern_completion'];timeRows.append([r['method'],r['mode'],d['count'],d['censored_accounts'],d['median_seconds'],d['p90_seconds']]);scenarioRows.append([r['method'],r['mode'],z['eligible_listed_attempts'],z['attempts_with_post_completion_associated_flag'],z['censored_attempts'],z['completion_to_availability_median_seconds_detected_only'],z['completion_to_availability_p90_seconds_detected_only']])
 doc('timing_analysis.md','# Three distinct timing measurements\n\n'+'''1. **Relevant activity to flag:** account-first-observed activity and first-labeled account activity are both reported in JSON. The former is not laundering onset and is left-censored by the dataset. First-labeled timing credits only detections at/after onset; a delayed pre-onset batch candidate cannot be credited retroactively. Medians/p90 are nearest-rank, conditional on detected accounts, with censored counts.
2. **Observable supplied-pattern completion to flag:** completion is the last timestamp of each exact-joined supplied attempt. This external evaluation timestamp is not renamed to the rule's trigger time. We seek the first account-associated flag detected at/after completion; earlier associated flags are recorded separately. Association is not proof of exact motif attribution or case guilt. Missing pattern membership limits coverage. Trigger-time zero by definition is never advertised as an independently measured discovery improvement.
3. **Processing delay:** actual monotonic detector-call-entry→candidate-object-construction duration from separate instrumented Go replays. It includes projection/snapshot/DFS/predicate/cooldown/explanation, and excludes pre-group expiration, graph insertion, input/output, store/API/browser and analyst delay. It is neither laundering-onset TTF nor a full production-path SLA. Different profiles produce different candidate populations, so percentiles are not a controlled matched-event speed comparison.

All ledger detection/event timestamps stay unchanged. Daily/weekly availability is the same next fixed UTC boundary as Phase1. Undetected accounts/attempts remain censored, not assigned fabricated delays. The first labeled timing baseline reproduces Phase1 exactly.

'''+tab(['Profile','Mode','Detected accounts','Censored accounts','TTF median(s)','TTF p90(s)'],timeRows)+'\n## Listed-pattern completion\n\n'+tab(['Profile','Mode','Eligible listed attempts','Post-completion associated flags','Censored attempts','Completion delay median(s)','p90(s)'],scenarioRows)+'\n## Measured processing\n\n'+tab(['Profile','Candidate samples','p50(ms)','p95(ms)','p99(ms)'],[[n,latency[n]['samples'],latency[n]['p50_ms'],latency[n]['p95_ms'],latency[n]['p99_ms']] for n in names])+'\n## Paired account timing\n\n```json\n'+json.dumps([r for r in tim['paired_comparison'] if r['method']!='baseline'],indent=2)+'\n```\n\nDo not compare conditional medians as though the detected cohorts were identical. Paired differences above use shared detected accounts and report newly detected/lost accounts separately. Full per-population and attempt details are in `timing_analysis.json`.')
 comparisonRows=[]
 for name in names:
  for mode in ['streaming','daily_batch','weekly_batch']:
   d=fair[name][mode];comparisonRows.append([name,mode,d['candidate_count'],d['accounts_flagged'],pct(d['transaction_precision']),pct(d['transaction_recall']),d['time_to_flag_median_seconds'],d['time_to_flag_p90_seconds']])
 money=''
 for proxy in ['labeled_money_moved_before_any_endpoint_flag_by_payment_currency','labeled_money_from_first_labeled_activity_until_eligible_flag_by_payment_currency']:
  money+='\n## '+proxy+'\n\n';rr=[]
  for name in names:
   currencies=sorted(set().union(*(fair[name]['simulated_exposure_proxy'][mode][proxy] for mode in ['streaming','daily_batch','weekly_batch'])))
   for c in currencies:rr.append([name,c]+[fair[name]['simulated_exposure_proxy'][mode][proxy].get(c,'0.000000') for mode in ['streaming','daily_batch','weekly_batch']])
  money+=tab(['Profile','Payment currency','Streaming','Daily','Weekly'],rr)
 doc('streaming_vs_batch.md','# Fair three-mode comparison\n\n'+caution+'\n\n'+comparison+'\n## Full observation-period three-mode metrics\n\n'+tab(['Profile','Mode','Candidate records','Unique accounts','Tx precision','Tx recall','TTF median(s)','TTF p90(s)'],comparisonRows)+'''\nEach profile uses the same original5,078,345 transactions,15,018 timestamp groups,5,177 labels and continuous24h currency-local graph. Within a profile all three modes share exactly the same candidates; only availability changes. Daily closes at next UTC00:00 and weekly at next Monday00:00. Final partial batches close at their fixed boundaries even beyond the final observed event. No unobserved transactions are invented. This tests availability delay, not a claim that batch CPU compute is intrinsically slower.

Simulated exposure maps below are exact scaled-integer paid amounts per currency, **not proven financial loss, recoverability or money prevented by intervention**. No transactions are blocked. A flag must be available strictly before the transaction timestamp to reduce exposure. This account-level proxy applies to later activity in any currency of that account, without converting monetary values. The first proxy counts labeled flows before either endpoint has an earlier flag, including pre-label flags. The second ignores pre-label detections when attributing labeled flows from observed suspicious activity until an eligible later flag. All-flow counterparts are retained in `streaming_vs_batch.json`. Never sum currencies or relabel the mixed total as rupees. These are causal simulated-availability proxies, not inferred FX conversions.

'''+money)
 queueTable=[]
 for r in queues['rows']:
  if r['mode']=='streaming' and r['population'] in ['validation','historical_ordinary','historical_sparse_tail','historical_test']:
   queueTable.append([r['method'],r['population'],r['capacity'],r['candidate_records'],r['transaction_tp'],r['transaction_fp'],pct(r['transaction_precision']),pct(r['transaction_recall']),r['final_connected_groups_among_admitted_window_alerts']])
 doc('review_capacity_results.md','# Causal review-capacity evaluation\n\n'+tab(['Profile','Detection population','Alerts/day','Admitted records','Unique tx TP','Unique tx FP','Tx precision','Recall','Final admitted groups'],queueTable)+'''\nFull streaming/daily/weekly results and daily counts are in `review_capacity_results.json`. Quotas are global per **availability UTC day**, not per account, currency, detector or partition. The first eligible arrivals are admitted in deterministic event/source/endpoint order; no future score or label ranks them. Queues and cooldowns are warmed from the full beginning, with no artificial mid-day reset at validation/test boundaries. There is no modeled backlog; excess arrivals are dropped. Daily/weekly batch candidates enter only at actual batch-close availability; final closures can occur beyond the observed ledger.

Ordinary and sparse-tail results must be read separately. The tail contains1,108 rows and655 positives, versus1,014,456 ordinary historical rows and1,142 positives. High tail precision is not a representative staffing estimate for dense ordinary days. Any capacity success concentrated in that tail is development evidence, not an operational guarantee. Capacities25/50/100/200 are study points, not approved production staffing.

Transaction metrics deduplicate source rows; the capacity consumes candidate records, so TP+FP transaction counts may be lower than admitted record count. Cases are connected components of admitted candidate endpoints per availability day. Online new-case creations and later-merged final components are reported separately. Later merges do not influence admission. There are no adjudicated case labels: `adjudicated_case_precision=null`. The separately named positive-alert-group rate is a descriptive proxy and can be inflated by giant connected groups; largest-group sizes are retained. It must not be called fraud-case precision.
''')
 summary=[]
 for n in names:
  d=x[n]['historical_test'];summary.append([n,d['candidate_records'],d['transaction_tp'],d['transaction_fp'],pct(d['transaction_precision']),pct(d['transaction_recall']),wilson(d['transaction_tp'],d['unique_flagged_transactions'])])
 doc('recommended_rule_configuration.md','# Recommendation: retain production rules; finalists remain experimental\n\n'+caution+'\n\n'+tab(['Profile','Historical records','Tx TP','Tx FP','Precision','Recall','Precision Wilson95%'],summary)+'''\n**Do not replace the production configuration.** No tested rule reduced validation absolute false positives while preserving both validation precision and recall. At100 alerts/day, all three tested pipelines admitted zero ordinary-period historical true positives. The coverage profile's70 admitted true positives came from the sparse high-prevalence tail. This does not demonstrate ordinary-traffic usefulness.

The apparent Pareto winner improves per-alert precision/coverage by spending a much larger review workload on validation; the workload finalist suppresses most alerts but discards substantial labeled activity. Small true-positive support and known synthetic scenario shift prevent a robust release claim.

Two validation-selected options are preserved for research, not deployment:

- **Coverage:** any one of fan-in≥3 in6h, fan-out≥3 in24h, native-unit pass-through[0.8,1.2] with incoming≥5000, or the existing bounded2–5-hop cycle/3–5-hop chain; emit at most once per account+currency per24h. This loosens confirmation and can greatly increase false-positive workload. Configuration:`selected_rule.json`.
- **Workload:** fan-in≥3 in6h **and** fan-out≥3 in24h;1h account+currency cooldown. No pass-through, holding or monetary minimum is required by this predicate. It prioritizes workload reduction with explicit recall loss. Configuration:`workload_rule.json`.

The workload finalist's train/validation positives are scarce; historical weakness is recorded, not used to choose a new winner. Coverage's retrospective gains do not establish fresh generalization, and review-capacity gains must survive ordinary-period evaluation rather than rely on sparse high-prevalence tail days.

Before any approved production proposal, obtain a genuinely untouched labeled arrival window with ordinary traffic, complete scenario provenance, reliable investigator case labels, sufficient currency/format support, a declared review budget and false-alert costs. Re-evaluate the locked option at its intended queue capacity and compare paired timing/coverage. Keep four releases manual_review_only and financial actions disabled. No ML retraining, AI-derived labels or review pilot was used.
''')
 doc('reproduction_commands_and_tests.md','''# Reproduction and tests

All new source is under `experimental/phase1b/`. The original Phase1 simulator/currency adapter was copied as a versioned observation-only study scaffold so private state could be instrumented without changing production. Public graph/path engines are reused. Baseline file hashes prove the copied adapter retains original detections. Fixed source hashes and all preserved artifact hashes are checked before report generation.

From Terminal:

```bash
cd /Users/prasadhemadri99/Desktop/upisheild
GOCACHE=/tmp/upisheild-go-cache go test -count=1 ./...
GOCACHE=/tmp/upisheild-go-cache go test -race -count=1 ./experimental/phase1b/...
PYTHONDONTWRITEBYTECODE=1 venv/bin/python -m unittest discover -s experimental/phase1b -p 'test_*.py' -v
```

The source-ledger snapshot export was produced with:

```bash
GOCACHE=/tmp/upisheild-go-cache go run ./experimental/phase1b/cmd
```

It refuses an existing probe/flag output. Do not rerun into completed paths. `work/probes.bin` is a packed little-endian118-byte record per non-self endpoint; its manifest carries currency identity and explicit schema. Metadata labels never enter rule predicates. `study.py diagnose` and `study.py select` reproduce development analysis; `select` refuses an existing selection lock. Do not erase a lock to tune against historical results. The secondary validation-only workload lock was recorded transparently after the original precision/recall winner was found to increase false-alert volume.

To replay the frozen finalists again, use new directories:

```bash
GOCACHE=/tmp/upisheild-go-cache go run ./experimental/phase1b/runner \
  reports/final_completion/phase1b/selected_rule.json \
  reports/final_completion/phase1b/work/coverage_new
GOCACHE=/tmp/upisheild-go-cache go run ./experimental/phase1b/runner \
  reports/final_completion/phase1b/workload_rule.json \
  reports/final_completion/phase1b/work/workload_new
PYTHONDONTWRITEBYTECODE=1 venv/bin/python experimental/phase1b/analyze.py
PYTHONDONTWRITEBYTECODE=1 venv/bin/python experimental/phase1b/baseline_details.py
PYTHONDONTWRITEBYTECODE=1 venv/bin/python experimental/phase1b/report.py
```

Reports use the official first/repeat runs, both immutable original datasets, exact annotation re-joins, saved test logs and candidate-key parity. Changing a reproduction directory does not redirect official evidence automatically. Large snapshots, local CSVs and experimental run artifacts remain in ignored `work/`; no source dataset/model weight should be committed.

Tests cover rule boundaries, recency, signal union, no all-feature requirement, repeat/diversity conditions, label/ID independence, cooldown boundary/currency/rejection behavior, future invariance and same-timestamp isolation. Full Go/offline candidate-key parity is checked for both finalists; each mode's repeat CSV is byte-identical and repeat semantic metrics match excluding clocks/paths. Original Phase1 flags reproduce exactly. There is no model fitting or production deployment.
'''+ '\n## Actual results\n\n'+f"Go test cases: {counts['pass']} passed, {counts['skip']} skipped (live Redis not configured), {counts['fail']} failed. The new Python rule/analysis tests passed; experimental race tests passed. All {len(ledger)} protected files match. The full Python ML/regression run passed {fullcount} tests, recorded in `python_regression_tests.txt`. Native processing durations are measurements, not functional-determinism fields. No Git commit or push was performed. A final report-only quoting error was corrected before successful generation; `logs/report_syntax_failure.txt` retains it. No measurements or locks changed.\n")
 doc('README.md','# Phase1B — Rule optimization study\n\n'+caution+'\n\n'+tab(['Profile','Historical records','Tx TP','Tx FP','Precision','Recall','Precision Wilson95%'],summary)+'\nNo profile met the joint validation goal of fewer FP with preserved precision/recall. Production remains unchanged. The coverage profile buys additional detections with workload; the workload profile sacrifices recall. Queue results are separately stratified for ordinary and sparse-tail periods. At100/day, all three profiles admitted zero ordinary-period historical true positives; the coverage profile admitted70 positives, all in the sparse tail.\n\n'+ '\n'.join('- ['+n+']('+n+')' for n in ['detector_error_analysis.md','rule_threshold_experiments.md','multi_signal_evaluation.md','candidate_deduplication_analysis.md','timing_analysis.md','streaming_vs_batch.md','review_capacity_results.md','recommended_rule_configuration.md','reproduction_commands_and_tests.md','verification_evidence.json'])+'\n\nIndependent case precision is unavailable. Money exposure is a per-currency simulation proxy. All releases remain manual-review-only; no model or production rule was replaced.')
 print('REPORTS VERIFIED',json.dumps({'protected':len(ledger),'Go':dict(counts),'repeat_methods':list(repeat)}),flush=True)
if __name__=='__main__':main()
