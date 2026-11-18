"""Post-lock retrospective diagnostics only. Never changes model selection."""
from common import *

def calibration(y,p):
 rows=[];ece=0
 edges=[0,.0001,.001,.01,.05,.1,.25,.5,.75,.9,1.00000001]
 for a,b in zip(edges[:-1],edges[1:]):
  mask=(p>=a)&(p<b)
  if not mask.any():continue
  count=int(mask.sum());mean=float(p[mask].mean());freq=float(y[mask].mean());ece+=count/len(y)*abs(mean-freq);rows.append({'min_score':a,'max_score':min(b,1),'rows':count,'positives':int(y[mask].sum()),'mean_score':mean,'observed_prevalence':freq})
 return {'brier':float(brier_score_loss(y,p)),'log_loss':float(log_loss(y,np.clip(p,1e-15,1-1e-15),labels=[0,1])),'fixed_bin_ECE':ece,'bins':rows,'scope':'transaction-label calibration, not probability of account guilt; global low-prevalence means can conceal subgroup errors'}

def incident_delay(ts,sender,chosen,onsets,start,end):
 eligible={a:t for a,(i,t) in onsets.items() if start<=i<end};found={}
 for j in np.flatnonzero(chosen):
  a=int(sender[j]);t=int(ts[j])
  if a in eligible and t>=eligible[a] and a not in found:found[a]=t-eligible[a]
 vals=list(found.values())
 return {'incident_positive_sender_accounts':len(eligible),'detected_incident_senders':len(found),'censored_incident_senders':len(eligible)-len(found),'detected_only_median_seconds':float(np.median(vals)) if vals else None,'detected_only_p90_seconds':float(np.percentile(vals,90)) if vals else None,'definition':'first labeled sender timestamp to first admitted sender candidate at/after onset; no credit for pre-onset flags; not fraud onset or processing latency'}

def main():
 lock=read('selection_lock.json');pre,x,y,ts,src,u,v=data();fmt=np.load(W/'format_codes.npy',mmap_mode='r');achcode=read('format_contract.json')['ACH_code'];names=read('format_contract.json')['names'];allresults={};points=[];queues=[];ps={};onsets={}
 for i in np.flatnonzero(y==1):onsets.setdefault(int(u[i]),(int(i),int(ts[i])))
 for name in lock['results']:
  if name=='frozen_Phase4':pv=np.load(OLD/'predictions/lgb_original_validation.npy');pt=np.load(OLD/'predictions/lgb_original_historical_test.npy')
  elif name in lock['ensembles']:
   weights=lock['ensembles'][name];pv=np.load(W/(name+'_validation.npy'));pt=sum(alpha*np.load(W/(member+'_historical.npy')) for member,alpha in weights.items());np.save(W/(name+'_historical.npy'),pt)
  else:pv=np.load(W/(name+'_validation.npy'));pt=np.load(W/(name+'_historical.npy'))
  assert len(pv)==B-A and len(pt)==N-B;assert np.isfinite(pv).all() and np.isfinite(pt).all();ps[name]=(pv,pt);cut=lock['thresholds'][name]['f1']['threshold'];result={'name':name,'selected_by_validation':name==lock['selected'],'threshold':cut,'historical_diagnostic_only':True,'populations':{}}
  for split,a,b,p in [('validation',A,B,pv),('historical',B,N,pt)]:
   yy=np.asarray(y[a:b]);tt=ts[a:b];ff=fmt[a:b];masks={'all':np.ones(len(p),bool),'ordinary':tt<TAIL,'tail':tt>=TAIL,'ACH':ff==achcode,'nonACH':ff!=achcode}
   for group,mask in masks.items():result['populations'][split+'_'+group]=metric(yy[mask],p[mask],cut)
   result[split+'_formats']={f:metric(yy[ff==code],p[ff==code],cut) for code,f in enumerate(names) if np.any(ff==code)};result[split+'_calibration']=calibration(yy,p)
   if name in [lock['selected'],'frozen_Phase4']:
    for policy,selection in lock['thresholds'][name].items():
     entry={'method':name,'split':split,'policy':policy,'selection':selection,'selection_population':'validation only'}
     if selection['threshold'] is not None:
      co=selection['threshold'];entry['metrics']=metric(yy,p,co);entry['ordinary']=metric(yy[tt<TAIL],p[tt<TAIL],co);entry['nonACH']=metric(yy[ff!=achcode],p[ff!=achcode],co)
     points.append(entry)
   for cap in read('experiment_plan.json')['queue_budgets']:
    q,chosen=queue(yy,p,tt,src[a:b],u[a:b],v[a:b],cut,cap);q['nonACH']=metric(yy[ff!=achcode],chosen[ff!=achcode].astype(float),.5,False);q['ACH']=metric(yy[ff==achcode],chosen[ff==achcode].astype(float),.5,False);q['delay']=incident_delay(tt,u[a:b],chosen,onsets,a,b);queues.append({'method':name,'split':split,'case_budget':cap,'metrics':q})
  allresults[name]=result;write('evaluations/'+name+'.json',result);print('EVALUATED',name,result['populations']['historical_all']['average_precision'],flush=True)
 winner=lock['selected'];baseline=lock['results']['frozen_Phase4']['validation'];best=lock['results'][winner]['validation'];gain={'selected':winner,'delta_validation_AP':best['average_precision']-baseline['average_precision'],'delta_validation_F1':best['f1']-baseline['f1'],'development_gain_gate':best['average_precision']>=baseline['average_precision']+.02 and best['f1']>=baseline['f1'],'independent_validation':False,'production_or_shadow_promotion':False,'reason':'Known historical/development populations, no independent confirmation; no live schema adapter or release changes'}
 # Same selected model: distinguish individual alerts/day from connected cases/day.
 alertrows=[]
 for split,a,b,p in [('validation',A,B,ps[winner][0]),('historical',B,N,ps[winner][1])]:
  yy=np.asarray(y[a:b]);tt=ts[a:b];co=lock['thresholds'][winner]['f1']['threshold'];chosen=np.zeros(len(p),bool);used={}
  for j in np.flatnonzero(p>=co):
   day=int(tt[j]//86400)
   if used.get(day,0)<100:chosen[j]=True;used[day]=used.get(day,0)+1
  alertrows.append({'method':winner,'split':split,'unit':'100individual alerts perUTCday,first eligible events','overall':metric(yy,chosen.astype(float),.5,False),'ordinary':metric(yy[tt<TAIL],chosen[tt<TAIL].astype(float),.5,False)})
 write('all_results.json',allresults);write('operating_points.json',points);write('causal_case_capacity.json',queues);write('individual_alert_capacity.json',alertrows);write('decision.json',gain)
 print('FINAL LOCKED WINNER',winner,'GAIN',gain,flush=True)
if __name__=='__main__':main()
