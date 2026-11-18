"""Produce Phase4 reports from locked completed experiments; no model fitting."""
from pathlib import Path
import json,hashlib,math,csv,re,subprocess,platform,time
from collections import defaultdict
import numpy as np
import polars as pl
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'reports/ml/phase4';W=OUT/'work';B=4062781;N=5078345

def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(4194304),b''):h.update(b)
 return h.hexdigest()
def pct(n):return '—' if n is None else f'{100*n:.2f}%'
def tab(headers,rows):return '\n'.join(['| '+' | '.join(headers)+' |','| '+' | '.join(['---']*len(headers))+' |']+['| '+' | '.join(str(v).replace('|','/') for v in row)+' |' for row in rows])
def wilson(m):
 n=m.get('alerts',0)
 if not n:return [0,0]
 p=m['tp']/n;z=1.95996398454;d=1+z*z/n;c=(p+z*z/(2*n))/d;h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d;return [c-h,c+h]
def clean_json(v):
 if isinstance(v,float) and not math.isfinite(v):return str(v)
 if isinstance(v,dict):return {k:clean_json(x) for k,x in v.items()}
 if isinstance(v,list):return [clean_json(x) for x in v]
 return v
def main():
 registry=clean_json(json.loads((OUT/'model_experiment_registry.json').read_text()));rows=registry['experiments'];lock=json.loads((OUT/'selection_lock.json').read_text());selected=next(r for r in rows if r['name']==lock['selected_model']);generation=registry['feature_data'];pre=json.loads((W/'preprocessing.json').read_text())
 assert sha(W/'features.parquet')==generation['parquet_sha256'] and sha(W/'features.f32')==generation['matrix_sha256']
 assert len(rows)==13 and all(r['historical_test_scored'] for r in rows)
 assert selected['name']==sorted(rows,key=lambda r:(-r['validation']['average_precision'],-r['validation']['f1'],r['fit_seconds']))[0]['name']
 assert lock['validation_only'] and lock['historical_test_predictions_available_at_lock'] is False
 assert pre['fit_range']==[0,3046861] and not set(pre['matrix_source_features'])&{'Timestamp','Is_Laundering','EvaluationSegment','Split','SourceRowPosition','EventTimePosition','FromID','ToID'}
 for r in rows:
  assert r['validation']['rows']==1015920 and r['validation']['positives']==1083
  assert r['historical_test_diagnostic']['rows']==1015564 and r['historical_test_diagnostic']['positives']==1797
  assert (W/'predictions'/(r['name']+'_historical_test.npy')).stat().st_mtime>=lock['created_unix_time']-1
  r['model_sha256']=sha(ROOT/r['model_path']);r['dataset_sha256']=generation['parquet_sha256']
  (OUT/'results'/(r['name']+'.json')).write_text(json.dumps(clean_json(r),indent=2,allow_nan=False)+'\n')
  for m in [r['validation'],r['historical_test_diagnostic'],*r['historical_test_segments'].values()]:m['precision_wilson95']=wilson(m)
  assert subprocess.run(['git','check-ignore','--quiet',r['model_path']],cwd=ROOT).returncode==0
 for p in [W/'features.parquet',W/'features.f32']:assert subprocess.run(['git','check-ignore','--quiet',str(p.relative_to(ROOT))],cwd=ROOT).returncode==0
 registry['experiments']=rows;registry['source_code_hashes']={str(p.relative_to(ROOT)):sha(p) for p in sorted((ROOT/'experimental/phase4').glob('*.py'))};(OUT/'model_experiment_registry.json').write_text(json.dumps(registry,indent=2)+'\n')
 protected=json.loads((OUT/'protected_hashes_before.json').read_text());after={p:sha(ROOT/p) for p in protected};assert protected==after
 releases={}
 for p in ['ml/release_status.json','event_time/release_status.json','event_time_v2/release_status.json','event_time_v3/release_status.json']:
  d=json.loads((ROOT/p).read_text());assert d['release_status']=='manual_review_only' and d['automated_actions_allowed'] is False;releases[p]={'release_status':d['release_status'],'automated_actions_allowed':False}
 go=(OUT/'go_suite_results.txt').read_text();assert 'FAIL' not in go;python={}
 for p in [*OUT.glob('python*_results.txt'),OUT/'phase4_test_results.txt']:
  s=p.read_text();assert s.rstrip().endswith('OK'),p;python[p.name]=int(re.search(r'Ran (\d+) tests?',s).group(1))
 quality={'protected_hashes_unchanged':True,'protected_hashes_after':after,'all_four_releases':releases,'go_passed_tests':len(re.findall(r'^--- PASS:',go,re.M)),'go_skipped_tests':re.findall(r'^--- SKIP: (.+)$',go,re.M),'python_passed_tests':python,'test_scoring_after_selection_lock_verified':True,'large_artifacts_ignored_by_git':True,'metadata_excluded_from_predictors':True,'no_independent_confirmation':True}
 (OUT/'verification_evidence.json').write_text(json.dumps(quality,indent=2)+'\n')
 baseline=json.loads((ROOT/'reports/ml/phase2/audit_evidence.json').read_text())['baseline_reproduction']['test']
 # Re-evaluate the frozen legacy scorer at the identical Phase4 validation policy.
 # This is post-lock diagnostic evaluation only, never a selection candidate.
 import importlib.util
 spec=importlib.util.spec_from_file_location('phase4_metrics',ROOT/'experimental/phase4/train.py');training=importlib.util.module_from_spec(spec);spec.loader.exec_module(training)
 legacy_path=OUT/'legacy_policy_comparison.json'
 if legacy_path.exists():legacy=json.loads(legacy_path.read_text())
 else:
  import lightgbm as lgb
  manifest=json.loads((ROOT/'event_time/split_manifest.json').read_text());lf=pl.scan_csv(ROOT/'event_time/ml_features.csv').slice(3046861,N-3046861).select(['Is_Laundering',*manifest['model_features']]).collect(engine='streaming');lx=lf.select(manifest['model_features']).to_numpy().astype(np.float32);ly=lf['Is_Laundering'].to_numpy().astype(np.int8);lp=lgb.Booster(model_file=str(ROOT/'event_time/lgbm_model.txt')).predict(lx,num_threads=4);ve=4062781-3046861;lcut,lselection=training.threshold_selection(ly[:ve],lp[:ve]);legacy={'model':'saved_event_time_v1','new_training_performed':False,'validation_only_threshold_selection':lselection,'validation':training.metrics(ly[:ve],lp[:ve],lcut,curve=False),'historical_test':training.metrics(ly[ve:],lp[ve:],lcut,curve=False),'production_threshold_unchanged':True};assert np.isclose(legacy['historical_test']['average_precision'],.0327301104907935);legacy_path.write_text(json.dumps(legacy,indent=2)+'\n')
 comparison=[]
 for r in rows:
  v=r['validation'];d=r['historical_test_diagnostic'];comparison.append([r['name'],r['training_rows'],r['transformed_features'],f"{v['average_precision']:.5f}",pct(v['precision']),pct(v['recall']),pct(v['f1']),f"{d['average_precision']:.5f}",pct(d['precision']),pct(d['recall']),pct(d['f1']),d['alerts'],d['tp'],f"{r['fit_seconds']:.1f}",f"{r['worker_peak_rss_bytes']/1024**3:.2f}"])
 headers=['Model','Training rows','Inputs','Validation AP','Val precision','Val recall','Val F1','Diagnostic test AP','Test precision','Test recall','Test F1','Test alerts','Test TP','Fit sec','Worker peak GiB']
 comparison_md=tab(headers,comparison)
 details=[];costs=[]
 for r in rows:
  for split,m in [('validation',r['validation']),('historical_test',r['historical_test_diagnostic'])]:details.append([r['name'],split,pct(m['precision']),pct(m['recall']),pct(m['f1']),f"{m['average_precision']:.6f}",f"{m['roc_auc']:.6f}",f"{m['fp_per_1000']:.6f}",m['tp'],m['fp'],m['fn'],m['tn']])
  latency=r['latency'];costs.append([r['name'],f"{r['fit_seconds']:.2f}",f"{r['fit_peak_rss_bytes']/1024**3:.3f}",f"{r['worker_peak_rss_bytes']/1024**3:.3f}",f"{latency['single_row_p50_ms']:.4f}",f"{latency['single_row_p95_ms']:.4f}",f"{latency['single_row_p99_ms']:.4f}",f"{latency['batch_p50_ms']:.3f}"])
 (OUT/'metric_details.md').write_text('# Complete measured operating-point metrics\n\n'+tab(['Model','Split','Precision','Recall','F1','AP','ROC-AUC','FP / 1000','TP','FP','FN','TN'],details)+'\n')
 (OUT/'runtime_memory_latency.md').write_text('# Measured model cost\n\n'+tab(['Model','Fit seconds','Fit peak GiB','Worker peak GiB','1-row p50 ms','1-row p95 ms','1-row p99 ms','1024-row batch p50 ms'],costs)+'\n\nRSS uses OS resource.getrusage in isolated candidate processes, including resident memory-map pages and preprocessing-loaded arrays. Fit peak is sampled after fitting; worker peak includes validation/evaluation overhead. Latencies cover predict_proba on already-preprocessed arrays: 100 single-row samples and 20 batches after warmup. They exclude feature generation, preprocessing, API and browser, and do not establish a production latency SLA. Preparation peak memory/time are reported separately in the generation manifest.\n')
 (OUT/'imbalance_strategy_report.md').write_text('# Measured imbalance comparisons\n\n'+tab(['Model','Training strategy','Training rows','Training positives','Training prevalence','Validation AP'],[[r['name'],r['config']['training'],r['training_rows'],r['training_positives'],pct(r['training_prevalence']),f"{r['validation']['average_precision']:.6f}"] for r in rows])+'\n\nOriginal train population: 3,046,861 rows, 2,297 positives. Controlled 100:1 undersampling keeps every positive and randomly samples only training negatives with seed 42: 231,997 rows. Saga/RF additionally use balanced class weights. Full-population SGD compares unweighted and balanced objectives. XGBoost/LightGBM compare positive weights 1 and 10; LightGBM also compares controlled undersampling. Validation/test distributions are unchanged. Sampling and weights alter score calibration, so outputs are uncalibrated risk scores and thresholds are selected on original validation prevalence. No SMOTE was used.\n')
 (OUT/'baseline_comparison.md').write_text('# Phase 4 measured comparison\n\n'+comparison_md+f"\n\nSaved v1 historical reference: AP {baseline['average_precision']:.5f}; precision {pct(baseline['precision'])}; recall {pct(baseline['recall'])}; F1 {pct(baseline['f1'])}; 153 alerts / 10 TP. This reference uses the identical historical test row population but different features and a different validation threshold objective (historical precision target versus Phase4 maximum F1 with minimum 50 validation alerts). AP comparisons concern ranking; operating-point gains cannot be attributed solely to pipeline repair. No results establish independent generalization.\n\n"+'Warnings: '+json.dumps({r['name']:r['warnings'] for r in rows if r['warnings']},indent=2)+'\n\nLogistic saga reached its bounded iteration budget. The two SGD log-loss models are explicitly linear logistic objectives trained by SGD, not disguised tree baselines. Random forest and saga use controlled training-only 100:1 negative/positive samples; full-population SGD and boosting runs preserve the original training distribution.\n')
 with (OUT/'baseline_comparison.csv').open('w') as f:writer=csv.writer(f);writer.writerow(headers);writer.writerows(comparison)
 # Ablations compare one fixed LightGBM family/settings on exactly the same populations.
 full=next(r for r in rows if r['name']=='lgb_original');ablations=[next(r for r in rows if r['name']=='lgb_ablation_'+g) for g in ['basic','basic_temporal','basic_graph','basic_currency']]+[full]
 abrows=[[r['feature_group'],r['transformed_features'],r['training_rows'],f"{r['validation']['average_precision']:.6f}",f"{r['validation']['average_precision']-ablations[0]['validation']['average_precision']:+.6f}",f"{r['historical_test_diagnostic']['average_precision']:.6f}",pct(r['historical_test_diagnostic']['precision']),pct(r['historical_test_diagnostic']['recall']),r['best_iteration']] for r in ablations]
 (OUT/'legacy_policy_comparison.md').write_text('# Legacy baseline under the same experimental threshold rule\n\n'+tab(['Scorer','Validation AP','Validation precision','Validation recall','Historical test AP','Test precision','Test recall','Test F1'],[['Frozen v1',f"{legacy['validation']['average_precision']:.6f}",pct(legacy['validation']['precision']),pct(legacy['validation']['recall']),f"{legacy['historical_test']['average_precision']:.6f}",pct(legacy['historical_test']['precision']),pct(legacy['historical_test']['recall']),pct(legacy['historical_test']['f1'])],[selected['name'],f"{selected['validation']['average_precision']:.6f}",pct(selected['validation']['precision']),pct(selected['validation']['recall']),f"{selected['historical_test_diagnostic']['average_precision']:.6f}",pct(selected['historical_test_diagnostic']['precision']),pct(selected['historical_test_diagnostic']['recall']),pct(selected['historical_test_diagnostic']['f1'])]])+'\n\nBoth use validation maximum F1 with minimum 50 candidates, fixed original split populations and no test-based threshold tuning. V1 was scored after the Phase4 selection lock and was not a new fitted selection candidate. This comparison separates threshold-objective changes from ranking differences; the pipelines still differ in feature generation, raw context and training. The original saved v1 threshold remains untouched.\n')
 (OUT/'feature_ablation_results.md').write_text('# Measured feature ablations\n\n'+tab(['Feature group','Transformed inputs','Training rows','Validation AP','Delta vs basic','Diagnostic test AP','Diagnostic precision','Diagnostic recall','Best iteration'],abrows)+'''\n\nAll five use identical chronological rows, original training prevalence, preprocessing fit on train only, the same LightGBM settings and validation early-stopping/threshold rules. Best iteration can differ under the same early-stopping rule. Basic = current payment/receiving currency, payment format and logged paid/received values. Temporal adds prior counts/recency/history availability. Graph adds distinct peers, pairs, fan flags and count ratios. Currency adds per-currency monetary history, pass ratios, rapid-forwarding proxy and rolling amount deviation. All uses their union. Missing indicators accompany their source families; one-hot vocabulary/scales fit train only.\n\nNo feature was selected by historical-test AP. Impurity/gain/coefficient importances describe these fitted models, not causal effects. Category/context strength may reflect synthetic generator shortcuts; no proof of real-world laundering intent is implied.\n''')
 # Threshold/capacity tables retain both global and retrospective daily definitions.
 cap=[]
 for split,m in [('validation',selected['validation']),('historical_test',selected['historical_test_diagnostic'])]:
  for k,z in m['at_k'].items():cap.append([split,'whole split',k,z['selected'],z['tp'],pct(z['precision']),pct(z['recall']),'—'])
  for k,z in m['retrospective_daily_top_k'].items():cap.append([split,'day-close quota',k,z['selected'],z['tp'],pct(z['precision']),pct(z['recall']),pct(z['random_within_day_expected_precision'])])
 thresholds=[[r['name'],f"{r['threshold_selection']['selected_threshold']:.12g}",r['threshold_selection']['alerts'],pct(r['threshold_selection']['precision']),pct(r['threshold_selection']['recall']),pct(r['threshold_selection']['f1']),r['threshold_selection']['selected_reaches_20pct_all_three']] for r in rows]
 (OUT/'threshold_analysis.md').write_text('# Validation-only thresholds and review workload\n\n'+tab(['Candidate','Validation threshold','Val alerts','Val precision','Val recall','Val F1','Val 20/20/20 goal'],thresholds)+'\n\nThreshold policy was fixed before fitting: maximize validation F1 among thresholds with at least 50 candidates, then prefer higher recall/lower threshold on ties. Test labels never select or adjust a threshold. Aspirational goals are reported separately and are not a replacement production promotion policy. Class-weighted/undersampled probability outputs are uncalibrated scores; they must not be shown as verified laundering probabilities.\n\nSelected validation candidate workload:\n\n'+tab(['Population','Budget unit','K','Selected','TP','Precision','Recall','Random/day expected precision'],cap)+'\n\nRanking-only @K tables select from all rows and can include scores below the alert threshold. Fixed-threshold causal queue/cap results are reported separately in `manual_review_capacity.md`. Whole-split top-K and per-day top-K are different populations. Daily ranking is retrospective day-close triage; it is not a causal live admission policy. Sparse label-dense tail days can increase daily precision even under random selection, hence the random-within-day expectation. No quota result is advertised as independent model improvement or live time-to-flag evidence. Transaction quotas do not measure connected review-case workload.\n')
 # Selected model error diagnostics after selection is locked.
 frame=pl.scan_parquet(W/'features.parquet').slice(B,N-B).select('PaymentFormat','PaymentCurrency','ReceivingCurrency','FromID','ToID').collect(engine='streaming');y=np.load(W/'Is_Laundering.npy',mmap_mode='r')[B:];p=np.load(W/'predictions'/(selected['name']+'_historical_test.npy'));cut=selected['threshold_selection']['selected_threshold'];pred=p>=cut;errorgroups={}
 for c in ['PaymentFormat','PaymentCurrency']:
  values=frame[c].to_numpy();stats=[]
  for value in sorted(set(values)):
   mask=values==value;tp=int(np.sum(mask&pred&(y==1)));fp=int(np.sum(mask&pred&(y==0)));pos=int(y[mask].sum());stats.append({'value':value,'rows':int(mask.sum()),'positives':pos,'prevalence':float(y[mask].mean()),'tp':tp,'fp':fp,'fn':pos-tp,'precision':tp/(tp+fp) if tp+fp else None,'recall':tp/pos if pos else None})
  errorgroups[c]=stats
 train_from=np.load(W/'FromID.npy',mmap_mode='r')[:3046861];train_to=np.load(W/'ToID.npy',mmap_mode='r')[:3046861];known=np.union1d(train_from,train_to);both=np.isin(frame['FromID'].to_numpy(),known)&np.isin(frame['ToID'].to_numpy(),known);entity=[]
 for label,mask in [('both_endpoints_seen_in_train',both),('at_least_one_endpoint_unseen_in_train',~both)]:
  tp=int(np.sum(mask&pred&(y==1)));fp=int(np.sum(mask&pred&(y==0)));pos=int(y[mask].sum());entity.append({'group':label,'rows':int(mask.sum()),'positives':pos,'tp':tp,'fp':fp,'fn':pos-tp,'precision':tp/(tp+fp) if tp+fp else None,'recall':tp/pos if pos else None})
 # Fixed-threshold queues: causal admission versus retrospective daily ranking.
 capacity_rows=[];daily_inventory=[];capacity_evidence={}
 for split,a,b in [('validation',3046861,4062781),('historical_test',4062781,5078345)]:
  yy=np.load(W/'Is_Laundering.npy',mmap_mode='r')[a:b];tt=np.load(W/'Timestamp.npy',mmap_mode='r')[a:b];ss=np.load(W/'predictions'/(selected['name']+'_'+split+'.npy'));dd=tt//86400;positive=int(yy.sum());capacity_evidence[split]={}
  for day in np.unique(dd):
   ids=np.flatnonzero(dd==day);eligible=ids[ss[ids]>=cut];true=int(yy[eligible].sum());daily_inventory.append([split,int(day),len(ids),int(yy[ids].sum()),len(eligible),true,len(eligible)-true])
  for k in [50,100,500,1000]:
   for policy in ['causal_first_K_above_threshold','retrospective_best_K_above_threshold']:
    chosen=[]
    for day in np.unique(dd):
     ids=np.flatnonzero((dd==day)&(ss>=cut));take=ids[:k] if policy.startswith('causal') else ids[np.argsort(-ss[ids],kind='stable')[:k]];assert len(take)<=k;chosen.extend(take.tolist())
    true=int(yy[chosen].sum());count=len(chosen);entry={'selected':count,'tp':true,'fp':count-true,'precision':true/count if count else 0,'recall':true/positive,'original_population_rows':len(yy),'original_population_positives':positive};capacity_evidence[split][policy+'_'+str(k)]=entry;capacity_rows.append([split,policy,k,count,true,count-true,pct(entry['precision']),pct(entry['recall'])])
 (OUT/'manual_review_capacity.json').write_text(json.dumps(capacity_evidence,indent=2)+'\n')
 (OUT/'manual_review_capacity.md').write_text('# Fixed-threshold manual-review queue analysis\n\n'+tab(['Population','Policy','Daily K','Selected transactions','TP','FP','Precision','Recall'],capacity_rows)+'\n\nThese are offline evaluations of the locked validation threshold. Causal first-K admits the first K above-threshold transactions in timestamp/source order per UTC day; it never looks at later scores. Retrospective best-K uses the full day of scores and is explicitly day-close triage. Neither policy approves, rejects or blocks money; the unit is individual review candidates, not connected cases. All four budgets were predefined comparison points, not selected using test results. Recall uses every positive in the original complete population, including the sparse tail. Boundary days can be partial. The ranking-only @K tables elsewhere may fill slots below threshold; this table does not.\n\n'+tab(['Population','UTC epoch day','Rows','Positives','Above-threshold alerts','TP','FP'],daily_inventory)+'\n')
 errors={'selected_model':selected['name'],'selection_locked_before_analysis':True,'context_groups':errorgroups,'entity_generalization':entity,'samples':selected['error_samples_diagnostic_only']};(OUT/'error_analysis.json').write_text(json.dumps(errors,indent=2)+'\n')
 segrows=[[name,m['rows'],m.get('positives',0),pct(m.get('prevalence')),m.get('alerts',0),m.get('tp',0),m.get('fp',0),pct(m.get('precision')),pct(m.get('recall')),f"{m['average_precision']:.6f}" if m.get('average_precision') is not None else '—'] for name,m in selected['historical_test_segments'].items()]
 (OUT/'error_analysis.md').write_text('# Selected-model diagnostic error analysis\n\n'+tab(['Segment','Rows','Positives','Prevalence','Alerts','TP','FP','Precision','Recall','AP'],segrows)+'\n\nThe full original test remains the primary diagnostic population. Neither segment was removed or used to choose a model/threshold. The 1,108-row sparse tail has 655 positives and is tied to supplied pattern scenarios; its high prevalence is not representative of ordinary traffic. Source identity and exact pattern trace were established in Phase3.\n\n'+tab(['Endpoint-history group','Rows','Positives','TP','FP','FN','Precision','Recall'],[[z['group'],z['rows'],z['positives'],z['tp'],z['fp'],z['fn'],pct(z['precision']),pct(z['recall'])] for z in entity])+'\n\nCurrency/payment-format breakdowns, prevalence, sample counts and labeled FP/FN examples are in `error_analysis.json`. These post-selection diagnostics are not a license to tune again on historical test. Scores do not prove intent, and feature importance does not establish causality.\n')
 (OUT/'data_integrity_report.md').write_text('# Full data and preprocessing integrity\n\n'+json.dumps(generation['quality'],indent=2)+'\n\nThe complete table has 5,078,345 rows and 5,177 raw benchmark labels; it is not the 526-row sample. Full generation emitted every row. The original phase3 sample was cross-checked against all its 83 features/metadata, including exact decimal monetary values, after Parquet conversion. Parquet preserves fixed-point money as Decimal(25,6); model inputs deliberately convert to float32. Empty history fields remain null in the source Parquet. Both model metadata and schema/hash are recorded.\n\n'+tab(['Population','Segment','Rows','Positive labels','Prevalence'],[[z['Split'],z['EvaluationSegment'],z['rows'],z['positives'],f"{100*z['positive_prevalence']:.5f}%"] for z in generation['populations']])+'\n\nPreprocessing was fitted on train positions [0,3046861). It uses deterministic log transforms for non-logged numeric fields, constant-zero imputation plus train-observed missing indicators, train-only means/scales and train-only categorical vocabularies with unknown buckets. The resulting matrix has 148 inputs from 83 raw features. No target, timestamp, account ID, source position, split or scenario segment is a predictor.\n\n'+tab(['Evaluation population','Unique accounts','Accounts seen in train','Both endpoints seen, transaction fraction'],[[k,v['distinct_accounts'],v['accounts_seen_in_train'],pct(v['transaction_endpoints_both_seen_in_train_fraction'])] for k,v in generation['account_overlap'].items()])+'\n\nPayment format and native currency context may be generator artifacts, despite being legitimately available on the recorded transaction. Same-day identity/label-derived scenario fields are excluded. Received-side amounts require completed observed-ledger scoring; payment initiation is outside this contract. No reviewer data was loaded. Raw source hashing and 29 protected artifact/code hashes are verified in `verification_evidence.json`.\n')
 (OUT/'independent_confirmation.md').write_text('''# Independent confirmation assessment

No genuinely untouched compatible local dataset or later labeled window was found. The local HI-Small source and chronological test have been examined; the LI-Small source was already evaluated in the November 5 confirmation study and cannot be reused as a fresh holdout. No held-out claim is restored by a new model name or split.

Primary-source candidates were checked on 2026-11-11:

- [IBM AML-Data](https://github.com/IBM/AML-Data/blob/main/README.md) documents the current synthetic virtual-world transaction family. Another file from that family can test transport to a different scenario, but is not bank-confirmed real-world validation.
- [IBM AMLSim](https://github.com/IBM/AMLSim/blob/master/README.md) is an alternate simulator. A newly generated, documented seed/horizon could provide a separate synthetic generator test, subject to field/label/currency compatibility. Existing AMLSim material in this project has already been used for analysis. No new run is claimed here.
- [Elliptic2's paper](https://arxiv.org/abs/2404.19109) describes labeled Bitcoin subgraphs. Its prediction unit and supplied fields differ from this recorded-ledger transaction model, so it is not a drop-in independent confirmation set.

Before confirmation, obtain a new later observed-ledger window or genuinely independent compatible dataset with documented timestamp precision/timezone, stable sender/receiver identity, paid and received values and units, transaction format, independent trusted transaction-level labels, label latency and sampling policy. Preserve population prevalence and all negative rows. Do not map AI review opinions into labels or invent FX fields. Freeze model/preprocessing/threshold before accessing confirmation labels; report unknown entities/currencies and the complete population. All Phase4 results remain development/diagnostic.
''')
 v=selected['validation'];d=selected['historical_test_diagnostic'];topimp=selected['feature_importance'][:20]
 (OUT/'model_selection_report.md').write_text(f'''# Locked validation model selection

Selected candidate: **{selected['name']}**. Here `original` means Phase4 training on the original class distribution, not the historical deployed model. It was selected solely by validation AP, then validation F1 and fit cost. The selection lock was written before any historical-test prediction files; file-time checks and worker guards verify this ordering. Dataset integrity/prevalence were audited beforehand; the score-inspection lock concerns candidate model predictions and metrics. The plan bounded 13 fits across logistic saga/SGD, random forest, XGBoost and LightGBM plus imbalance/ablation variants. No search was extended using test outcomes.

| Measure | Validation | Historical test (diagnostic) |
| --- | --- | --- |
| Rows / positives | {v['rows']} / {v['positives']} | {d['rows']} / {d['positives']} |
| Prevalence | {100*v['prevalence']:.5f}% | {100*d['prevalence']:.5f}% |
| Precision | {pct(v['precision'])} | {pct(d['precision'])} |
| Recall | {pct(v['recall'])} | {pct(d['recall'])} |
| F1 | {pct(v['f1'])} | {pct(d['f1'])} |
| Average precision | {v['average_precision']:.6f} | {d['average_precision']:.6f} |
| ROC-AUC | {v['roc_auc']:.6f} | {d['roc_auc']:.6f} |
| TP / FP / FN / TN | {v['tp']} / {v['fp']} / {v['fn']} / {v['tn']} | {d['tp']} / {d['fp']} / {d['fn']} / {d['tn']} |
| Precision Wilson 95% interval | {pct(v['precision_wilson95'][0])}–{pct(v['precision_wilson95'][1])} | {pct(d['precision_wilson95'][0])}–{pct(d['precision_wilson95'][1])} |

Validation-only threshold: `{cut:.17g}`. Validation 20/20/20 goal met: **{v['goals_met']}**. Historical diagnostic 20/20/20 goal met: **{d['goals_met']}**. Stretch precision/recall 40/40 at this threshold: validation **{v['precision']>=.4 and v['recall']>=.4}**, historical diagnostic **{d['precision']>=.4 and d['recall']>=.4}**. These are experimental results, not independent confirmation or release approval.

Fit time {selected['fit_seconds']:.2f}s; worker peak RSS {selected['worker_peak_rss_bytes']/1024**3:.2f} GiB. Single-row preprocessed model inference p50/p95/p99: {selected['latency']['single_row_p50_ms']:.4f}/{selected['latency']['single_row_p95_ms']:.4f}/{selected['latency']['single_row_p99_ms']:.4f} ms from 100 samples. This excludes feature generation, preprocessing, IO, API/SSE and browser. A p99 from 100 samples is a small benchmark, not a serving SLA.

{tab(['Transformed feature','Source feature','Importance'],[[z['feature'],z['source_feature'],f"{z['importance']:.6g}"] for z in topimp])}

Importance type: {selected['importance_kind']}; interpret as a fitted-model diagnostic, not causality. Account overlap, ordinary/tail segments, false positives and unknown categories are visible in the associated reports. A random forest or different candidate with a better historical test score does not replace the validation-selected model. No production model or threshold changed; all four releases stay manual-review-only.

Next: freeze this development candidate and its complete preprocessing/hash bundle, seek fresh compatible labels, and perform one independent confirmation before any release proposal. Production Go inference compatibility for the new 148-input encoded feature contract has not been implemented or authorized; the current 12-input scorer cannot load it.
''')
 (OUT/'reproduction_instructions.md').write_text('''# Reproduce Phase 4

Use an isolated experimental branch and the original raw CSV. Run from `/Users/prasadhemadri99/Desktop/upisheild`. New output directories are required; historical data/model files are never overwritten.

```sh
mkdir -p reports/ml/phase4/work/deps
venv/bin/python -m pip install --no-deps --target reports/ml/phase4/work/deps xgboost==3.1.3

go run ./experimental/phase3/cmd \\
  -input HI-Small_Trans.csv \\
  -split-manifest event_time/split_manifest.json \\
  -out-dir reports/ml/phase4/work/full_csv \\
  -sample-every 1

POLARS_MAX_THREADS=4 OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 \\
  venv/bin/python experimental/phase4/prepare.py
PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=4 \\
  venv/bin/python experimental/phase4/train.py
venv/bin/python experimental/phase4/summarize.py
.venv-ml-tools/bin/python experimental/phase4/plot_results.py
```

The recorded run used Python/NumPy/sklearn/LightGBM versions in each result and isolated XGBoost 3.1.3. Preparing an already-existing Parquet output is refused; choose a new workspace for a clean reproduction. Successful training resumes completed candidate files only under the identical fixed plan; failures stop the runner and remain in logs. New independent runs should use a fresh directory rather than reusing model results. Model parameters, seeds, input/model hashes, thread counts, training time, peak RSS and latency appear in the registry.

The full CSV was verified against its generator hash, converted to Zstd Parquet, cross-checked against all 526 Phase3 sample rows and then removed only as this phase's own temporary intermediate. The Parquet retains all rows. Monetary sums use exact decimals; model inputs intentionally use float32 after train-fitted transforms. Raw feature version is phase3-causal-currency-v1; model matrix has 148 encoded inputs from 83 raw features.

Large data, memory maps, dependencies, predictions and joblib models remain under ignored `work/`. Do not stage them. No production model/threshold/API/dashboard file is edited. Test scores are guarded behind `selection_lock.json`; the historical test is diagnostic, never a fresh holdout. Review-pilot execution and AI-derived labels are excluded.

Application tests: `go test -count=1 -v ./...`; existing Python suites and new Phase4 regression evidence are saved under this report directory. The one initially failed regression fixture compared different float dtypes; correcting it to compare identical float32 inputs resolved the assertion. No pipeline or model result was changed to fix that fixture.
''')
 summary=f'''# UPIShield Phase 4 completed experiments

All corrected features were generated for **5,078,345 rows** and stored in verified Parquet ({generation['parquet_bytes']:,} bytes). Training-only preprocessing produces a {generation['matrix_shape'][1]}-column float32 matrix from 83 causal source features. Original validation/test populations were not rebalanced. Thirteen bounded candidate fits completed; model/feature/data hashes and costs are recorded. Model selection was locked on validation before historical-test scoring.

**Selected by validation: {selected['name']}**. At validation-only threshold {cut:.9g}: validation precision/recall/F1 **{pct(v['precision'])}/{pct(v['recall'])}/{pct(v['f1'])}**; historical diagnostic **{pct(d['precision'])}/{pct(d['recall'])}/{pct(d['f1'])}**, AP **{d['average_precision']:.5f}**. Test-only improvements are not independent generalization.

{comparison_md}

Deliverables: `full_feature_generation_manifest.json`, `data_integrity_report.md`, `model_experiment_registry.json`, `baseline_comparison.md`/CSV, `figures/`, `threshold_analysis.md`, `feature_ablation_results.md`, `error_analysis.md`/JSON, `model_selection_report.md`, `independent_confirmation.md`, `reproduction_instructions.md`, `verification_evidence.json` and raw experiment/test logs.

Verification: {quality['go_passed_tests']} passing Go tests; {sum(python.values())} passing Python tests; Redis skips explicitly named in verification evidence; {len(protected)} protected hashes unchanged. Four release files remain manual-review-only, automated actions false. The working Go API/dashboard, models and saved threshold remain untouched. No review pilot, production deployment or GitHub push occurred.

Limitations: no compatible untouched confirmation window; synthetic generation/scenario artifacts remain possible; logistic saga hit its iteration cap; receiving-side features assume completed-ledger availability; most evaluation endpoints also occur in training; daily quotas are retrospective and distorted by sparse high-prevalence days; no encoded Phase4 model is integrated with production inference. These results improve development evidence, not production readiness.
'''
 (OUT/'PHASE4_REPORT.md').write_text(summary)
 print(json.dumps({'selected':selected['name'],'validation':{k:v[k] for k in ['precision','recall','f1','average_precision']},'historical_test':{k:d[k] for k in ['precision','recall','f1','average_precision','tp','fp','fn','tn']},'go_tests':quality['go_passed_tests'],'python_tests':sum(python.values()),'protected_unchanged':True},indent=2))
if __name__=='__main__':main()
