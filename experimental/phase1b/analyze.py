"""Locked-policy historical diagnostics, causal quotas and timing attribution."""
import study as s
from pathlib import Path
from collections import defaultdict
from bisect import bisect_left
import csv,json,time,copy
import numpy as np
MODES=['streaming','daily_batch','weekly_batch'];POPS=[('train',0,s.A),('validation',s.A,s.B),('historical_test',s.B,s.N),('all',0,s.N),('historical_ordinary',s.B,5077237),('historical_sparse_tail',5077237,s.N)]
def availability(t,mode):
 if mode=='streaming':return t
 day=t//86400
 if mode=='daily_batch':return (day+1)*86400
 return (((day+3)//7+1)*7-3)*86400

def causal_queue(p,ids,cap,mode):
 avail=availability(p['Timestamp'][ids],mode);days=avail//86400;used={};out=[]
 for i,day in zip(ids,days):
  d=int(day)
  if used.get(d,0)<cap:out.append(int(i));used[d]=used.get(d,0)+1
 return np.asarray(out,np.int64)

def cases(p,ids,mode):
 # Selection is already fixed. Components below describe admitted alerts only.
 # Later merges are explicitly retrospective; they never change queue admission.
 avail=availability(p['Timestamp'][ids],mode);days=avail//86400;roots=np.empty(len(ids),np.int64);created=np.zeros(len(ids),bool);serial=0
 for day in np.unique(days):
  positions=np.flatnonzero(days==day);parent={};account={}
  def find(k):
   while parent[k]!=k:parent[k]=parent[parent[k]];k=parent[k]
   return k
  for j in positions:
   i=ids[j];u,v=int(p['From'][i]),int(p['To'][i]);known=[find(account[a]) for a in [u,v] if a in account]
   if not known:serial+=1;root=serial;parent[root]=root;created[j]=True
   else:root=min(known)
   for other in known:parent[other]=root
   account[u]=root;account[v]=root;roots[j]=root
  for j in positions:roots[j]=find(int(roots[j]))
 return roots,created

def case_metrics(p,ids,roots,created,a,b):
 mask=(p['Event'][ids]>=a)&(p['Event'][ids]<b);r=roots[mask];labels=p['Label'][ids][mask];groups,groupcounts=np.unique(r,return_counts=True);positive=np.unique(r[labels==1]);return {'largest_group_candidate_records':int(groupcounts.max()) if len(groupcounts) else 0,'new_cases_at_arrival_in_window':int(created[mask].sum()),'final_connected_groups_among_admitted_window_alerts':len(groups),'groups_with_a_positive_labeled_alert':len(positive),'positive_alert_group_rate_proxy':len(positive)/len(groups) if len(groups) else None,'adjudicated_case_precision':None,'interpretation':'endpoint-connected groups per availability UTC day; only admitted records; final groups allow later merges and are descriptive, not future-based admission; positive-row rate is not confirmed case precision'}

def account_times(p,ids,firstAny,firstLabel,mode,a,b):
 rr=ids[(p['Event'][ids]>=a)&(p['Event'][ids]<b)];firstFlags={};post={}
 for i in rr:
  account=int(p['Account'][i]);t=int(p['Timestamp'][i]);av=int(availability(t,mode));firstFlags.setdefault(account,av)
  onset=int(firstLabel[account])
  if onset<2**62 and t>=onset:post.setdefault(account,av)
 # Incident-label cohort restricts first label to this evaluation event window.
 ts=np.load(s.OLD/'Timestamp.npy',mmap_mode='r');start,end=int(ts[a]),int(ts[b-1]);cohort=(firstLabel>=start)&(firstLabel<=end);accounts=np.flatnonzero(cohort);detected={k:v-int(firstLabel[k]) for k,v in post.items() if cohort[k]};relevant=[v-int(firstAny[k]) for k,v in firstFlags.items()]
 def quant(v):return {'count':len(v),'median_seconds':float(np.percentile(v,50,method='inverted_cdf')) if len(v) else None,'p90_seconds':float(np.percentile(v,90,method='inverted_cdf')) if len(v) else None}
 return {'first_observed_account_activity_to_first_window_flag':quant(relevant),'first_labeled_account_activity_to_eligible_flag':{**quant(list(detected.values())),'incident_accounts':len(accounts),'censored_accounts':len(accounts)-len(detected),'conditioning':'detected only; flag detection must be >= first labeled timestamp; no pre-label delayed batch credit'},'_delays':detected}

def scenario_times(p,ids,annotated,mode,a,b,ts,send,recv):
 byAccount=defaultdict(list)
 for i in ids:
  if a<=p['Event'][i]<b:byAccount[int(p['Account'][i])].append(int(p['Timestamp'][i]))
 attempts=defaultdict(list)
 for r in annotated:attempts[r['attempt']].append(r)
 results=[]
 for key,records in sorted(attempts.items()):
  events=np.array([r['event'] for r in records],np.int64);end=int(ts[events].max());start=int(ts[events].min());completionEvent=int(events[np.argmax(ts[events])])
  if not a<=completionEvent<b:continue
  accounts=np.unique(np.r_[send[events],recv[events]]);after=[];early=[]
  for account in accounts:
   flags=byAccount[int(account)];j=bisect_left(flags,end)
   if j<len(flags):after.append(flags[j])
   z=bisect_left(flags,start)
   if z<len(flags) and flags[z]<end:early.append(flags[z])
  detection=min(after) if after else None;av=int(availability(detection,mode)) if detection is not None else None
  results.append({'attempt':key,'type':records[0]['type'],'listed_pattern_start':start,'listed_pattern_completion':end,'associated_detection_at_or_after_completion':detection,'flag_available':av,'completion_to_available_seconds':av-end if av is not None else None,'first_listed_transaction_to_available_seconds':av-start if av is not None else None,'has_associated_early_candidate':bool(early)})
 delay=[r['completion_to_available_seconds'] for r in results if r['completion_to_available_seconds'] is not None];full=[r['first_listed_transaction_to_available_seconds'] for r in results if r['first_listed_transaction_to_available_seconds'] is not None]
 return {'eligible_listed_attempts':len(results),'attempts_with_post_completion_associated_flag':len(delay),'censored_attempts':len(results)-len(delay),'early_associated_candidate_attempts':sum(r['has_associated_early_candidate'] for r in results),'completion_to_availability_median_seconds_detected_only':float(np.median(delay)) if delay else None,'completion_to_availability_p90_seconds_detected_only':float(np.percentile(delay,90,method='inverted_cdf')) if delay else None,'first_listed_transaction_to_availability_median_seconds_detected_only':float(np.median(full)) if full else None,'limitations':'completion is last timestamp of supplied exact-joined attempt records, not a renamed threshold crossing. Association is account membership, not proven exact detector attribution or adjudicated case truth. Incomplete annotation; early flags not retroactively credited after completion.','attempts':results}

def main():
 p,y,ts=s.data();assert (s.OUT/'workload_selection_lock.json').exists();locks={'coverage':json.loads((s.OUT/'selection_lock.json').read_text()),'workload':json.loads((s.OUT/'workload_selection_lock.json').read_text())};configs={'baseline':s.configs()[0],**{k:v['selected']['configuration'] for k,v in locks.items()}};chosen={};raws={}
 for name,c in configs.items():
  raw=np.flatnonzero(s.featuremask(p,c));seconds=0 if name=='baseline' else locks[name]['selected']['cooldown_seconds'];ids=s.cooldown(p,raw,seconds);chosen[name]=ids;raws[name]=raw;keys=(p['Source'][ids].astype(np.uint64)<<32)+p['Account'][ids];assert len(np.unique(keys))==len(ids);np.save(s.W/(name+'_indices.npy'),ids)
  if name!='baseline':
   dir='optimized_run1' if name=='coverage' else 'workload_run1';rows=[]
   with (s.W/dir/'streaming_flags.csv').open() as f:
    for row in csv.DictReader(f):rows.append((int(row['SourceRowPosition'])<<32)+int(row['Account']))
   actual=np.sort(np.asarray(rows,np.uint64));expected=np.sort((p['Source'][ids].astype(np.uint64)<<32)+p['Account'][ids]);np.testing.assert_array_equal(actual,expected)
 s.write('offline_go_parity.json',{'full_candidate_key_parity':True,'methods':{k:len(v) for k,v in chosen.items()},'labels_used_for_predicates':False})
 send=np.load(s.OLD/'FromID.npy',mmap_mode='r');recv=np.load(s.OLD/'ToID.npy',mmap_mode='r');count=int(max(send.max(),recv.max()))+1;firstAny=np.full(count,2**62,np.int64);firstLabel=firstAny.copy();np.minimum.at(firstAny,send,ts);np.minimum.at(firstAny,recv,ts);pos=np.flatnonzero(y==1);np.minimum.at(firstLabel,send[pos],ts[pos]);np.minimum.at(firstLabel,recv[pos],ts[pos])
 from annotation_check import validate
 annotated=validate();assert len(annotated)==3209
 comparisons={};dedup=[];timings=[];queueRows=[];caseRows=[];pairing=[]
 for name,ids in chosen.items():
  comparisons[name]={}
  for population,a,b in POPS:
   selected=ids[(p['Event'][ids]>=a)&(p['Event'][ids]<b)];rr=raws[name][(p['Event'][raws[name]]>=a)&(p['Event'][raws[name]]<b)];comparisons[name][population]=s.metric(p,selected,y,a,b);dedup.append({'method':name,'population':population,'raw_eligible_candidate_records':len(rr),'after_cooldown_candidate_records':len(selected),'raw_positive_candidate_records':int(p['Label'][rr].sum()),'retained_positive_candidate_records':int(p['Label'][selected].sum()),'suppressed_positive_candidate_records':int(p['Label'][rr].sum()-p['Label'][selected].sum())})
  comparisons[name]['historical_periods']={}
  for period,mask in [('ordinary',ts[s.B:]<1662854400),('sparse_tail',ts[s.B:]>=1662854400)]:
   events=np.flatnonzero(mask)+s.B
   if len(events):
    a,b=int(events[0]),int(events[-1])+1;rr=ids[(p['Event'][ids]>=a)&(p['Event'][ids]<b)];comparisons[name]['historical_periods'][period]=s.metric(p,rr,y,a,b)
  for mode in MODES:
   roots,new=cases(p,ids,mode)
   for population,a,b in POPS:
    caseRows.append({'method':name,'mode':mode,'population':population,**case_metrics(p,ids,roots,new,a,b)});tim=account_times(p,ids,firstAny,firstLabel,mode,a,b);delays=tim.pop('_delays');tim['listed_pattern_completion']=scenario_times(p,ids,annotated,mode,a,b,ts,send,recv);timings.append({'method':name,'mode':mode,'population':population,**tim});
    if mode=='streaming' and population in ['all','historical_test']:
     if name=='baseline':pairing.append({'population':population,'method':name,'delays':delays})
     else:
      base=next(r['delays'] for r in pairing if r['population']==population and r['method']=='baseline');shared=sorted(set(base)&set(delays));delta=[delays[k]-base[k] for k in shared];pairing.append({'population':population,'method':name,'shared_detected_accounts':len(shared),'newly_detected_accounts':len(set(delays)-set(base)),'lost_detected_accounts':len(set(base)-set(delays)),'median_paired_optimized_minus_baseline_seconds':float(np.median(delta)) if delta else None,'p90_paired_difference_seconds':float(np.percentile(delta,90)) if delta else None})
   for cap in [25,50,100,200]:
    admitted=causal_queue(p,ids,cap,mode);rr,nn=cases(p,admitted,mode)
    for population,a,b in POPS:
     subset=admitted[(p['Event'][admitted]>=a)&(p['Event'][admitted]<b)];d=s.metric(p,subset,y,a,b);day=availability(p['Timestamp'][subset],mode)//86400;daily=[]
     for dd in np.unique(day):
      ii=subset[day==dd];daily.append({'availability_utc_day':int(dd),'alerts':len(ii),'record_tp':int(p['Label'][ii].sum()),'record_fp':int(np.sum(p['Label'][ii]==0))})
     assert all(r['alerts']<=cap for r in daily);queueRows.append({'method':name,'mode':mode,'capacity':cap,'population':population,**d,**case_metrics(p,admitted,rr,nn,a,b),'daily':daily})
  print('ANALYZED',name,flush=True)
 for r in pairing:r.pop('delays',None)
 # Full baseline account-delay metrics must reproduce the immutable Phase1 run.
 baseline=json.loads((s.ROOT/'reports/final_completion/phase1/run1/currency_metrics.json').read_text())
 for mode in MODES:
  d=next(r for r in timings if r['method']=='baseline' and r['mode']==mode and r['population']=='all')['first_labeled_account_activity_to_eligible_flag'];assert d['count']==baseline[mode]['time_to_flag_count'];assert d['median_seconds']==baseline[mode]['time_to_flag_median_seconds'];assert d['p90_seconds']==baseline[mode]['time_to_flag_p90_seconds']
 s.write('comparison_metrics.json',comparisons);s.write('candidate_deduplication.json',{'records':dedup,'exact_duplicate_candidate_records':0,'key':'account+currency fixed-duration cooldown after last emission; rejected candidates do not refresh; carried over train/validation/test boundaries','limitations':'cooldown suppresses eligible new and repeated activity alike; does not prove no new fraud during cooldown'})
 s.write('timing_analysis.json',{'records':timings,'paired_comparison':pairing,'event_timestamps_shifted':False,'ground_truth_completion_source':'cached Phase6 annotation verified against fresh exact11-field joins and source positions; see pattern_join_verification.json; no annotation used for selection','rule_eligibility_note':'instantaneous rule completion equals current qualifying row by definition, not independent evidence of zero-latency discovery; named-pattern completion above is separately measured','processing_measured_in_Go':'work/optimized_run1/processing_latency.json and work/workload_run1/processing_latency.json; exported probe timings are separate instrumented observations'})
 s.write('case_workload.json',{'rows':caseRows,'adjudicated_case_precision_available':False,'selection_labels_used':False});s.write('review_capacity_results.json',{'rows':queueRows,'policy':'global capacity per availability UTC day, first-arrival order; graph/cooldown/queues warmed from full beginning; no split reset, no future ranking, no backlog; batch arrivals ordered by original detection/source/endpoint order','daily_and_weekly_days':'batch flags enter queue only at batch close; final partial batch may be available after last observed transaction; no future transactions invented'})
 print('DIAGNOSTICS COMPLETE',flush=True)
if __name__=='__main__':main()
