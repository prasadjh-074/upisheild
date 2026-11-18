"""Read-only Phase 2 audit: no fit(), no feature dataset output, no threshold tuning."""
from pathlib import Path
import csv,hashlib,json,time,sys,platform
from collections import Counter,defaultdict
import numpy as np
import polars as pl
import lightgbm as lgb
from sklearn.metrics import average_precision_score,roc_auc_score,precision_recall_curve
ROOT=Path(__file__).resolve().parents[3]; OUT=Path(__file__).resolve().parent

def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
 return h.hexdigest()
def metrics(y,p,threshold):
 pred=p>=threshold;tp=int(np.sum(pred&(y==1)));fp=int(np.sum(pred&(y==0)));fn=int(np.sum(~pred&(y==1)));tn=int(np.sum(~pred&(y==0)));pos=int(y.sum())
 order=np.argsort(-p,kind='stable');top={}
 for k in [50,100,500,1000]:
  kk=min(k,len(y));true=int(y[order[:kk]].sum());top[str(k)]={'selected':kk,'tp':true,'precision':true/kk,'recall':true/pos if pos else 0}
 daily={}
 return {'rows':len(y),'positives':pos,'prevalence':float(y.mean()),'threshold':threshold,'tp':tp,'fp':fp,'fn':fn,'tn':tn,'alerts':int(pred.sum()),'precision':tp/(tp+fp) if tp+fp else 0,'recall':tp/pos if pos else 0,'f1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0,'average_precision':float(average_precision_score(y,p)),'roc_auc':float(roc_auc_score(y,p)),'fp_per_1000':1000*fp/len(y),'precision_recall_at_k_split_total':top}

def main():
 eda=json.loads((ROOT/'reports/ml/eda_summary.json').read_text()); manifest=json.loads((ROOT/'event_time/split_manifest.json').read_text())
 paths=[ROOT/p for p in eda['inputs']]
 paths += [ROOT/p for p in ['event_time/lgbm_model.txt','event_time/lgbm_threshold.txt','event_time/release_status.json','lgbm_model.txt','lgbm_threshold.txt','ml/release_status.json','event_time_v3/lgbm_model.txt','event_time_v3/lgbm_threshold.txt','event_time_v3/release_status.json','event_time_v3/ml_features.csv','HI-Small_Patterns.txt','internal/eventtime/features.go','internal/graph/newgraph.go','internal/detectors/features.go','cmd/eventtime/main.go','cmd/streamer/main.go','ml/train_event_time_lgbm.py']]
 before={str(p.relative_to(ROOT)):sha(p) for p in paths}
 for p,v in eda['inputs'].items():assert before[p]==v['sha256'],p
 assert before['event_time/lgbm_model.txt']==manifest['training']['model_sha256']
 assert before['event_time/lgbm_threshold.txt']==manifest['training']['threshold_sha256']
 features=manifest['model_features']; f=pl.read_csv(ROOT/'event_time/ml_features.csv');m=pl.read_csv(ROOT/'event_time/ordered_transactions.csv')
 n=f.height;ts=m['Timestamp'].to_numpy();src=m['SourceRowPosition'].to_numpy();y=f['Is_Laundering'].to_numpy().astype(np.int8)
 assert np.array_equal(f['Timestamp'].to_numpy(),ts) and np.array_equal(y,m['Is_Laundering'].to_numpy())
 assert np.array_equal(m['EventTimePosition'].to_numpy(),np.arange(n)) and np.array_equal(np.sort(src),np.arange(n))
 assert np.all(ts[1:]>=ts[:-1]) and np.all(src[1:][ts[1:]==ts[:-1]]>=src[:-1][ts[1:]==ts[:-1]])
 for s in ['train','validation']:
  e=manifest['split_ranges'][s]['event_time_position_end_exclusive'];assert ts[e-1]<ts[e]
 x=f.select(features).to_numpy().astype(np.float32);assert np.isfinite(x).all()
 assert lgb.__version__==manifest['training']['lightgbm_version']
 model=lgb.Booster(model_file=str(ROOT/'event_time/lgbm_model.txt'));assert model.num_feature()==len(features);assert model.feature_name() in [features,[f'Column_{i}' for i in range(len(features))]]
 threshold=float((ROOT/'event_time/lgbm_threshold.txt').read_text());p=model.predict(x,num_threads=6)
 result={};curves={}
 for split,r in manifest['split_ranges'].items():
  a=r['event_time_position_start_inclusive'];b=r['event_time_position_end_exclusive'];yy=y[a:b];pp=p[a:b];result[split]=metrics(yy,pp,threshold)
  if split in ['validation','test']:
   expected=manifest['training'][split+'_metrics']
   for key in ['precision','recall']:assert np.isclose(result[split][key],expected[key],atol=1e-12)
   assert result[split]['alerts']==expected['alert_count'] and result[split]['tp']==expected['true_positives']
  pr,re,_=precision_recall_curve(yy,pp);take=np.unique(np.linspace(0,len(pr)-1,min(2000,len(pr)),dtype=int));curves[split]={'precision':pr[take].tolist(),'recall':re[take].tolist(),'sampling':'uniform curve-index samples; exact AP reported separately'}
  result[split]['daily_top_k']={}
  for k in [50,100,500,1000]:
   chosen=[];expected_random_tp=0.0
   for day in np.unique(ts[a:b]//86400):
    ids=np.flatnonzero(ts[a:b]//86400==day);expected_random_tp+=min(k,len(ids))*float(yy[ids].mean());order=np.lexsort((src[a:b][ids],ts[a:b][ids],-pp[ids]));chosen.extend(ids[order[:k]].tolist())
   true=int(yy[chosen].sum());result[split]['daily_top_k'][str(k)]={'selected_transactions':len(chosen),'tp':true,'precision':true/len(chosen),'recall':true/int(yy.sum()),'random_within_day_expected_tp':expected_random_tp,'random_within_day_expected_precision':expected_random_tp/len(chosen),'random_within_day_expected_recall':expected_random_tp/int(yy.sum())}
 # Batched inference latency: warm model, fixed 1,024-row batches, no CSV parsing/HTTP.
 model.predict(x[:1024],num_threads=1);times=[]
 for start in np.linspace(0,n-1024,50,dtype=int):
  t=time.perf_counter_ns();model.predict(x[start:start+1024],num_threads=1);times.append((time.perf_counter_ns()-t)/1e6)
 # Full-data temporal diagnosis; no threshold or feature selection from this breakdown.
 late=ts>=1662854400 # 2022-09-11 UTC
 diagnostic={'late':metrics(y[late],p[late],threshold),'earlier':metrics(y[~late],p[~late],threshold)}
 # Exact raw joins of supplied pattern records within the sparse tail.
 tail_rows={};daily=defaultdict(lambda:[0,0]);dev_sources=set(src[:manifest['split_ranges']['validation']['event_time_position_end_exclusive']].tolist());currencies=defaultdict(set);currency_counts=Counter()
 with (ROOT/'HI-Small_Trans.csv').open() as stream:
  rr=csv.reader(stream);next(rr)
  for i,row in enumerate(rr):
   day=row[0][:10];daily[day][0]+=1;daily[day][1]+=int(row[10])
   if row[0]>='2022/09/11':tail_rows[tuple(row)]=tail_rows.get(tuple(row),0)+1
   if i in dev_sources:
    currencies[(row[1],row[2])].add(row[8]);currencies[(row[3],row[4])].add(row[6]);currency_counts[row[8]]+=1
 pattern_types=Counter();tail_pattern_types=Counter();pattern_tail_records=0;kind=None
 with (ROOT/'HI-Small_Patterns.txt').open() as stream:
  for line in stream:
   if line.startswith('BEGIN LAUNDERING ATTEMPT'):
    kind=line.split(' - ',1)[1].split(':',1)[0].strip();pattern_types[kind]+=1
   elif line.startswith('2022/'):
    row=tuple(next(csv.reader([line])))
    if row in tail_rows:tail_pattern_types[kind]+=1;pattern_tail_records+=1
 releases={}
 for rp in ['ml/release_status.json','event_time/release_status.json','event_time_v3/release_status.json']:
  doc=json.loads((ROOT/rp).read_text());assert doc['release_status']=='manual_review_only' and doc['automated_actions_allowed'] is False;releases[rp]='manual_review_only'
 after={str(z.relative_to(ROOT)):sha(z) for z in paths};assert before==after
 report={'audit_gate':'closed_pending_feature_contract_correction','new_models_trained':0,'stored_model_feature_names':model.feature_name(),'feature_order_authority':'hashed split manifest and exact CSV schema; model has positional Column_i names','baseline_reproduction':result,'pr_curves':curves,'daily_capacity_interpretation':'retrospective day-close ranking, not a causal live policy; random-within-day evaluation baseline supplied','historical_test_diagnostic_only':True,'late_period_scoring_diagnostic':diagnostic,'latency':{'scope':'single-thread Python LightGBM 1024-row batches; excludes IO/API/browser','batches':50,'batch_p50_ms':float(np.median(times)),'batch_p95_ms':float(np.percentile(times,95)),'batch_p99_ms':float(np.percentile(times,99)),'amortized_per_row_p50_ms':float(np.median(times)/1024)},'integrity':{'ordered_mapping_and_feature_labels_aligned':True,'source_positions_complete_permutation':True,'timestamp_groups_intact_at_splits':True,'protected_hashes_before':before,'protected_hashes_after':after,'unchanged':True},'currency_dev_only':{'account_nodes':len(currencies),'nodes_with_multiple_currencies':sum(len(v)>1 for v in currencies.values()),'payment_currency_counts':dict(currency_counts)},'generation_metadata':{'available':'HI-Small_Patterns.txt contains attempt type/hop annotations; no original generator configuration or seed identified','attempt_counts_by_type':dict(pattern_types),'tail_pattern_records_exact_raw_join':pattern_tail_records,'tail_pattern_types':dict(tail_pattern_types),'all_tail_raw_rows':sum(tail_rows.values())},'daily_counts':dict(daily),'release_status':releases,'versions':{'python':sys.version,'lightgbm':lgb.__version__,'numpy':np.__version__,'platform':platform.platform()}}
 (OUT/'audit_evidence.json').write_text(json.dumps(report,indent=2)+'\n')
 print(json.dumps({'baseline':result['test'],'currency':report['currency_dev_only']['nodes_with_multiple_currencies'],'tail_pattern_records':pattern_tail_records,'hashes_unchanged':True},indent=2))
if __name__=='__main__':main()
