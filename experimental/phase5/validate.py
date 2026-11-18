"""Frozen-model diagnostics only. No fit(), resampling labels, or threshold tuning."""
import os
os.environ.setdefault('POLARS_MAX_THREADS','4');os.environ.setdefault('OMP_NUM_THREADS','4');os.environ.setdefault('OPENBLAS_NUM_THREADS','2')
from pathlib import Path
import json,csv,time,hashlib,importlib.util
from collections import defaultdict,Counter
from datetime import datetime,timezone
import numpy as np
import polars as pl
import joblib
from sklearn.metrics import average_precision_score,roc_auc_score
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'reports/ml/phase5';W=ROOT/'reports/ml/phase4/work';A=3046861;B=4062781;N=5078345

def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(4194304),b''):h.update(b)
 return h.hexdigest()
def measure(y,p,cut):
 if len(y)==0:return {'rows':0}
 selected=p>=cut;tp=int(np.sum(selected&(y==1)));fp=int(np.sum(selected&(y==0)));pos=int(y.sum());fn=pos-tp
 return {'rows':len(y),'positives':pos,'prevalence':float(y.mean()),'alerts':int(selected.sum()),'alert_rate':float(selected.mean()),'tp':tp,'fp':fp,'fn':fn,'tn':len(y)-pos-fp,'precision':tp/(tp+fp) if tp+fp else 0,'recall':tp/pos if pos else None,'f1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0,'average_precision':float(average_precision_score(y,p)) if pos else None,'roc_auc':float(roc_auc_score(y,p)) if 0<pos<len(y) else None,'fp_per_1000':1000*fp/len(y)}
def causal_queue(scores,timestamps,threshold,capacity):
 if len(scores)!=len(timestamps) or np.any(timestamps[1:]<timestamps[:-1]):raise ValueError('queue requires ordered aligned input')
 used={};chosen=[]
 for i in np.flatnonzero(scores>=threshold):
  day=int(timestamps[i]//86400)
  if capacity is None or used.get(day,0)<capacity:chosen.append(int(i));used[day]=used.get(day,0)+1
 return np.asarray(chosen,dtype=np.int64)
def detection_delays(chosen,sender,timestamps,labels,onsets):
 first={}
 for i in chosen:
  acct=int(sender[i]);t=int(timestamps[i])
  if labels[i]==1 and acct in onsets and t>=onsets[acct] and acct not in first:first[acct]=t-onsets[acct]
 values=np.array(list(first.values()),np.int64)
 return {'incident_sender_accounts':len(onsets),'accounts_with_correct_flag':len(first),'accounts_right_censored_without_correct_flag':len(onsets)-len(first),'detected_fraction':len(first)/len(onsets) if onsets else None,'median_seconds_detected_only':float(np.median(values)) if len(values) else None,'p90_seconds_detected_only':float(np.percentile(values,90)) if len(values) else None,'zero_delay_accounts':int(np.sum(values==0)),'interpretation':'optimistic simulated event-time delay after first labeled sender transaction, conditioned on correctly flagged incident accounts; not measured wall-clock or review completion delay'}
def permutation(keys,seed):
 rng=np.random.default_rng(seed);order=np.argsort(keys,kind='stable');starts=np.r_[0,np.flatnonzero(keys[order][1:]!=keys[order][:-1])+1,len(order)];result=np.arange(len(keys))
 for a,b in zip(starts[:-1],starts[1:]):result[order[a:b]]=rng.permutation(order[a:b])
 return result

def main():
 frozen=json.loads((OUT/'frozen_model_manifest.json').read_text());ledger=json.loads((OUT/'protected_hashes_before.json').read_text());assert sha(ROOT/frozen['model_path'])==frozen['model_sha256'];assert sha(ROOT/frozen['preprocessing_path'])==frozen['preprocessing_sha256']
 pre=frozen['preprocessing_configuration'];x=np.memmap(W/'features.f32',dtype=np.float32,mode='r',shape=tuple(pre['shape']));y=np.load(W/'Is_Laundering.npy',mmap_mode='r');ts=np.load(W/'Timestamp.npy',mmap_mode='r');src=np.load(W/'SourceRowPosition.npy',mmap_mode='r');sender=np.load(W/'FromID.npy',mmap_mode='r');model=joblib.load(ROOT/frozen['model_path']);cut=frozen['threshold'];assert cut==0.09536953007773108
 pv=np.load(W/'predictions/lgb_original_validation.npy');pt=np.load(W/'predictions/lgb_original_historical_test.npy');assert len(pv)==B-A and len(pt)==N-B
 indices=np.linspace(0,len(pt)-1,200,dtype=int);np.testing.assert_allclose(model.predict_proba(np.ascontiguousarray(x[B+indices]))[:,1],pt[indices],rtol=0,atol=1e-12)
 forbidden={'Is_Laundering','Timestamp','FromID','ToID','SourceRowPosition','EventTimePosition','Split','EvaluationSegment'};assert not forbidden&set(pre['matrix_source_features'])
 populations={};context={};daily=[]
 for name,a,b,p in [('validation',A,B,pv),('historical_test',B,N,pt)]:
  yy=np.asarray(y[a:b]);tt=np.asarray(ts[a:b]);populations[name]=measure(yy,p,cut);frame=pl.scan_parquet(W/'features.parquet').slice(a,b-a).select('PaymentCurrency','ReceivingCurrency','PaymentFormat').collect(engine='streaming');context[name]={}
  for field in frame.columns:
   values=frame[field].to_numpy();context[name][field]=[{field:value,**measure(yy[values==value],p[values==value],cut)} for value in sorted(set(values))]
  for day in np.unique(tt//86400):
   mask=tt//86400==day;daily.append({'population':name,'utc_date':datetime.fromtimestamp(int(day)*86400,timezone.utc).strftime('%Y-%m-%d'),**measure(yy[mask],p[mask],cut)})
  for label,mask in [('ordinary',tt<1662854400),('sparse_tail',tt>=1662854400)]:populations[name+'_'+label]=measure(yy[mask],p[mask],cut)
 (OUT/'generalization_diagnostic_metrics.json').write_text(json.dumps({'independent_validation_performed':False,'threshold_fixed':cut,'populations':populations,'by_currency_and_format':context,'daily':daily},indent=2)+'\n')
 # Pattern metadata is joined for evaluation only; never a predictor.
 spec=importlib.util.spec_from_file_location('known_patterns',ROOT/'ml/evaluate_pattern_recall.py');patterns_module=importlib.util.module_from_spec(spec);spec.loader.exec_module(patterns_module);records=patterns_module.load_patterns(ROOT/'HI-Small_Patterns.txt');matches=patterns_module.join_exactly(ROOT/'HI-Small_Trans.csv',records);assert len(records)==3209
 inverse=np.empty(N,dtype=np.int64);inverse[src]=np.arange(N);annotated=[];train_types=set();train_attempts=set()
 for r in records:
  positions=matches[r['raw']];assert len(positions)==1;source=positions[0];event=int(inverse[source]);assert y[event]==1
  annotated.append({'event':event,'source':source,'type':r['pattern'],'attempt':r['ring_id']})
  if event<A:train_types.add(r['pattern']);train_attempts.add(r['ring_id'])
 pattern_rows=[];attempt_rows=[]
 for typ in sorted(set(r['type'] for r in annotated)):
  subset=[r for r in annotated if r['type']==typ and r['event']>=B];det=sum(pt[r['event']-B]>=cut for r in subset);pattern_rows.append({'type':typ,'present_in_training_records':typ in train_types,'test_listed_positive_rows':len(subset),'detected_listed_rows':int(det),'conditional_recall':det/len(subset) if subset else None,'precision':None,'average_precision':None,'reason_precision_ap_unavailable':'supplied pattern membership enumerates positives only, no assignable negative population'})
 for attempt in sorted(set(r['attempt'] for r in annotated)):
  subset=[r for r in annotated if r['attempt']==attempt and r['event']>=B]
  if not subset:continue
  found=sum(pt[r['event']-B]>=cut for r in subset);attempt_rows.append({'attempt':attempt,'type':subset[0]['type'],'has_listed_training_rows':attempt in train_attempts,'listed_test_rows':len(subset),'detected_test_rows':int(found),'any_test_row_detected':bool(found),'all_listed_test_rows_detected':bool(found==len(subset))})
 pattern_summary={'independent_unseen_pattern_test':False,'total_exact_joined_pattern_rows':len(annotated),'train_pattern_types':sorted(train_types),'test_types_not_in_training_records':[r['type'] for r in pattern_rows if r['test_listed_positive_rows'] and not r['present_in_training_records']],'by_type':pattern_rows,'test_attempt_coverage':attempt_rows,'test_attempts_without_listed_train_rows':sum(not r['has_listed_training_rows'] for r in attempt_rows),'limitations':'new attempt IDs under the already inspected same generator are not independent confirmation; row membership is incomplete for all laundering labels'}
 (OUT/'known_pattern_diagnostics.json').write_text(json.dumps(pattern_summary,indent=2)+'\n')
 # Causal review admission; label is evaluated only after queue admission.
 positive_idx=np.flatnonzero(y==1);first={}
 for event in positive_idx:first.setdefault(int(sender[event]),int(event))
 onsets={acct:int(ts[event]) for acct,event in first.items() if event>=B};queue_rows=[];queue_daily=[]
 for cap in [None,50,100,500,1000]:
  chosen=causal_queue(pt,ts[B:],cut,cap);selected=np.zeros(len(pt),bool);selected[chosen]=True;yy=np.asarray(y[B:]);tt=np.asarray(ts[B:]);true=int(yy[chosen].sum());row={'daily_capacity':cap,'selected_alerts':len(chosen),'tp':true,'fp':len(chosen)-true,'precision':true/len(chosen) if len(chosen) else 0,'recall':true/int(yy.sum()),'alert_rate':len(chosen)/len(yy),'false_positive_per_1000_transactions':1000*(len(chosen)-true)/len(yy),'delay':detection_delays(chosen,sender[B:],tt,yy,onsets)};queue_rows.append(row)
  for day in np.unique(tt//86400):
   ids=np.flatnonzero((tt//86400==day)&selected);tp=int(yy[ids].sum());queue_daily.append({'daily_capacity':'unlimited' if cap is None else cap,'utc_date':datetime.fromtimestamp(int(day)*86400,timezone.utc).strftime('%Y-%m-%d'),'selected_alerts':len(ids),'tp':tp,'fp':len(ids)-tp})
 (OUT/'causal_review_queue.json').write_text(json.dumps({'evaluation':'historical diagnostic only','queue_order':'event timestamp then source row; first K above fixed threshold per UTC day; no future-score sorting','prediction_boundary':'completed observed ledger transaction','rows':queue_rows,'daily':queue_daily},indent=2)+'\n')
 with (OUT/'causal_daily_alerts.csv').open('w') as f:writer=csv.DictWriter(f,fieldnames=list(queue_daily[0]));writer.writeheader();writer.writerows(queue_daily)
 # Grouped label-blind perturbations; these are offline stress tests, not features.
 sources=pre['matrix_source_features'];basic=set(pre['feature_groups']['basic']);groups={'payment_format':[i for i,s in enumerate(sources) if s=='PaymentFormat'],'currency_identity':[i for i,s in enumerate(sources) if s in ['PaymentCurrency','ReceivingCurrency']],'current_amounts':[i for i,s in enumerate(sources) if s in ['LogPaidAmount','LogReceivedAmount']],'temporal_history':list(set(pre['feature_groups']['basic_temporal'])-basic),'graph_history':list(set(pre['feature_groups']['basic_graph'])-basic),'currency_history':list(set(pre['feature_groups']['basic_currency'])-basic)}
 gain=model.booster_.feature_importance(importance_type='gain');source_gain=defaultdict(float)
 for name,g in zip(sources,gain):source_gain[name]+=float(g)
 total=sum(source_gain.values());importance=[{'source_feature':name,'gain':g,'gain_share':g/total} for name,g in sorted(source_gain.items(),key=lambda r:-r[1])]
 permutation_rows=[]
 for population,a,b,basep in [('validation',A,B,pv),('ordinary_historical_test',B,B+int(np.sum(ts[B:]<1662854400)),pt[:int(np.sum(ts[B:]<1662854400))])]:
  base=np.asarray(x[a:b]);yy=np.asarray(y[a:b]);day=np.asarray(ts[a:b]//86400);base_ap=float(average_precision_score(yy,basep));paid=[i for i,s in enumerate(sources) if s=='PaymentCurrency'];received=[i for i,s in enumerate(sources) if s=='ReceivingCurrency'];codes1=np.argmax(base[:,paid],axis=1);codes2=np.argmax(base[:,received],axis=1);key=day*(len(paid)*len(received))+codes1*len(received)+codes2
  for name,cols in groups.items():
   if population!='validation' and name!='payment_format':continue
   for seed in [42,43]:
    keys=day if name=='currency_identity' else key;order=permutation(keys,seed);perturbed=np.array(base,copy=True,order='C');perturbed[:,cols]=base[order[:,None],np.asarray(cols)[None,:]];pp=model.predict_proba(perturbed)[:,1];m=measure(yy,pp,cut);permutation_rows.append({'population':population,'group':name,'seed':seed,'permuted_columns':len(cols),'strata':'UTC day' if name=='currency_identity' else 'UTC day × payment currency × receiving currency','baseline_ap':base_ap,'permuted_ap':m['average_precision'],'ap_drop':base_ap-m['average_precision'],'metrics':m});del perturbed,pp;print('PERMUTATION',population,name,seed,'AP drop',permutation_rows[-1]['ap_drop'],flush=True)
 (OUT/'shortcut_diagnostics.json').write_text(json.dumps({'independent_generalization_proven':False,'permutation_repeats':2,'permutation_labels_used_for_grouping':False,'importance':importance,'group_permutations':permutation_rows,'forbidden_input_fields':sorted(forbidden),'forbidden_input_fields_present':[],'interpretation':'grouped permutations measure frozen-model dependence, not causality. Correlated features and off-manifold cross-family combinations limit inference. Currency-identity perturbation intentionally mismatches units and is stress-only. No perturbed values were persisted as a feature dataset or used to train/select models.'},indent=2)+'\n')
 after={p:sha(ROOT/p) for p in ledger};assert after==ledger,'frozen input changed';releases={}
 for path in ['ml/release_status.json','event_time/release_status.json','event_time_v2/release_status.json','event_time_v3/release_status.json']:
  d=json.loads((ROOT/path).read_text());assert d['release_status']=='manual_review_only' and d['automated_actions_allowed'] is False;releases[path]='manual_review_only'
 (OUT/'verification_evidence.json').write_text(json.dumps({'frozen_hashes_unchanged':True,'protected_hashes_after':after,'model_prediction_reproduction_rows':200,'model_prediction_absolute_tolerance':1e-12,'threshold_unchanged':cut,'new_model_training_performed':False,'release_status':releases,'independent_validation_performed':False},indent=2)+'\n');print('PHASE5 DIAGNOSTICS COMPLETE',flush=True)
if __name__=='__main__':main()
