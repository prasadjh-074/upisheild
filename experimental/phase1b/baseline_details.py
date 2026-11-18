"""Post-lock baseline detector diagnostics; no configuration selection."""
import csv,json
from collections import defaultdict,Counter
import numpy as np
import study as s

def main():
 assert (s.OUT/'selection_lock.json').exists() and (s.OUT/'workload_selection_lock.json').exists()
 src=np.load(s.OLD/'SourceRowPosition.npy',mmap_mode='r');inverse=np.empty(s.N,np.int64);inverse[src]=np.arange(s.N);y=np.load(s.OLD/'Is_Laundering.npy',mmap_mode='r');groups=defaultdict(list);overlap=Counter()
 with (s.ROOT/'reports/final_completion/phase1/run1/streaming_flags.csv').open() as f:
  for r in csv.DictReader(f):
   code=r['ReasonCodes'].split(',');families=[]
   for family,prefix in [('fan_in','FANIN_'),('fan_out','FANOUT_'),('pass_through','PASSTHRU_'),('chains','CHAIN_'),('cycles','CYCLE_')]:
    if any(c.startswith(prefix) for c in code):families.append(family)
   source=int(r['SourceRowPosition']);event=int(inverse[source]);label=int(r['HistoricalLabel']);assert y[event]==label
   for pop,a,b in [('all',0,s.N),('historical_test',s.B,s.N)]:
    if a<=event<b:
     overlap[(pop,tuple(families),label)]+=1
     for family in families:groups[(pop,family)].append((source,int(r['Account']),label))
 rows=[]
 for (population,family),r in groups.items():
  true={a for a,b,c in r if c};false={a for a,b,c in r if not c};others=set().union(*({a for a,b,c in rr if c} for (pop,fam),rr in groups.items() if pop==population and fam!=family));den=int(y.sum()) if population=='all' else int(y[s.B:].sum());rows.append({'population':population,'detector':family,'candidate_records':len(r),'unique_accounts':len({b for a,b,c in r}),'record_tp':sum(c for a,b,c in r),'record_fp':sum(not c for a,b,c in r),'unique_transaction_tp':len(true),'unique_transaction_fp':len(false),'precision':len(true)/(len(true)+len(false)) if true or false else None,'recall_contribution':len(true)/den,'exclusive_positive_transactions':len(true-others)})
 s.write('post_lock_baseline_detector_diagnostics.json',{'selection_influenced':False,'rows':rows,'overlap_records':[{'population':pop,'families':fam,'label':label,'records':n} for (pop,fam,label),n in overlap.items()]})
if __name__=='__main__':main()
