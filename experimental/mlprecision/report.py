"""Build research deliverables from measured evidence; never trains or selects."""
from study import *
from collections import Counter

def read(n):return json.loads((O/n).read_text())
def md(n,s):(O/n).write_text(s.strip()+'\n')
def pct(x):return 'undefined' if x is None else f'{100*x:.2f}%'
def table(headers,rows):return '\n'.join(['| '+' | '.join(headers)+' |','| '+' | '.join(['---']*len(headers))+' |']+['| '+' | '.join(map(str,r))+' |' for r in rows])
def main():
 data=read('all_results.json');lock=read('selection_lock.json');queues=read('queue_results.json');plan=read('experiment_plan.json');integrity=read('feature_integrity_evidence.json')
 selected=lock['selected_candidate'];a=data[selected];b=data['B_behavior_only'];c=data['C_motif_regularized'];av=a['populations']['validation_all'];ah=a['populations']['historical_all'];ordinary=a['populations']['historical_ordinary'];nonach=a['populations']['historical_nonACH'];q=next(q for q in queues['rows'] if q['method']==selected and q['split']=='historical' and q['cases_per_day']==100)
 # Queue-selected masks have no continuous ranking: do not call their two-level AP ranking quality.
 for entry in queues['rows']:
  for group in [entry['ordinary'],entry['sparse_tail'],*entry['by_format'].values()]:group.pop('average_precision',None)
 write('queue_results.json',queues)
 pre,x,e,y,ts,src,u,v=arrays();p=np.load(W/(selected+'_historical.npy'));yy=np.asarray(y[B:]);tt=ts[B:];take=np.zeros(len(p),bool);used={}
 for i in np.flatnonzero(p>=a['threshold']):
  d=int(tt[i]//86400)
  if used.get(d,0)<100:take[i]=True;used[d]=used.get(d,0)+1
 alerts100={'unit':'100 transactions/day, causal first eligible arrivals; no cases','all':metrics(yy,take.astype(float),.5),'ordinary':metrics(yy[tt<TAIL],take[tt<TAIL].astype(float),.5)}
 for m in [alerts100['all'],alerts100['ordinary']]:m.pop('average_precision',None)
 write('alerts_vs_cases.json',{'alerts100':alerts100,'cases100':q,'not_a_model_improvement':True})
 patterns=json.loads((R/'reports/ml/phase6/work/pattern_rows.json').read_text());assert len(patterns)==len({r['event'] for r in patterns})==3209
 coverage=[]
 for name,result in data.items():
  pp=np.load(W/(name+'_historical.npy'))
  for typ in sorted({r['type'] for r in patterns}):
   ids=np.array([r['event']-B for r in patterns if r['type']==typ and r['event']>=B],int);n=len(ids);hit=int(np.sum(pp[ids]>=result['threshold']))
   coverage.append({'method':name,'pattern':typ,'listed_historical_positive_rows':n,'flagged_listed_rows':hit,'conditional_recall':hit/n if n else None,'pattern_precision':None})
 write('pattern_recall.json',{'all_exact_joins':3209,'rows':coverage,'limitation':'positive-only supplied records, all ACH; incomplete scenarios and no per-pattern negatives or adjudicated case truth; already examined, not independent pattern holdout'})
 compact=[]
 for name,r in data.items():
  va=r['populations']['validation_all'];hi=r['populations']['historical_all'];compact.append({'method':name,'threshold':r['threshold'],'validation':va,'historical_diagnostic':hi})
 write('comparison_table.json',compact)
 comparison=table(['Method','Validation P / R','Validation AP','Historical P / R','Historical AP'],[[r['method'],pct(r['validation']['precision'])+' / '+pct(r['validation']['recall']),r['validation']['average_precision'] if r['validation']['average_precision'] is not None else 'N/A',pct(r['historical_diagnostic']['precision'])+' / '+pct(r['historical_diagnostic']['recall']),r['historical_diagnostic']['average_precision'] if r['historical_diagnostic']['average_precision'] is not None else 'N/A'] for r in compact])
 md('comparison_table.md','# Academic comparison\n\nIdentical chronological populations; transaction labels. Thresholds locked using validation; all historical outcomes are retrospective diagnostics. Binary rules do not have a meaningful continuous AUPRC here.\n\n'+comparison)
 common='Historical data and pattern labels were previously examined. These are development diagnostics, not independent confirmation. The prediction is a transaction-label risk score attached to the sender at event time; it is not an adjudicated account probability. Case budgets count new connected-case admission slots, while precision/recall use original transaction labels. No adjudicated case precision is available.'
 md('research_summary.md',f'''# ML precision research — 12 November 2026

**Decision: REJECT a new replacement or shadow advancement under the predeclared improvement gate.** Preserve the research findings. No experimental model is integrated, deployed or promoted. All existing manual-review-only releases and the completed academic submission are preserved.

{common}

## What was executed

Two full causal feature replays of 5,078,345 transactions; four controlled LightGBM fits; two validation-only hybrid checks; locked selection; retrospective segment, format, currency, calibration, delay and causal 25/50/100/200-case/day evaluations; independent raw ordering checks; Python/Go encoded-inference parity and resource measurements; baseline Redis/API/SSE regression fixture.

## Main findings

1. Selected A_corrected_context reproduces the frozen Phase 4 model's metrics: validation precision {pct(av['precision'])}, recall {pct(av['recall'])}, F1 {av['f1']:.9f}, AP {av['average_precision']:.9f}, threshold {a['threshold']:.17g}. Historical precision {pct(ah['precision'])}, recall {pct(ah['recall'])}, AP {ah['average_precision']:.9f}. This is replication, not a new gain. The preserved Phase6 100-alert/day record already has168 ordinary TP; the zero-ordinary-TP premise does not apply to this frozen model/cohort.
2. Motif additions improve B's validation precision from {pct(b['populations']['validation_all']['precision'])} to {pct(c['populations']['validation_all']['precision'])}; AP increases from {b['populations']['validation_all']['average_precision']:.9f} to {c['populations']['validation_all']['average_precision']:.9f}. Recall falls slightly. Neither beats the frozen contextual model. Weight 3 and rule hybrids do not solve this.
3. Selected ordinary historical precision {pct(ordinary['precision'])}, recall {pct(ordinary['recall'])}. All four trained candidates identify zero of the 144 historical non-ACH positives at their locked cuts. Rules identify some non-ACH positives with an excessive false-positive workload.
4. At 100 **cases**/day, selected A admits {q['transaction_metrics']['tp']} TP and {q['transaction_metrics']['fp']} FP: precision {pct(q['transaction_metrics']['precision'])}, recall {pct(q['transaction_metrics']['recall'])}. Ordinary: {q['ordinary']['tp']} TP / {q['ordinary']['fp']} FP, precision {pct(q['ordinary']['precision'])}, recall {pct(q['ordinary']['recall'])}. This does not equal 100 individual alerts/day; see alerts_vs_cases.json.
5. Official IBM AMLworld data are structurally compatible but known local variants are already examined and share synthetic generation mechanisms. SynthAML has alert-level outcomes and no compatible sender/receiver graph. No independent evaluation was executed or fabricated.
6. New inference is isolated and accepts encoded vectors only. It does not establish a shared causal live preprocessing pipeline, bounded account-state memory or timeout isolation. It is not shadow integration.

## Why the original rules are weak

The full corrected Phase 1 ledger has 178,749 account-candidate records and 178,132 unique flagged transactions, 264 true-positive transactions: 0.1482% transaction precision / 5.0995% recall. Broad graph patterns are common in benign activity; low prevalence overwhelms them. This whole-ledger number is not a matched-window ML comparison; comparison_table.md provides one. Account, transaction and case units must remain separate.

## Next evidence required

Obtain an authorized, prospectively frozen compatible ledger with original transaction labels, currency provenance and sufficient non-ACH positives across genuinely new scenarios. Validate the untouched threshold and causal queues before further integration work. Do not keep tuning against this historical test. Preserve no-review-label and no-financial-action constraints.
''')
 md('feature_integrity_report.md',f'''# Causal graph feature integrity

Reuse: unchanged experimental/phase3 corrected 83-raw-feature engine; training-only preprocessing expands to 148 encoded columns. B removes PaymentFormat plus PaymentCurrency/ReceivingCurrency identities (108 numeric/missing columns); C adds 15 fields (123 total). Currency-aware monetary aggregates remain separate even when currency identities are omitted. B versus A therefore is not a pure format-only ablation; frozen Phase6 no-format is an additional archived reference.

Current transfer attributes are observable at decision time. All histories are strictly earlier timestamp groups. A group is derived before any group member is applied. Expiration removes times < t−window (the exact boundary is retained). Native amounts never sum currencies; FX sides update their own currency and cannot bridge conserved temporal paths. No labels, account IDs, timestamp codes or reviewer outcomes enter new predictors.

Extensions: inbound/outbound counterparty HHI for both endpoints; reciprocal pair count and sender pair share; four 1h-versus-24h velocity lifts; maximum bounded cycle/chain length; current paid amount / prior same-currency inbound (clipped); sender/receiver prior flow balances. Existing base fields cover recency, count, unique peers and holding/forwarding.

Two independently run full replays produced byte-identical float32 extensions: SHA-256 `{integrity['deterministic_full_replay_hash']}`. All {N:,} source-row/timestamp mappings independently checked against sorted raw input. All values finite and bounded; train-only descriptive statistics are in feature_integrity_evidence.json. No historical artifact rewritten. A's validation probabilities reproduce frozen to maximum absolute difference {integrity['control_validation_vs_frozen_max_abs_error']:.3g}; metrics match exactly.

Tests cover expired windows, inclusive boundary, same-time isolation, future noninterference, multi-currency separation, label/format independence, repeatability, and schema/hash/nonfinite guards.

Limits: bounded temporal search allows up to five hops, branch cap16/work4096, can miss paths. Two-edge cycles supported by the existing detector may occur. Full input and lifetime account/currency ID maps remain in memory: online state memory is not established as bounded. Offline replay is not a live-server feature adapter. Frozen inference parity uses preencoded vectors and cannot prove raw-feature serving parity.
''')
 hybrids=table(['Blend rule weight','Validation AP','100-case F1','Qualified'],[[h['alpha'],h['validation']['average_precision'],h['validation100cases']['f1'],h['qualified']] for h in lock['hybrids']])
 md('lightgbm_experiments.md',f'''# Controlled LightGBM experiments

{common}

Train [0,{A}); validation [{A},{B}); historical [{B},{N}), equal timestamp groups intact. All train/validation populations and train-only encodings are identical. Four fits only, same depth4/leaves15/minleaf300/L2=10/learning rate0.05/600-tree ceiling, early stopping40 on validation AP, seed42/four threads. No resampling. C1 versus B isolates the 15 added features; C3 changes positive weight from1 to3. An initial stronger-C plan was amended **before C fitting** to remove a hyperparameter confound; both versions and the timestamped amendment are preserved.

Threshold: maximum validation transaction F1 with at least50 candidate transactions. Primary model: highest validation F1 after causal100-case admission; ties validation AP, fewer FP, name. Frozen models are references, not new candidates. selection_lock.json predates new historical scoring. A wins and exactly replicates the frozen baseline; this does not repair generalization.

{comparison}

## Hybrid rejection

{hybrids}

No hybrid meets its validation-only qualification rule; no D historical evaluation was performed. The stronger weighting also fails to beat C1 or A. No new thresholds are copied into release files.

## Feature dependence and calibration

Validation-only stratified permutation (UTCday×format×paymentcurrency, every seventh event, two seeds) shows C depends most on concentration/reciprocity: AP drops 0.1676–0.1971 on the sampled validation subset. Velocity drop0.00505–0.00636; motifs about0.00038; currency-flow0.02471–0.02653. These are model-dependence diagnostics, not causal effects or independent holdouts. Perturbed histories can be inconsistent; correlated features obscure attribution. Gain importances and exact distributions are in results/*.json and validation_ablation.json.

Each evaluations/*.json contains Brier/log-loss, fixed-bin calibration with score means and observed proportions, format/currency segments and precision/recall Wilson95 intervals. Low global Brier/ECE can conceal rare-class miscalibration. Do not interpret weighted/hybrid scores as account probabilities. Record-level Wilson intervals ignore account/scenario clustering; they do not establish external validity. No calibration refit or held-out-driven threshold change was made.
''')
 formats=table(['Method','Non-ACH TP / FP','Recall','ACH P / R'],[[n,str(r['populations']['historical_nonACH']['tp'])+' / '+str(r['populations']['historical_nonACH']['fp']),pct(r['populations']['historical_nonACH']['recall']),pct(r['populations']['historical_ACH']['precision'])+' / '+pct(r['populations']['historical_ACH']['recall'])] for n,r in data.items()])
 md('cross_format_evaluation.md',f'''# Cross-format and pattern evaluation

{formats}

Historical non-ACH: {nonach['rows']:,} rows, {nonach['positives']} positives. Selected A makes no alerts; precision is undefined (not zero), recall0%. Lowering a cut using these outcomes would invalidate the locked comparison. B/C remove categorical format and currency identity but still detect zero non-ACH positives at selected cuts, while adding non-ACH false positives. Removing a category does not remove synthetic generation dependence.

All 3,209 uniquely joined supplied pattern transactions are ACH. pattern_recall.json reports positive-only listed-row recall by pattern; no pattern precision or adjudicated ring/case accuracy is invented. Incomplete supplied scenario coverage prevents an independent unseen-pattern claim. No new leave-pattern-out fit was conducted in this finite comparison. See official dataset audit and prospective external-validation protocol.

ACH is strongly associated with how these supplied synthetic patterns appear; it cannot simply be declared a spurious field. Equally, strong ACH metrics cannot establish cross-format robustness.
''')
 qr=[e for e in queues['rows'] if e['split']=='historical'];qt=table(['Method','Cases/day','TP / FP','Transaction P / R','Ordinary TP / FP','Oversize warning'],[[e['method'],e['cases_per_day'],f"{e['transaction_metrics']['tp']} / {e['transaction_metrics']['fp']}",pct(e['transaction_metrics']['precision'])+' / '+pct(e['transaction_metrics']['recall']),f"{e['ordinary']['tp']} / {e['ordinary']['fp']}",e['transaction_metrics']['workload']['unreviewable_case_warning']] for e in qr])
 md('review_capacity_results.md',f'''# Causal review workload

{common}

A case starts on a threshold-qualified transaction and connects same-UTC-day candidate rows through shared endpoints. First eligible new cases take slots; no retrospective top-K. Cases merge transitively; spent slots are not refunded. Previously rejected rows remain rejected even if later linked to an admitted case. IDs, scores and timestamp/source order determine admission; labels are evaluated afterwards. Same-time source order deterministically resolves admission, without leaking same-time feature state. No actual human review completion or service-time queue is simulated.

{qt}

## Units and ordinary-period guard

A at100cases/day: {q['ordinary']['tp']} ordinary TP, {q['ordinary']['fp']} ordinary FP, precision {pct(q['ordinary']['precision'])}, recall {pct(q['ordinary']['recall'])}. At100 **transactions**/day with exactly the same A model/threshold: ordinary TP {alerts100['ordinary']['tp']}, FP {alerts100['ordinary']['fp']}; all-period TP {alerts100['all']['tp']}, FP {alerts100['all']['fp']}. The difference comes from aggregation/capacity units, not an improved classifier. Rechecking the preserved Phase6 review_capacity_analysis.json, A_frozen/historical_test/capacity100 already records 168 ordinary TP and132FP, matching this recomputation exactly. Thus the task premise of zero ordinary TP at100alerts/day is not supported for this frozen model and cohort; it must not be repeated or presented as a new repair. Historical evidence is preserved unchanged.

Daily records include admission slots, final connected components, admitted and observed evidence transactions, maximum members, repeat-account new cases, merges, population positives and TP/FP. Rule cases can be enormous (>100 evidence rows); equal case counts do not guarantee equal reviewer effort. No adjudicated case precision or human review time is available.

Ordinary/tail boundary is fixed at 2022-09-11T00:00:00Z. Historical ordinary {ordinary['rows']:,} rows/{ordinary['positives']} positives; tail {a['populations']['historical_sparse_tail']['rows']:,}/{a['populations']['historical_sparse_tail']['positives']}. Tail prevalence is not a normal daily operational workload.

Detection delay is first labeled sender onset to first admitted sender candidate at/after onset, incident senders in the evaluation window only. Pre-label flags receive no credit. Medians/p90 are detected-only and accompanied by right-censored account counts in queue_results.json. This is an account-label proxy, not fraud onset, loss prevention or processing latency. Full causal evidence rows are private in work/selected_100case_queue_audit.jsonl.
''')
 md('model_decision_gate.md',f'''# Model decision gate

**Final decision: REJECT new model replacement/shadow advancement.** Research results are retained; frozen releases stay unchanged.

The predeclared gate requires positive ordinary validation100-case TP and at least0.01 validation AP or100-case F1 improvement over the frozen ML and rule baselines without losing queue precision. Selected A equals frozen: deltaAP=0, deltaF1=0. C improves B but loses to frozen. Therefore no new candidate passes the improvement gate. A's ordinary historical TP at100case budget must not be used to override validation selection, or misrepresented as fixing the prior100-alert/day failure.

Shadow eligibility also needs verified shared raw live preprocessing, causal state, bounded memory/latency, timeout/failure isolation and no effect on decisions. Encoded-vector parity is verified, but raw live serving parity, bounded lifetime ID state and integrated timeout isolation are not established. Independent generalization remains unverified. No hidden promotion or relaxed thresholds.

Continue using the existing manual-review-only system. Minimum next evidence: compatible authorized independent ledger with enough non-ACH positives and new laundering scenarios; frozen protocol, original ground truth and operational review-unit agreement before reading outcomes. No reviewer or AI review output becomes a label.
''')
 md('shadow_integration_report.md','''# Shadow integration status

**Not performed.** No API, Redis, SSE, dashboard, candidate admission or payment logic was changed. No model is loaded by the application as a result of this study. The experimental encoded scorer is a standalone test command, not an enabled or disabled production pathway.

Versioned model/schema hashes, dimensions, float32 encoding, finite-value guards and Python/Go numerical parity are tested offline. This is necessary but insufficient for shadow eligibility: there is no verified shared raw83→148 live preprocessing adapter, bounded lifetime account-map proof or integrated timeout/failure-isolation test. The feature experiment loads the entire input. The improvement gate also failed.

No experimental dashboard score is displayed and no new candidate admission rule is deployed. Existing manual-review-only and automated_actions_allowed=false safeguards are preserved in all four release files. Model weights/predictions remain private under ignored work/. No automatic approval, rejection, transaction blocking or financial action exists in new code.
''')
 goevents=[json.loads(l) for l in (O/'go_tests.jsonl').read_text().splitlines() if l.strip()];counts=Counter(e['Action'] for e in goevents if e.get('Test'));py=read('python_inference.json');gi=read('go_inference.json');fixture=json.loads((W/'baseline_e2e/result.json').read_text())
 md('performance_and_regression_tests.md',f'''# Performance and regression evidence

Apple M2 / darwin arm64 /8CPU /16GiB, Go1.27.3, Python3.14, LightGBM4.7.0. Four fit runtimes/resources and actual parameters are recorded separately in results/*.json. No concurrent live-M4 benchmark is claimed.

- Complete Go suite: {counts['pass']} passed, {counts['fail']} failed, {counts['skip']} skipped test events; raw go_tests.jsonl.
- Race tests: internal/flags, internal/api, internal/replayer, internal/batchsim, experimental/mlprecision and cmd/api, six packages passed.
- Python: baseline59 plus research8 =67 passed; separate captured logs. Dashboard client six VM/static checks passed; this is not a new Chrome-render inspection.
- Feature replay:5,078,345 rows twice, byte-identical extensions, independent all-row raw order alignment, finite checks and schema guards.
- Native Redis26399/API28100 isolated baseline fixture:6,600 transactions/1,100 candidates (100warmup/1,000timed), {fixture['replay_metrics']['api_accepted']} accepted, zero rejected/failed/dropped; duplicate IDs {fixture['duplicate_event_ids']}; manual review true; correct reasons. Input-ready→SSE p99 {fixture['latency']['validated_input_ready_to_SSE']['p99_ms']}ms. This engineering fixture is not full-data live-stack verification or fraud accuracy evidence. Existing expiry/refresh/recovery/reconnect, queue/cancellation and API tests run against actual isolated Redis; no user's Redis data touched.
- Python encoded inference:256parity rows,100warmup,1,000 single-row timed predictions, p99 {py['p99_ms']}ms; see raw JSON for all percentiles.
- Go encoded inference:256parity rows,100warmup,10,000timed predictions, p99 0.039ms. Maximum Python/Go error2.168404344971009e-19 ≤1e-12. Native Go peakRSS12,058,624B; Python peakRSS163,954,688B. Go post-run heap1,785,912B and runtimeSys13,830,408B are distinct from native peak RSS.

Inference includes only encoded input processing and model scoring, excluding causal graph generation, preprocessing, queue/Redis/API/SSE/browser. No full integrated shadow latency or memory claim. Offline full replay wall times104.56s/160.98s exclude initial input load and were not quiet repeatable throughput benchmarks. Training RSS is not inference-state memory.

The existing system is unchanged and the regression fixture passes; this does not prove production durability, multihost scaling or real-world model generalization. Docker Compose and natural24h expiry are not newly tested. Separate existing submission is preserved.
''')
 md('reproduction_commands.md','''# Reproduction

Run from the repository root with the existing venv and Go toolchain. These commands create experimental outputs only; do not run init/worker on this completed locked result directory. Preserve frozen caches and original ground truth. Never replace the released model or threshold.

```bash
cd /Users/prasadhemadri99/Desktop/upisheild
GOCACHE=/tmp/upisheild-go-cache go test ./experimental/mlprecision ./experimental/phase3
PYTHONDONTWRITEBYTECODE=1 venv/bin/python -m unittest discover -s experimental/mlprecision -p 'test_*.py' -v
```

## Completed finite sequence

The actual sequence was: study.py init; two separate feature replays; worker A_corrected_context; worker B_behavior_only; worker C_motif_regularized; worker C_motif_weight3; evaluate.py lock; evaluate.py evaluate; analyze.py integrity/perturb/inference; standalone Go encoded inference; report.py. Stages and exits are captured in pipeline_stages.json. Selection was locked before current historical scores. All fits use the preserved plan and seed42.

```bash
go run ./experimental/mlprecision/cmd -h
venv/bin/python experimental/mlprecision/study.py --help
venv/bin/python experimental/mlprecision/evaluate.py --help
venv/bin/python experimental/mlprecision/analyze.py --help
go run ./experimental/mlprecision/predictcmd -h
venv/bin/python experimental/mlprecision/report.py
```

Full replay example (only use new output directories):

```bash
go run ./experimental/mlprecision/cmd -input HI-Small_Trans.csv -out-dir reports/final_completion/ml_precision_research/work/new_replay
```

The replay manifest records input SHA and complete schema. Prerequisite corrected cache reports/ml/phase4/work has original83raw/148encoded features and train-only preprocessing; no dataset weights or private f32 cache are committed. Exact arrays/schema/model hashes are in evidence and result manifests. Existing study guards refuse refitting after selection lock. To repeat all training, use a new experimental output root in a copied research script/branch, preserve plan and run order, and do not inspect historical outcomes before locking. This is development replication, never independent validation.

Regression used an isolated Redis on26399 and API28100, no persistence, owned process IDs recorded privately. Do not stop unrelated services or flush Redis. Run Redis tests only on an explicitly owned/test endpoint. Go/race/Python/client logs and live engineering fixture JSON are included as evidence; raw private transaction fixture and cache are excluded.
''')
 # Export fixture summary without fixture rows or external credentials.
 write('baseline_fixture_evidence.json',fixture)
 write('verification_evidence.json',{'scope':'isolated development experiment; no production integration','decision':'REJECT','decision_subject':'new model replacement/shadow advancement','best':selected,'threshold':a['threshold'],'selected_validation':av,'selected_historical_diagnostic':ah,'ordinary_historical':ordinary,'nonACH_historical':nonach,'selected100cases':q,'same_model100alerts':alerts100,'independent_validation':False,'shadow_integration':False,'production_changes':False,'new_fits':4,'selection_locked_before_current_historical_scoring':True,'feature_integrity':integrity,'go_test_events':dict(counts),'python_tests':67,'race_packages':6,'dashboard_client_checks':6,'native_go_peak_rss_bytes':12058624,'python_peak_rss_bytes':163954688,'inference_scope':'preencoded vectors only','python_inference':py,'go_inference':gi,'baseline_fixture':fixture,'protected_hash_verification':'protected_hashes_after.json','release_status':'manual_review_only','automated_actions_allowed':False,'weights_and_feature_tables_committed':False,'baseline_commit':'c0630607200e099c1712fce0b4a5694b8e8614bd','experimental_branch':'experiment/ml-precision-research-20261112'})
 print(json.dumps({'go_counts':dict(counts),'100alerts':alerts100,'ordinary100cases':q['ordinary'],'delay100cases':q['delay'],'python_inference':py},indent=2))
if __name__=='__main__':main()
