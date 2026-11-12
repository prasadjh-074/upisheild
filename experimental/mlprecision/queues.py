"""Causal case admission. Labels are deliberately absent from selection."""
import numpy as np

def select_cases(scores,timestamps,sources,senders,receivers,threshold,capacity,audit=None):
 n=len(scores)
 if any(len(x)!=n for x in [timestamps,sources,senders,receivers]):raise ValueError('unaligned arrays')
 if np.any(timestamps[1:]<timestamps[:-1]) or np.any((timestamps[1:]==timestamps[:-1])&(sources[1:]<sources[:-1])):raise ValueError('unordered rows')
 selected=[];days=[];components={};account_case={};used=0;day=None;nextid=0;prior_accounts=set();merges=0;new_repeats=0;admissions=0
 def root(k):
  while components[k]['parent']!=k:
   components[k]['parent']=components[components[k]['parent']]['parent'];k=components[k]['parent']
  return k
 def finish():
  if day is None:return
  active=[v for k,v in components.items() if root(k)==k and v['admitted']]
  volumes=[v['members'] for v in active];observed=[v['observed'] for v in active]
  days.append({'utc_day':int(day),'case_admissions':used,'end_day_admitted_connected_cases':len(active),'admitted_transactions':sum(volumes),'max_transactions_per_case':max(volumes,default=0),'observed_evidence_rows_in_admitted_cases':sum(observed),'max_observed_evidence_rows_per_case':max(observed,default=0),'oversize_cases_over_100_transactions':sum(v>100 for v in observed),'merge_operations':merges,'repeat_account_new_cases':new_repeats})
 for i in np.flatnonzero(scores>=threshold):
  d=int(timestamps[i]//86400)
  if day!=d:
   finish();day=d;components={};account_case={};used=0;merges=0;new_repeats=0
  accounts={int(senders[i]),int(receivers[i])};known=sorted({root(account_case[a]) for a in accounts if a in account_case})
  if known:
   k=known[0]
   for other in known[1:]:
    components[other]['parent']=k;components[k]['admitted']|=components[other]['admitted'];components[k]['members']+=components[other]['members'];components[k]['observed']+=components[other]['observed'];merges+=1
  else:
   k=nextid;nextid+=1;admitted=used<capacity;components[k]={'parent':k,'admitted':admitted,'members':0,'observed':0}
   if admitted:
    used+=1;admissions+=1
    if accounts&prior_accounts:new_repeats+=1
  for a in accounts:account_case[a]=k
  components[k]['observed']+=1
  if audit is not None:audit({'event_index':int(i),'source_row_position':int(sources[i]),'timestamp':int(timestamps[i]),'sender':int(senders[i]),'receiver':int(receivers[i]),'score':float(scores[i]),'case_at_arrival':k,'admitted_at_arrival':components[k]['admitted'],'merged_prior_roots':known[1:]})
  if components[k]['admitted']:
   selected.append(int(i));components[k]['members']+=1;prior_accounts.update(accounts)
 finish()
 return np.asarray(selected,np.int64),{'days_with_candidates':days,'new_case_admission_slots':admissions,'selected_transactions':len(selected),'capacity_definition':'new same-UTC-day connected-case admission slots; merged slots are not refunded; no retrospective credit for previously declined rows','unreviewable_case_warning':any(d['oversize_cases_over_100_transactions'] for d in days)}
