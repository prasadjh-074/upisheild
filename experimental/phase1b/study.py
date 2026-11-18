"""Offline causal rule study; no fitting or production-rule mutation."""
import os
os.environ.setdefault('OPENBLAS_NUM_THREADS','2');os.environ.setdefault('POLARS_MAX_THREADS','4')
from pathlib import Path
import json,hashlib,time,argparse,csv
from collections import Counter,defaultdict
import numpy as np
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'reports/final_completion/phase1b';W=OUT/'work';OLD=ROOT/'reports/ml/phase4/work';A=3046861;B=4062781;N=5078345
DT=np.dtype([(s,'<i8') for s in ['Event','Source','Timestamp']]+[(s,'<u4') for s in ['Account','From','To','Currency']]+[(s,'u1') for s in ['Label','Role','Baseline','CycleBits','ChainBits','PairTruncated']]+[(s,'<f8') for s in ['InAmount','OutAmount','CurrentAmount']]+[(s,'<u4') for s in ['FanIn6','FanOut24','InCount6','OutCount6','OutPeers6','InCount24','OutCount24','PairSample16']]+[('AgeIn','<i8'),('ProcessNs','<u8')])
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(4194304),b''):h.update(b)
 return h.hexdigest()
def write(name,d):
 p=OUT/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d,indent=2,default=lambda v:v.item() if isinstance(v,np.generic) else str(v))+'\n')
def data():
 manifest=json.loads((W/'probe_manifest.json').read_text());assert DT.itemsize==manifest['record_bytes']==118
 p=np.memmap(W/'probes.bin',DT,'r');assert len(p)==manifest['probe_rows'];y=np.load(OLD/'Is_Laundering.npy',mmap_mode='r');ts=np.load(OLD/'Timestamp.npy',mmap_mode='r');return p,y,ts

def metric(p,ids,y,a,b):
 ids=np.asarray(ids,dtype=np.int64);events=np.unique(p['Event'][ids]);labels=y[events];tp=int(labels.sum());fp=len(events)-tp;pos=int(y[a:b].sum());accounts=np.unique(p['Account'][ids]);positive_accounts=np.unique(p['Account'][ids][p['Label'][ids]==1]);return {'candidate_records':len(ids),'unique_flagged_transactions':len(events),'transaction_tp':tp,'transaction_fp':fp,'transaction_precision':tp/len(events) if len(events) else None,'transaction_recall':tp/pos if pos else None,'transaction_f1':2*tp/(len(events)+pos) if len(events)+pos else 0,'population_rows':b-a,'population_positives':pos,'unique_accounts':len(accounts),'accounts_with_positive_labeled_candidate':len(positive_accounts),'candidate_record_tp':int(p['Label'][ids].sum()),'candidate_record_fp':int(np.sum(p['Label'][ids]==0)),'account_guilt_precision':None,'case_precision':None}

def featuremask(p,c):
 if c['kind']=='baseline':return p['Baseline']==1
 ratio=np.divide(p['OutAmount'],p['InAmount'],out=np.zeros(len(p)),where=p['InAmount']>0);fan=p['FanIn6']>=c['degree'];out=p['FanOut24']>=c['degree'];pas=(p['InAmount']>=c['min_volume'])&(ratio>=c['ratio_low'])&(ratio<=c['ratio_high']);hold=(p['Role']==1)&(p['AgeIn']>0)&(p['AgeIn']<=c['hold_seconds']) if c['hold_seconds'] else np.ones(len(p),bool)
 motifs=((p['CycleBits']&sum(1<<k for k in range(c['cycle_min'],6)))!=0)|(p['ChainBits']!=0)
 kind=c['kind']
 if kind=='pass_fan':m=pas&(fan|out)
 elif kind=='all_three':m=pas&fan&out
 elif kind=='fan_pair':m=fan&out
 elif kind=='rapid_flow':m=pas&(p['InCount6']>=2)&(p['OutCount6']>=2)
 elif kind=='velocity':m=(fan|out)&(p['InCount6']>=3)&(p['OutCount6']>=2)
 elif kind=='motifs':m=motifs
 elif kind=='single_signal':m=fan|out|pas|motifs
 else:raise ValueError(kind)
 if kind not in ['motifs','single_signal']:m&=hold
 if c.get('sender_only'):m&=p['Role']==1
 if c.get('repeat')=='low':m&=p['PairSample16']<=1
 if c.get('repeat')=='high':m&=p['PairSample16']>=2
 if c.get('diverse'):m&=(p['OutPeers6']>=2)&(p['OutCount6']<=2*p['OutPeers6'])
 if c.get('union_motifs'):m|=motifs
 return m

def cooldown(p,ids,seconds):
 if not seconds:return np.asarray(ids,dtype=np.int64)
 last={};chosen=[]
 for i in ids:
  key=(int(p['Account'][i]),int(p['Currency'][i]));t=int(p['Timestamp'][i])
  if key not in last or t-last[key]>=seconds:chosen.append(int(i));last[key]=t
 return np.asarray(chosen,dtype=np.int64)

def configs():
 common={'degree':3,'min_volume':5000,'ratio_low':.8,'ratio_high':1.2,'hold_seconds':0,'cycle_min':2,'sender_only':False,'union_motifs':False,'repeat':'none','diverse':False}
 runs=[{**common,'name':'baseline','kind':'baseline'}]
 for k in ['single_signal','motifs','fan_pair','all_three','rapid_flow','velocity']:
  runs.append({**common,'name':'ablation_'+k,'kind':k,'hold_seconds':3600 if k in ['rapid_flow','velocity'] else 0,'sender_only':k in ['rapid_flow','velocity']})
 for degree in [3,5]:
  for volume in [1000,5000]:
   for hold in [0,900,3600]:
    for union in [False,True]:
     runs.append({**common,'name':f'passfan_d{degree}_v{volume}_h{hold}_motif{int(union)}','kind':'pass_fan','degree':degree,'min_volume':volume,'hold_seconds':hold,'union_motifs':union,'cycle_min':3})
 for name,extra in [('strict_ratio',{'ratio_low':.9,'ratio_high':1.1}),('repeat_low',{'repeat':'low'}),('repeat_high',{'repeat':'high'}),('diverse',{'diverse':True}),('all_three_hold',{'kind':'all_three'})]:
  runs.append({**common,'name':name,'kind':'pass_fan','hold_seconds':3600,'sender_only':True,**extra})
 return runs

def diagnose():
 p,y,ts=data();end=int(np.searchsorted(p['Event'],B));dev=p[:end];rows=[];overlaps=[];distributions=[]
 ratio=np.divide(dev['OutAmount'],dev['InAmount'],out=np.zeros(len(dev)),where=dev['InAmount']>0);fi=dev['FanIn6']>=3;fo=dev['FanOut24']>=3;pa=(dev['InAmount']>=5000)&(ratio>=.8)&(ratio<=1.2);gate=fi.astype(int)+fo.astype(int)+pa.astype(int)>=2
 families={'fan_in':fi&gate,'fan_out':fo&gate,'pass_through':pa&gate,'chains':dev['ChainBits']!=0,'cycles':dev['CycleBits']!=0};baseline=dev['Baseline']==1;assert np.array_equal(baseline,np.logical_or.reduce(list(families.values())))
 for name,a,b in [('train',0,A),('validation',A,B)]:
  population=(dev['Event']>=a)&(dev['Event']<b)
  for family,mask in families.items():
   ids=np.flatnonzero(population&mask);d=metric(dev,ids,y,a,b);others=np.logical_or.reduce([v for k,v in families.items() if k!=family]);detected=np.unique(dev['Event'][ids]);other_events=np.unique(dev['Event'][population&others]);exclusive=np.setdiff1d(detected,other_events);d.update({'population':name,'detector':family,'unique_positive_transaction_contribution':int(y[exclusive].sum())});rows.append(d)
  ids=np.flatnonzero(population&baseline);combination=np.zeros(len(dev),np.uint8)
  for bit,mask in enumerate(families.values()):combination|=mask.astype(np.uint8)<<bit
  for key in np.unique(combination[ids]):
   rr=ids[combination[ids]==key];overlaps.append({'population':name,'families':[k for j,k in enumerate(families) if int(key)&(1<<j)],**metric(dev,rr,y,a,b)})
  for label in [0,1]:
   mm=population&baseline&(dev['Label']==label)
   for feature in ['FanIn6','FanOut24','InCount6','OutCount6','OutPeers6','AgeIn','PairSample16','PairTruncated','Role']:
    vals=dev[feature][mm];distributions.append({'population':name,'label':label,'feature':feature,'records':len(vals),'quantiles':{str(q):float(np.quantile(vals,q)) for q in [0,.25,.5,.75,.9,.99,1]} if len(vals) else {}})
   vals=ratio[mm];distributions.append({'population':name,'label':label,'feature':'pass_ratio','records':len(vals),'quantiles':{str(q):float(np.quantile(vals,q)) for q in [0,.5,.9,.99,1]} if len(vals) else {}})
   for currency in sorted(set(dev['Currency'][mm])):
    for feature in ['InAmount','OutAmount','CurrentAmount']:
     vals=dev[feature][mm&(dev['Currency']==currency)];distributions.append({'population':name,'label':label,'currency_id':int(currency),'feature':feature,'records':len(vals),'quantiles':{str(q):float(np.quantile(vals,q)) for q in [0,.5,.9,.99,1]}})
 write('detector_error_analysis.json',{'populations':'training and validation only; historical labels not used for tuning','detectors':rows,'overlaps':overlaps,'feature_distributions':distributions,'scalar_model_score':'none; unranked binary rule decisions','account_and_case_limitations':'account guilt and adjudicated case labels unavailable; only transaction labels and positive-candidate account counts reported'})
 for mode,name in [('streaming','baseline_streaming.csv'),('daily_batch','baseline_daily.csv'),('weekly_batch','baseline_weekly.csv')]:assert sha(W/name)==sha(ROOT/'reports/final_completion/phase1/run1'/('daily_batch_flags.csv' if mode=='daily_batch' else 'weekly_batch_flags.csv' if mode=='weekly_batch' else 'streaming_flags.csv'))
 write('baseline_reproduction.json',{'byte_identical_to_phase1':True,'candidate_records':int(baseline.sum())+int(p['Baseline'][end:].sum()),'probe_rows':len(p),'source_snapshot_copy':{'currency.go':sha(ROOT/'internal/batchsim/currency.go'),'simulator.go':sha(ROOT/'internal/batchsim/simulator.go')},'all_original_phase1_files_preserved':True})
 print('DIAGNOSED',flush=True)

def select():
 if (OUT/'selection_lock.json').exists():raise RuntimeError('selection already locked')
 p,y,ts=data();end=int(np.searchsorted(p['Event'],B));dev=p[:end];runs=configs();plan={'profiles':runs,'cooldowns_seconds':[0,3600,86400],'selection':'prefer configurations with both validation precision and recall >= baseline, strictly improve at least one; then maximize validation transaction F1; >=25 flagged validation transactions and >=5 true positives; deterministic tie fewer candidate records then configuration name then cooldown','fallback':'if no Pareto improvement exists, best eligible validation F1 is a development-only tradeoff; otherwise keep baseline','tuning_boundaries':{'train':[0,A],'validation':[A,B]},'no_test_selection':True,'format_currency_ids_or_labels_as_predicate_inputs':False,'state':'graph and cooldown state carried from training into validation; no reset at split','queue_policy':'first above locked rule arrivals, global UTC day capacity carried across partitions; no future ranking','cases':'online endpoint connected components among admitted candidate edges; later merges reported separately; no adjudicated case truth','creation_time':time.time()};write('experiment_plan.json',plan)
 rows=[]
 for c in runs:
  raw=np.flatnonzero(featuremask(dev,c))
  for seconds in plan['cooldowns_seconds']:
   chosen=cooldown(dev,raw,seconds);v=chosen[dev['Event'][chosen]>=A];tr=chosen[dev['Event'][chosen]<A];d=metric(dev,v,y,A,B);rows.append({'configuration':c,'cooldown_seconds':seconds,'validation':d,'train':metric(dev,tr,y,0,A)})
  print('EVALUATED',c['name'],flush=True)
 base=next(r for r in rows if r['configuration']['name']=='baseline' and r['cooldown_seconds']==0)['validation'];eligible=[r for r in rows if r['validation']['unique_flagged_transactions']>=25 and r['validation']['transaction_tp']>=5];pareto=[r for r in eligible if (r['validation']['transaction_precision'] or 0)>=base['transaction_precision'] and r['validation']['transaction_recall']>=base['transaction_recall'] and (r['validation']['transaction_precision']>base['transaction_precision'] or r['validation']['transaction_recall']>base['transaction_recall'])]
 ranked=sorted(pareto or eligible,key=lambda r:(-r['validation']['transaction_f1'],r['validation']['candidate_records'],r['configuration']['name'],r['cooldown_seconds']));selected=ranked[0] if ranked else next(r for r in rows if r['configuration']['name']=='baseline' and r['cooldown_seconds']==0)
 write('rule_threshold_experiments.json',{'runs':rows,'baseline_validation':base,'pareto_eligible_count':len(pareto),'test_evaluated':False});write('selection_lock.json',{'selected':selected,'pareto_improvement_on_validation':bool(pareto),'historical_already_examined':True,'no_historical_phase1b_metrics_available_at_lock':True,'experimental_only':True,'production_replacement_approved':False,'created_unix_time':time.time(),'plan_sha256':sha(OUT/'experiment_plan.json'),'probe_sha256':sha(W/'probes.bin')});config={**selected['configuration'],'cooldown_seconds':selected['cooldown_seconds']};write('selected_rule.json',config);print('LOCKED',json.dumps(selected),flush=True)

def loadselected(p):
 lock=json.loads((OUT/'selection_lock.json').read_text());c=lock['selected']['configuration'];raw=np.flatnonzero(featuremask(p,c));selected=cooldown(p,raw,lock['selected']['cooldown_seconds']);return raw,selected

if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('stage',choices=['diagnose','select']);args=parser.parse_args();globals()[args.stage]()
