"""Lock using validation before retrospective diagnostic scoring."""
from study import *
from sklearn.metrics import precision_recall_curve

def rule_predictions(src):
 flags=pl.read_csv(R/'reports/final_completion/phase1/run1/streaming_flags.csv',columns=['SourceRowPosition'])['SourceRowPosition'].to_numpy()
 mask=np.zeros(N,np.float64);inv=np.empty(N,np.int64);inv[src]=np.arange(N);mask[inv[np.unique(flags)]]=1;return mask

def chosen_rank(name,result):
 q=result['validation100cases'];return (-q['f1'],-result['validation']['average_precision'],q['fp'],name)

def lock():
 if (O/'selection_lock.json').exists():raise RuntimeError('selection already locked')
 plan=json.loads((O/'experiment_plan.json').read_text());pre,x,e,y,ts,src,u,v=arrays();results={r['name']:json.loads((O/f'results/{r["name"]}.json').read_text()) for r in plan['runs']}
 rule=rule_predictions(src);frozenp=np.load(OLD/'predictions/lgb_original_validation.npy');frozencut=.09536953007773108
 q,_=queue_metrics(np.asarray(y[A:B]),frozenp,ts[A:B],src[A:B],u[A:B],v[A:B],frozencut,100)
 frozen={'name':'Frozen_Phase4','threshold':frozencut,'validation':metrics(np.asarray(y[A:B]),frozenp,frozencut),'validation100cases':q};results['Frozen_Phase4']=frozen
 prior=json.loads((R/'reports/ml/phase6/results/B_no_format.json').read_text());priorp=np.load(R/'reports/ml/phase6/work/B_no_format_validation.npy');priorcut=prior['threshold'];priorq,_=queue_metrics(np.asarray(y[A:B]),priorp,ts[A:B],src[A:B],u[A:B],v[A:B],priorcut,100)
 results['Frozen_NoFormat_Phase6']={'name':'Frozen_NoFormat_Phase6','threshold':priorcut,'validation':metrics(np.asarray(y[A:B]),priorp,priorcut),'validation100cases':priorq,'reference_only':True}
 q,_=queue_metrics(np.asarray(y[A:B]),rule[A:B],ts[A:B],src[A:B],u[A:B],v[A:B],.5,100)
 results['Rules']={'name':'Rules','threshold':.5,'validation':metrics(np.asarray(y[A:B]),rule[A:B],.5),'validation100cases':q}
 bestc=min([r['name'] for r in plan['runs'] if r['name'].startswith('C_')],key=lambda n:chosen_rank(n,results[n]));cp=np.load(W/(bestc+'_validation.npy'));hybrids=[]
 for alpha in [.1,.25]:
  pp=(1-alpha)*cp+alpha*rule[A:B];cut=threshold(np.asarray(y[A:B]),pp);q,_=queue_metrics(np.asarray(y[A:B]),pp,ts[A:B],src[A:B],u[A:B],v[A:B],cut,100);m=metrics(np.asarray(y[A:B]),pp,cut)
  entry={'name':'D_hybrid_'+str(alpha),'base':bestc,'alpha':alpha,'threshold':cut,'validation':m,'validation100cases':q,'qualified':m['average_precision']>results[bestc]['validation']['average_precision'] and q['f1']>=results[bestc]['validation100cases']['f1']};hybrids.append(entry)
 qualifying=[h for h in hybrids if h['qualified']]
 if qualifying:
  d=min(qualifying,key=lambda h:chosen_rank(h['name'],h));results[d['name']]=d;np.save(W/(d['name']+'_validation.npy'),(1-d['alpha'])*cp+d['alpha']*rule[A:B])
 methods=[r['name'] for r in plan['runs']]+[h['name'] for h in qualifying]
 primary=min(methods,key=lambda n:chosen_rank(n,results[n]));ranked=sorted(methods,key=lambda n:chosen_rank(n,results[n]))
 doc={'created_unix':time.time(),'selection_data':'validation only','historical_scoring_started':False,'historical_is_independent':False,'selected_candidate':primary,'selected_configuration':results[primary],'ranking':ranked,'validation_results':results,'hybrids':hybrids,'historical_methods':methods+['Frozen_Phase4','Frozen_NoFormat_Phase6','Rules'],'manifest_hashes':{r['name']:sha(O/f'results/{r["name"]}.json') for r in plan['runs']},'queue_unit':'case admissions/day; metric unit transaction labels; case truth unavailable'}
 write('selection_lock.json',doc);print('LOCKED',primary,flush=True)

def calibration(y,p):
 eps=1e-15;rows=[];ece=0
 for a,b in zip([0,.001,.01,.05,.1,.2,.5,.8,.95],[.001,.01,.05,.1,.2,.5,.8,.95,1.00000001]):
  m=(p>=a)&(p<b)
  if not m.any():continue
  expected=float(np.mean(p[m]));observed=float(np.mean(y[m]));n=int(m.sum());ece+=n/len(y)*abs(expected-observed);rows.append({'score_min':a,'score_max':min(b,1),'rows':n,'positives':int(y[m].sum()),'mean_score':expected,'observed_positive_fraction':observed})
 return {'brier':float(brier_score_loss(y,p)),'log_loss':float(log_loss(y,np.clip(p,eps,1-eps),labels=[0,1])),'ECE_fixed_bins':ece,'bins':rows,'interpretation':'transaction-label calibration only; low prevalence can make global Brier/ECE look small; weighted/hybrid scores not account probabilities'}

def delay(y,ts,u,selected,first_global,a,b):
 onsets={k:(i,t) for k,(i,t) in first_global.items() if a<=i<b};found={}
 for i in np.flatnonzero(selected):
  account=int(u[i]);t=int(ts[i])
  if account in onsets and t>=onsets[account][1] and account not in found:found[account]=t-onsets[account][1]
 vals=list(found.values());return {'incident_labeled_sender_accounts':len(onsets),'eligible_flagged_incident_senders':len(found),'right_censored_senders':len(onsets)-len(found),'account_incident_proxy_recall':len(found)/len(onsets) if onsets else None,'detected_only_median_seconds':float(np.median(vals)) if vals else None,'detected_only_p90_seconds':float(np.percentile(vals,90)) if vals else None,'definition':'first labeled sender onset to first admitted sender candidate at/after onset; pre-label flags not credited; incident-account proxy, not adjudicated guilt or review-completion delay'}

def evaluate():
 lock=json.loads((O/'selection_lock.json').read_text());plan=json.loads((O/'experiment_plan.json').read_text());pre,x,e,y,ts,src,u,v=arrays();fmt=pl.read_parquet(OLD/'features.parquet',columns=['PaymentFormat'])['PaymentFormat'].to_numpy();currency=pl.read_parquet(OLD/'features.parquet',columns=['PaymentCurrency'])['PaymentCurrency'].to_numpy();rule=rule_predictions(src);runs={r['name']:r for r in plan['runs']};first={}
 for i in np.flatnonzero(y==1):first.setdefault(int(u[i]),(int(i),int(ts[i])))
 allresults={};queue_results=[]
 for name in lock['historical_methods']:
  if name=='Rules':cut=.5;pv=rule[A:B];pt=rule[B:]
  elif name=='Frozen_Phase4':cut=.09536953007773108;pv=np.load(OLD/'predictions/lgb_original_validation.npy');pt=np.load(OLD/'predictions/lgb_original_historical_test.npy')
  elif name=='Frozen_NoFormat_Phase6':
   cut=lock['validation_results'][name]['threshold'];pv=np.load(R/'reports/ml/phase6/work/B_no_format_validation.npy');pt=np.load(R/'reports/ml/phase6/work/B_no_format_historical_test.npy')
  elif name.startswith('D_'):
   cfg=lock['validation_results'][name];cut=cfg['threshold'];pv=np.load(W/(name+'_validation.npy'));pt=(1-cfg['alpha'])*np.load(W/(cfg['base']+'_historical.npy'))+cfg['alpha']*rule[B:]
  else:
   cfg=json.loads((O/f'results/{name}.json').read_text());cut=cfg['threshold'];model=joblib.load(W/(name+'.joblib'));pt=model.predict_proba(matrix(x,e,B,N,runs[name]))[:,1];pv=np.load(W/(name+'_validation.npy'))
  np.save(W/(name+'_historical.npy'),pt);res={'name':name,'threshold':cut,'independent_validation':False,'populations':{}}
  for split,a,b,p in [('validation',A,B,pv),('historical',B,N,pt)]:
   yy=np.asarray(y[a:b]);tt=ts[a:b];f=fmt[a:b];c=currency[a:b];parts={'all':np.ones(len(p),bool),'ordinary':tt<TAIL,'sparse_tail':tt>=TAIL,'ACH':f=='ACH','nonACH':f!='ACH'}
   for segment,mask in parts.items():res['populations'][split+'_'+segment]=metrics(yy[mask],p[mask],cut)
   res[split+'_by_format']={str(k):metrics(yy[f==k],p[f==k],cut) for k in sorted(set(f))};res[split+'_by_currency']={str(k):metrics(yy[c==k],p[c==k],cut) for k in sorted(set(c))}
   res[split+'_calibration']=calibration(yy,p) if name!='Rules' else {'applicable':False,'reason':'binary rule indicator is not a probability'}
   if name=='Rules':
    for k in list(res['populations']):res['populations'][k]['average_precision']=None
   for cap in plan['budgets']:
    q,selected=queue_metrics(yy,p,tt,src[a:b],u[a:b],v[a:b],cut,cap);entry={'method':name,'split':split,'cases_per_day':cap,'transaction_metrics':q,'ordinary':metrics(yy[tt<TAIL],selected[tt<TAIL].astype(float),.5),'sparse_tail':metrics(yy[tt>=TAIL],selected[tt>=TAIL].astype(float),.5),'by_format':{k:metrics(yy[m],selected[m].astype(float),.5) for k,m in [('ACH',f=='ACH'),('nonACH',f!='ACH')]},'delay':delay(yy,tt,u[a:b],selected,first,a,b)}
    for d in q['workload']['days_with_candidates']:
     m=tt//86400==d['utc_day'];d['population_transactions']=int(m.sum());d['population_positives']=int(yy[m].sum());d['admitted_tp']=int(yy[m&selected].sum());d['admitted_fp']=int((m&selected).sum())-d['admitted_tp']
    queue_results.append(entry)
    if name==lock['selected_candidate'] and split=='historical' and cap==100:
     with (W/'selected_100case_queue_audit.jsonl').open('w') as audit:
      select_cases(p,tt,src[a:b],u[a:b],v[a:b],cut,cap,lambda row:audit.write(json.dumps(row)+'\n'))
   allresults[name]=res
  write('evaluations/'+name+'.json',res);print('EVALUATED',name,res['populations']['historical_all'],flush=True)
 write('queue_results.json',{'units':'case admission budget; transaction metrics from original labels; no adjudicated case precision','selection':'causal first-eligible case admissions, no retrospective topK','unreviewable_cases_disclosed':True,'rows':queue_results});write('all_results.json',allresults)
 # Positive-only supplied pattern recall; this is not case truth or unseen-pattern validation.
 known=json.loads((R/'reports/ml/phase5/known_pattern_diagnostics.json').read_text());write('pattern_provenance.json',{'existing_diagnostic_source':'reports/ml/phase5/known_pattern_diagnostics.json','exact_joined_rows':known['total_exact_joined_pattern_rows'],'test_types_not_in_training':known['test_types_not_in_training_records'],'new_pattern_holdout_run':False,'limitation':'All supplied joined pattern transactions are ACH. Incomplete scenario coverage prevents an independent unseen-pattern claim. Prior diagnostics retained; no pattern membership used as predictors.'})
 pattern_rows=json.loads((R/'reports/ml/phase6/work/pattern_rows.json').read_text());assert len(pattern_rows)==3209 and len({r['event'] for r in pattern_rows})==3209
 coverage=[]
 for name in lock['historical_methods']:
  pp=np.load(W/(name+'_historical.npy'));cut=allresults[name]['threshold']
  for typ in sorted({r['type'] for r in pattern_rows}):
   events=np.array([r['event'] for r in pattern_rows if r['type']==typ and r['event']>=B],dtype=int);matches=int(np.sum(pp[events-B]>=cut)) if len(events) else 0
   coverage.append({'method':name,'pattern':typ,'listed_historical_positive_rows':len(events),'flagged_listed_rows':matches,'conditional_listed_pattern_recall':matches/len(events) if len(events) else None,'pattern_precision':None,'all_members_ACH':True})
 write('pattern_recall.json',{'rows':coverage,'interpretation':'positive-only supplied membership; conditional recall, no per-pattern negative population or case truth; already examined synthetic scenarios, not independent pattern transfer'})
 print('EVALUATION COMPLETE',flush=True)

if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('mode',choices=['lock','evaluate']);args=p.parse_args();lock() if args.mode=='lock' else evaluate()
