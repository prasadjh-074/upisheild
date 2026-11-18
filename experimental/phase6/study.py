"""Isolated cross-format study. Historical evaluations are development evidence only."""
import os
os.environ.setdefault('OPENBLAS_NUM_THREADS','2')
os.environ.setdefault('OMP_NUM_THREADS','4')
os.environ.setdefault('POLARS_MAX_THREADS','4')
from pathlib import Path
import json,time,sys,argparse,hashlib,importlib.util,subprocess
from collections import Counter
import numpy as np
import polars as pl
import joblib
from sklearn.metrics import average_precision_score
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'reports/ml/phase6';WORK=OUT/'work';OLD=ROOT/'reports/ml/phase4/work'
A=3046861;B=4062781;N=5078345;CUT=0.09536953007773108

def module(name,path):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
p4=module('phase4',ROOT/'experimental/phase4/train.py')
p5=module('phase5',ROOT/'experimental/phase5/validate.py')
def write(name,value):
 path=OUT/name;path.parent.mkdir(parents=True,exist_ok=True)
 path.write_text(json.dumps(value,indent=2,default=lambda o:o.item() if isinstance(o,np.generic) else str(o))+'\n')
def wilson(k,n):
 if not n:return [None,None]
 z=1.959963984540054;p=k/n;d=1+z*z/n;c=(p+z*z/(2*n))/d;h=z*np.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
 return [float(c-h),float(c+h)]
def measure(y,p,cut):
 d=p5.measure(y,p,cut)
 if len(y):
  d['precision_wilson_95']=wilson(d['tp'],d['alerts']);d['recall_wilson_95']=wilson(d['tp'],d['positives'])
  d['precision_defined']=bool(d['alerts']);d['score_quantiles']={str(q):float(np.quantile(p,q)) for q in [0,.5,.9,.99,1]}
  d['scores_by_label']={str(k):{'rows':int(np.sum(y==k)),'quantiles':{str(q):float(np.quantile(p[y==k],q)) for q in [0,.5,.9,.99,1]}} for k in [0,1] if np.any(y==k)}
 return d

def data():
 pre=json.loads((OLD/'preprocessing.json').read_text());x=np.memmap(OLD/'features.f32',np.float32,'r',shape=tuple(pre['shape']));y=np.load(OLD/'Is_Laundering.npy',mmap_mode='r');ts=np.load(OLD/'Timestamp.npy',mmap_mode='r');f=pl.read_parquet(OLD/'features.parquet',columns=['PaymentFormat'])['PaymentFormat'].to_numpy();return pre,x,y,ts,f

def feature_groups(pre):
 origins=pre['matrix_source_features'];base=set(pre['feature_groups']['basic']);behaviour=sorted((set(pre['feature_groups']['basic_temporal'])|set(pre['feature_groups']['basic_graph']))-base)
 return {'A_frozen':list(range(len(origins))),'B_no_format':[i for i,n in enumerate(origins) if n!='PaymentFormat'],'C_behaviour_graph':behaviour,'D_format_weighted':list(range(len(origins)))}

def positive_format_weights(y,formats):
 """Equalize positive-format contribution with cap 10, then preserve total positive mass."""
 weights=np.ones(len(y),np.float64);counts={str(f):int(np.sum((formats==f)&(y==1))) for f in sorted(set(formats))};present=[f for f,n in counts.items() if n];raw={f:min(10.,float(np.sum(y))/(len(present)*counts[f])) for f in present}
 for f,v in raw.items():weights[(formats==f)&(y==1)]=v
 normal=float(weights[y==1].mean());weights[y==1]/=normal
 return weights,{'training_positive_counts':counts,'raw_positive_multiplier':raw,'normalizer':normal,'positive_multiplier':{f:v/normal for f,v in raw.items()},'negative_multiplier':1.,'positive_weight_mass':float(weights[y==1].sum()),'formula':'min(10,total_positive/(positive_format_count*format_positive)), renormalized to mean 1 across positives; negatives 1; zero-positive formats receive no invented positives'}

def initialize():
 if (OUT/'experiment_plan.json').exists():return
 pre,x,y,ts,fmt=data();WORK.mkdir(exist_ok=True);(OUT/'logs').mkdir(exist_ok=True);(OUT/'results').mkdir(exist_ok=True)
 ledger=json.loads((ROOT/'reports/ml/phase5/protected_hashes_before.json').read_text())
 for folder in ['reports/ml/phase4','reports/ml/phase5']:
  for path in (ROOT/folder).rglob('*'):
   if path.is_file() and 'work' not in path.relative_to(ROOT/folder).parts:ledger[str(path.relative_to(ROOT))]=p5.sha(path)
 write('protected_hashes_before.json',ledger)
 assert p5.sha(ROOT/'reports/ml/phase4/work/models/lgb_original.joblib')=='6f898ce56aee84451e0f0c587a27f6a9d9caa59ea911427cfe84fc1c1f801164'
 populations=[]
 for split,a,b in [('train',0,A),('validation',A,B),('historical_test',B,N)]:
  for name in sorted(set(fmt)):
   mask=fmt[a:b]==name;populations.append({'split':split,'format':str(name),'rows':int(mask.sum()),'positives':int(np.sum(y[a:b][mask])),'prevalence':float(y[a:b][mask].mean()) if mask.any() else None})
 eligible=[r['format'] for r in populations if r['split']=='train' and r['positives']>=100 and next(s['positives'] for s in populations if s['split']=='validation' and s['format']==r['format'])>=30]
 cols=feature_groups(pre);runs=[{'name':k,'columns':v,'format':None,'weighting':k=='D_format_weighted'} for k,v in cols.items() if k!='A_frozen']
 runs += [{'name':'E_'+f.replace(' ','_'),'columns':cols['B_no_format'],'format':f,'weighting':False} for f in eligible]
 weights,info=positive_format_weights(np.asarray(y[:A]),fmt[:A]);np.save(WORK/'D_training_weights.npy',weights)
 plan={'created_unix_time':time.time(),'branch':'experiment/ml-phase6-robustness-20261111','independent_validation':False,'historical_test_already_examined':True,'selection_inputs':'train and validation only; historical results diagnostic, not used to revise this plan','frozen_threshold':CUT,'frozen_manifest':'reports/ml/phase5/frozen_model_manifest.json','preprocessing':'reuse immutable train-fitted Phase4 preprocessing; no test refit','feature_columns':cols,'runs':runs,'lgb_parameters':p4.build({'family':'lgb','positive_weight':1}).get_params(),'early_stopping_rounds':40,'threshold_policy':'validation maximum F1 with at least 50 candidates, ties recall then lower threshold; experimental operating points only, no production-gate relaxation','E_eligibility':'at least 100 positive training and 30 positive validation rows; no feature/threshold fit using test','E_eligible_formats':eligible,'E_unsupported_fallback':'B_no_format model and its validation-only threshold; retain every evaluation transaction','D_weighting':info,'capacities':[25,50,100,200],'capacity_policy':'global per UTC day, first above locked threshold in event-time/source-row order; no sorting by future scores; queue starts at evaluation boundary','behaviour_stress_test':'validation only; permute same feature group within UTC day × format × paid currency × receiving currency, seeds42/43; frozen A and B models; not causal effects','pattern_holdout_policy':'audit exhaustive labels, scenario isolation and state contamination first; do not claim unseen-pattern transfer where purge cannot be established','prohibited':['production changes','reviewer labels','deployment','frozen artifact updates']}
 write('experiment_plan.json',plan);write('format_populations.json',populations)
 print('INITIALIZED',len(runs),'fits; eligible',eligible,flush=True)

def worker(name):
 if (OUT/'evaluation_lock.json').exists() or (OUT/'results'/(name+'.json')).exists():raise RuntimeError('refusing to overwrite a completed or evaluation-locked experimental fit')
 plan=json.loads((OUT/'experiment_plan.json').read_text());r=next(r for r in plan['runs'] if r['name']==name);pre,x,y,ts,fmt=data();cols=r['columns']
 tr=np.arange(A);va=np.arange(A,B)
 if r['format']:
  tr=tr[fmt[:A]==r['format']];va=va[fmt[A:B]==r['format']]
 xt=np.ascontiguousarray(x[tr][:,cols]);xv=np.ascontiguousarray(x[va][:,cols]);model=p4.build({'family':'lgb','positive_weight':1})
 import lightgbm as lgb
 started=time.perf_counter();kw={}
 if r['weighting']:kw['sample_weight']=np.load(WORK/'D_training_weights.npy')
 model.fit(xt,y[tr],eval_set=[(xv,y[va])],eval_metric='average_precision',callbacks=[lgb.early_stopping(40,first_metric_only=True,verbose=False)],**kw)
 pv=model.predict_proba(xv)[:,1];cut,selection=p4.threshold_selection(np.asarray(y[va]),pv);joblib.dump(model,WORK/(name+'.joblib'),compress=3);np.save(WORK/(name+'_validation.npy'),pv)
 imp=model.booster_.feature_importance(importance_type='gain');importance=[{'feature':pre['matrix_features'][cols[i]],'source_feature':pre['matrix_source_features'][cols[i]],'gain':float(imp[i])} for i in np.argsort(-imp)]
 write('results/'+name+'.json',{'name':name,'configuration':r,'model_sha256':p5.sha(WORK/(name+'.joblib')),'model_path':str((WORK/(name+'.joblib')).relative_to(ROOT)),'fit_seconds':time.perf_counter()-started,'best_iteration':model.best_iteration_,'training_rows':len(tr),'training_positives':int(y[tr].sum()),'validation_rows':len(va),'validation_positives':int(y[va].sum()),'threshold':cut,'threshold_selection':selection,'validation':measure(np.asarray(y[va]),pv,cut),'feature_importance':importance,'historical_test_scored':False});print('DONE',name,'validationAP',average_precision_score(y[va],pv),'threshold',cut,flush=True)

def pattern_audit(y,fmt):
 mod=module('patterns',ROOT/'ml/evaluate_pattern_recall.py');records=mod.load_patterns(ROOT/'HI-Small_Patterns.txt');matches=mod.join_exactly(ROOT/'HI-Small_Trans.csv',records);src=np.load(OLD/'SourceRowPosition.npy',mmap_mode='r');inv=np.empty(N,np.int64);inv[src]=np.arange(N);rows=[]
 for r in records:
  assert len(matches[r['raw']])==1;e=int(inv[matches[r['raw']][0]]);assert y[e]==1
  rows.append({'event':e,'source':int(src[e]),'type':r['pattern'],'attempt':r['ring_id'],'format':str(fmt[e]),'raw_payment_format':r['raw'][9]});assert fmt[e]==r['raw'][9]
 assert len({r['event'] for r in rows})==len(rows)==3209
 supplied={r['event'] for r in rows};coverage=[]
 for split,a,b in [('train',0,A),('validation',A,B),('historical_test',B,N)]:
  for f in sorted(set(fmt)):
   pos=int(np.sum((fmt[a:b]==f)&(y[a:b]==1)));rr=[r for r in rows if a<=r['event']<b and r['format']==f];coverage.append({'split':split,'format':f,'positives':pos,'annotated_pattern_positives':len(rr),'unassigned_positive_rows':pos-len(rr)})
 sender=np.load(OLD/'FromID.npy',mmap_mode='r');receiver=np.load(OLD/'ToID.npy',mmap_mode='r');bytype=[]
 for typ in sorted({r['type'] for r in rows}):
  rr=[r for r in rows if r['type']==typ];events=np.array([r['event'] for r in rr]);accounts=np.unique(np.r_[sender[events],receiver[events]]);attempts={r['attempt'] for r in rr};traincount=sum(r['event']<A for r in rr);valcount=sum(A<=r['event']<B for r in rr);testcount=sum(r['event']>=B for r in rr)
  # Audit only: do not fit a misleading partial type holdout.
  blocked=np.isin(sender[:A],accounts)|np.isin(receiver[:A],accounts)
  bytype.append({'type':typ,'attempts':len(attempts),'annotated_train_positives':traincount,'annotated_validation_positives':valcount,'annotated_test_positives':testcount,'formats':dict(Counter(r['format'] for r in rr)),'accounts':len(accounts),'training_rows_touching_any_type_account':int(blocked.sum()),'positive_training_rows_touching_any_type_account':int(y[:A][blocked].sum()),'model_fit_performed':False})
 result={'unique_exact_joins':len(rows),'total_laundering_rows':int(y.sum()),'unassigned_positive_rows':int(y.sum())-len(rows),'coverage_by_format':coverage,'by_type':bytype,'status':'strict_leave_one_pattern_type_out_not_supported','reason':'1968 positive rows lack exhaustive scenario/type provenance. Removing listed rows or accounts cannot certify that the held-out type or near-duplicate generator scenarios are absent from other training rows. Existing rolling-history features also include held-out scenario transactions; clean purged feature regeneration requires complete provenance. No LOPO model is fitted or claimed.','additional_data_required':['complete scenario and type membership for every positive and integration transaction','generator seed/template and duplicate-sequence lineage, including negative lookalikes','scenario-disjoint fresh train/validation/evaluation partitions with replayable causal context','currency/format-diverse instances for each pattern, especially non-ACH','untouched later or independent compatible labeled ledger']}
 write('pattern_holdout_evaluation.json',result);write('work/pattern_rows.json',rows);return rows

def evaluate():
 pre,x,y,ts,fmt=data();plan=json.loads((OUT/'experiment_plan.json').read_text());results={r['name']:json.loads((OUT/'results'/(r['name']+'.json')).read_text()) for r in plan['runs']};lock={n:{'threshold':r['threshold'],'model_sha256':r['model_sha256']} for n,r in results.items()};write('evaluation_lock.json',{'created_unix_time':time.time(),'all_experimental_thresholds_fixed_before_phase6_historical_scoring':True,'historical_test_previously_examined':True,'models':lock,'frozen_threshold':CUT})
 patternrows=pattern_audit(y,fmt);comparison={};queues=[];false_negatives=[];featurestats=[];sources=pre['matrix_source_features']
 for split,a,b in [('validation',A,B),('historical_test',B,N)]:
  yy=np.asarray(y[a:b]);ff=fmt[a:b];tt=np.asarray(ts[a:b]);predictions={'A_frozen':np.load(OLD/('predictions/lgb_original_'+split+'.npy'))};thresholds={'A_frozen':np.full(b-a,CUT)}
  for name in ['B_no_format','C_behaviour_graph','D_format_weighted']:
   r=results[name];m=joblib.load(WORK/(name+'.joblib'));cols=r['configuration']['columns'];p=m.predict_proba(np.ascontiguousarray(x[a:b][:,cols]))[:,1];predictions[name]=p;thresholds[name]=np.full(b-a,r['threshold']);np.save(WORK/(name+'_'+split+'.npy'),p)
  pp=predictions['B_no_format'].copy();cc=thresholds['B_no_format'].copy()
  for r in plan['runs']:
   if not r['format']:continue
   ids=np.flatnonzero(ff==r['format']);m=joblib.load(WORK/(r['name']+'.joblib'));cols=r['columns'];pp[ids]=m.predict_proba(np.ascontiguousarray(x[a+ids][:,cols]))[:,1];cc[ids]=results[r['name']]['threshold']
  predictions['E_format_router']=pp;thresholds['E_format_router']=cc
  for name,p in predictions.items():
   cut=thresholds[name];selected=p>=cut;d={'threshold':CUT if name=='A_frozen' else ('per-format routing' if name.startswith('E_') else results[name]['threshold']),'overall':measure(yy,p,cut),'by_format':{},'by_period':{},'pattern_conditional_recall':{}}
   for f in ['ACH','non-ACH']+sorted(set(ff)):
    if f=='ACH' and f in d['by_format']:continue
    mask=ff!='ACH' if f=='non-ACH' else ff==f;d['by_format'][f]=measure(yy[mask],p[mask],cut[mask])
   for period,mask in [('ordinary',tt<1662854400),('sparse_tail',tt>=1662854400)]:d['by_period'][period]=measure(yy[mask],p[mask],cut[mask])
   for typ in sorted({r['type'] for r in patternrows}):
    ids=np.array([r['event']-a for r in patternrows if r['type']==typ and a<=r['event']<b],dtype=np.int64);d['pattern_conditional_recall'][typ]={'annotated_positive_rows':len(ids),'detected':int(selected[ids].sum()),'recall':float(selected[ids].mean()) if len(ids) else None,'independent_unseen_pattern_evaluation':False}
   comparison.setdefault(name,{})[split]=d
   # The router's probabilities are separately fitted and are not jointly calibrated.
   for capacity in plan['capacities']:
    chosen=p5.causal_queue(p,tt,cut,capacity);admitted=np.zeros(b-a,bool);admitted[chosen]=True
    def admission_metrics(mask):
     n=int(mask.sum());positive=int(yy[mask].sum());kept=admitted&mask;tp=int(yy[kept].sum());alerts=int(kept.sum());return {'rows':n,'positives':positive,'alerts':alerts,'tp':tp,'fp':alerts-tp,'precision':tp/alerts if alerts else None,'recall':tp/positive if positive else None,'precision_wilson_95':wilson(tp,alerts)}
    row={'method':name,'population':split,'capacity':capacity,'overall':admission_metrics(np.ones(b-a,bool)),'by_format':{f:admission_metrics(ff!='ACH' if f=='non-ACH' else ff==f) for f in ['ACH','non-ACH']+sorted(set(ff))},'by_period':{period:admission_metrics(mask) for period,mask in [('ordinary',tt<1662854400),('sparse_tail',tt>=1662854400)]},'daily':[]}
    for day in np.unique(tt//86400):row['daily'].append({'utc_day':int(day),'utc_date':time.strftime('%Y-%m-%d',time.gmtime(int(day)*86400)),**admission_metrics(tt//86400==day)})
    assert all(r['alerts']<=capacity for r in row['daily']);queues.append(row)
   if name=='A_frozen':
    for f in ['ACH','non-ACH']:
     ids=np.flatnonzero((yy==1)&~selected&((ff=='ACH') if f=='ACH' else ff!='ACH'));order=np.lexsort((ids,-p[ids]));false_negatives.extend({'population':split,'format_group':f,'event_time_position':int(a+i),'source_row_position':int(np.load(OLD/'SourceRowPosition.npy',mmap_mode='r')[a+i]),'format':str(ff[i]),'score':float(p[i]),'label':1} for i in ids[order[:25]])
  # All 80 numeric feature distributions by label and format group; original units from Parquet.
  frame=pl.scan_parquet(OLD/'features.parquet').slice(a,b-a).select(pre['numeric_features']+['PaymentCurrency','ReceivingCurrency']).collect(engine='streaming')
  for f in ['ACH','non-ACH']:
   for label in [0,1]:
    mask=(ff=='ACH' if f=='ACH' else ff!='ACH')&(yy==label);part=frame.filter(pl.Series(mask))
    for feature in pre['numeric_features']:
     monetary=('AmountInCurrency' in feature or 'MeanInCurrency' in feature or feature in ['LogPaidAmount','LogReceivedAmount'])
     currency_field='ReceivingCurrency' if feature.startswith('Receiver_') or feature=='LogReceivedAmount' else 'PaymentCurrency'
     strata=[(str(c),part.filter(pl.col(currency_field)==c)) for c in sorted(part[currency_field].unique().to_list())] if monetary else [('dimensionless_or_time_or_count',part)]
     for currency,sub in strata:
      series=sub[feature].cast(pl.Float64);featurestats.append({'population':split,'format':f,'label':label,'feature':feature,'currency_or_unit':currency,'rows':sub.height,'mean':series.mean(),'std':series.std(),'min':series.min(),'p25':series.quantile(.25),'median':series.median(),'p75':series.quantile(.75),'max':series.max()})
  del frame
 write('model_comparison.json',{'historical_results_development_only':True,'new_independent_confirmation':False,'methods':comparison,'E_AP_limitation':'format-router scores are not calibrated across routes; pooled AP is reported descriptively, per-format AP is the reliable comparison','experimental_operating_points_not_production_promotion':True});write('review_capacity_analysis.json',{'admission_policy':plan['capacity_policy'],'simulated_not_measured_serving_or_review_delay':True,'rows':queues});write('frozen_false_negative_samples.json',false_negatives);write('feature_distributions.json',featurestats)
 for name,r in results.items():
  r['historical_test_scored']=True;r['historical_scoring_location']='reports/ml/phase6/model_comparison.json';r['timing_scope']='fit_seconds includes fit, validation prediction, threshold selection and persistence before JSON metrics; not a fit-only benchmark'
  write('results/'+name+'.json',r)
 print('EVALUATION COMPLETE',flush=True)

def perturb():
 pre,x,y,ts,fmt=data();results={name:json.loads((OUT/'results'/(name+'.json')).read_text()) for name in ['B_no_format']};origins=pre['matrix_source_features']
 groups={'rapid_forwarding':[i for i,s in enumerate(origins) if 'RapidForwarding' in s or 'PassRatio' in s],'fan_in_out':[i for i,s in enumerate(origins) if 'Peers' in s or 'FanIn' in s or 'FanOut' in s],'repeated_counterparties':[i for i,s in enumerate(origins) if 'Pair' in s],'velocity_recency':[i for i,s in enumerate(origins) if 'Count' in s or 'SecondsSince' in s or 'HasPrior' in s],'currency_aware_amounts':[i for i,s in enumerate(origins) if 'InCurrency' in s or 'VsPriorCurrencyMean' in s]}
 base=np.asarray(x[A:B]);yy=np.asarray(y[A:B]);codes=[]
 for field in ['PaymentCurrency','ReceivingCurrency','PaymentFormat']:
  ids=[i for i,s in enumerate(origins) if s==field];codes.append(np.argmax(base[:,ids],axis=1))
 keys=np.asarray(ts[A:B]//86400).copy()
 for code in codes:keys=keys*32+code
 rows=[]
 for name in ['A_frozen','B_no_format']:
  cols=list(range(x.shape[1])) if name=='A_frozen' else results[name]['configuration']['columns'];cut=CUT if name=='A_frozen' else results[name]['threshold'];model=joblib.load(OLD/'models/lgb_original.joblib' if name=='A_frozen' else WORK/(name+'.joblib'));p=np.load(OLD/'predictions/lgb_original_validation.npy' if name=='A_frozen' else WORK/(name+'_validation.npy'))
  for group,cc in groups.items():
   positions=[cols.index(i) for i in cc if i in cols]
   for seed in [42,43]:
    order=p5.permutation(keys,seed);changed=np.ascontiguousarray(base[:,cols]);changed[:,positions]=changed[order[:,None],np.asarray(positions)[None,:]];pp=model.predict_proba(changed)[:,1]
    row={'method':name,'group':group,'seed':seed,'columns':len(positions),'baseline_ap':float(average_precision_score(yy,p)),'perturbed_ap':float(average_precision_score(yy,pp)),'non_ACH':measure(yy[fmt[A:B]!='ACH'],pp[fmt[A:B]!='ACH'],cut)};row['ap_drop']=row['baseline_ap']-row['perturbed_ap'];rows.append(row);del changed;print('PERTURB',name,group,seed,row['ap_drop'],flush=True)
 write('behavioural_feature_ablation.json',{'population':'validation only','label_blind_grouping':True,'strata':'UTC day × payment format × paid currency × receiving currency','permutations':rows,'circular_transfers':'not represented by this feature schema; cannot evaluate circular-behaviour sensitivity from these features; annotated CYCLE row recall is reported separately','limitations':'correlated features, incoherent cross-family histories and exchangeability assumptions mean permutation drops are model-dependence diagnostics, not causal or independent behavioral proof; C model is a retrained behavior/graph feature ablation; no perturbed examples used for training or threshold selection'})

def verify():
 ledger=json.loads((OUT/'protected_hashes_before.json').read_text());after={p:p5.sha(ROOT/p) for p in ledger};assert after==ledger
 releases={}
 for path in ['ml/release_status.json','event_time/release_status.json','event_time_v2/release_status.json','event_time_v3/release_status.json']:
  d=json.loads((ROOT/path).read_text());assert d['release_status']=='manual_review_only' and d['automated_actions_allowed'] is False;releases[path]={'release_status':d['release_status'],'automated_actions_allowed':False}
 pre=json.loads((OLD/'preprocessing.json').read_text());x=np.memmap(OLD/'features.f32',np.float32,'r',shape=tuple(pre['shape']));reproduction=[]
 for name in ['A_frozen','B_no_format','C_behaviour_graph','D_format_weighted']:
  if name=='A_frozen':cols=list(range(x.shape[1]));model=joblib.load(OLD/'models/lgb_original.joblib')
  else:
   r=json.loads((OUT/'results'/(name+'.json')).read_text());cols=r['configuration']['columns'];assert p5.sha(WORK/(name+'.joblib'))==r['model_sha256'];model=joblib.load(WORK/(name+'.joblib'))
  for population,a,b in [('validation',A,B),('historical_test',B,N)]:
   path=OLD/('predictions/lgb_original_'+population+'.npy') if name=='A_frozen' else WORK/(name+'_'+population+'.npy');cached=np.load(path,mmap_mode='r');indices=np.linspace(0,b-a-1,200,dtype=int);actual=model.predict_proba(np.ascontiguousarray(x[a+indices][:,cols]))[:,1];err=float(np.max(np.abs(actual-cached[indices])));assert err<=1e-12;reproduction.append({'method':name,'population':population,'fixed_rows':200,'maximum_absolute_error':err})
 write('verification_evidence.json',{'prediction_reproduction':reproduction,'protected_file_count':len(ledger),'all_protected_hashes_unchanged':True,'releases':releases,'frozen_threshold':CUT,'frozen_model_sha256':p5.sha(OLD/'models/lgb_original.joblib'),'production_application_modified':False,'independent_validation_performed':False,'review_pilot_run':False})

def main():
 parser=argparse.ArgumentParser();parser.add_argument('stage',choices=['initialize','worker','run','evaluate','perturb','verify']);parser.add_argument('--name');args=parser.parse_args()
 if args.stage=='initialize':initialize()
 elif args.stage=='worker':worker(args.name)
 elif args.stage=='run':
  initialize();plan=json.loads((OUT/'experiment_plan.json').read_text())
  for r in plan['runs']:
   if (OUT/'results'/(r['name']+'.json')).exists():continue
   with (OUT/'logs'/(r['name']+'.txt')).open('w') as f:out=subprocess.run([sys.executable,__file__,'worker','--name',r['name']],cwd=ROOT,stdout=f,stderr=subprocess.STDOUT)
   if out.returncode:raise RuntimeError('failed '+r['name']+'; see log')
   print('COMPLETED',r['name'],flush=True)
 elif args.stage=='evaluate':evaluate()
 elif args.stage=='perturb':perturb()
 else:verify()
if __name__=='__main__':main()
