"""Read-only, label-aware development EDA. No fitting, scoring or row rewriting."""
from pathlib import Path
from collections import Counter,defaultdict
import os
os.environ.setdefault('POLARS_MAX_THREADS','4')
import csv,json,hashlib,time,platform,sys,math
import numpy as np
import polars as pl
from scipy.stats import spearmanr,chi2_contingency
R=Path(__file__).resolve().parents[2];O=R/'reports/ml/transxion_eda_20261116';RAW=O/'raw';T=O/'tables'
EXPECTED=['Timestamp','From Bank','From Account','To Bank','To Account','Amount Received','Receiving Currency','Amount Paid','Payment Currency','Payment Format','Is Laundering']
FEATURES=['SenderPriorIn1h','SenderPriorOut1h','ReceiverPriorIn1h','ReceiverPriorOut1h','SenderPriorIn24h','SenderPriorOut24h','ReceiverPriorIn24h','ReceiverPriorOut24h','SenderPriorUniqueIn24h','SenderPriorUniqueOut24h','ReceiverPriorUniqueIn24h','ReceiverPriorUniqueOut24h','SenderSecondsSinceActivity','ReceiverSecondsSinceActivity','PairPriorCount24h','SenderSecondsSinceCurrencyInbound24h','SenderPriorInAmountInPaidCurrency24h','SenderPriorOutAmountInPaidCurrency24h','ReceiverPriorInAmountInReceivedCurrency24h','ReceiverPriorOutAmountInReceivedCurrency24h','PaidVsPriorSenderCurrencyInboundClipped']

def save(name,d):
 p=O/name;p.parent.mkdir(exist_ok=True,parents=True);p.write_text(json.dumps(d,indent=2,allow_nan=False,default=lambda x:x.item() if isinstance(x,np.generic) else str(x))+'\n')
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
def stats(x):
 a=np.asarray(x,dtype=float);a=a[np.isfinite(a)]
 if not len(a):return {'n':0}
 q=np.quantile(a,[.01,.25,.5,.75,.95,.99,.999]);sd=float(np.std(a));iqr=q[3]-q[1];mean=float(np.mean(a));skew=float(np.mean(((a-mean)/sd)**3)) if sd else 0
 return dict(n=len(a),mean=mean,std_population=sd,min=float(a.min()),q01=float(q[0]),q25=float(q[1]),median=float(q[2]),q75=float(q[3]),q95=float(q[4]),q99=float(q[5]),q999=float(q[6]),max=float(a.max()),skewness=skew,iqr_outliers=int(np.sum((a<q[1]-1.5*iqr)|(a>q[3]+1.5*iqr))))
def groups(d,cols):
 return d.group_by(cols).agg(pl.len().alias('transactions'),pl.col('Is Laundering').sum().cast(pl.Int64).alias('positives')).with_columns((pl.col('positives')/pl.col('transactions')).alias('prevalence')).sort(cols)
def profiles(d):
 out={};frames=[]
 for filename in ['person.csv','merchant.csv']:
  p=pl.read_csv(RAW/filename,schema_overrides={'bank':pl.String,'bank_account_number':pl.String})
  p=p.with_columns((pl.col('bank')+'\x1f'+pl.col('bank_account_number')).alias('accountkey'))
  kinds=p.group_by('accountkey').len();out[filename]={'rows':p.height,'columns':p.columns,'null_counts':p.null_count().to_dicts()[0],'unique_keys':p['accountkey'].n_unique(),'duplicate_key_excess':p.height-p['accountkey'].n_unique(),'schema':{k:str(v) for k,v in p.schema.items()}}
  frames.append(p)
 return out,frames

def prior_features(ts,u,v,pc,rc,paid,received,naccounts,progress=False):
 """Strictly pre-group history, inclusive lower boundary [t-W,t). No labels."""
 n=len(ts)
 if any(len(a)!=n for a in [u,v,pc,rc,paid,received]):raise ValueError('unaligned inputs')
 if np.any(ts[1:]<ts[:-1]):raise ValueError('unordered input')
 x=np.zeros((n,len(FEATURES)),np.float32);x[:,12:14]=-1;x[:,15]=-1
 counts1=np.zeros((naccounts,2),np.int32);counts24=np.zeros_like(counts1);last=np.full(naccounts,-1,np.int64);last_in={};peers=defaultdict(Counter);pairs=Counter();money=defaultdict(float);h1=h24=0
 def moneykey(a,c,d):return (int(a),int(c),d)
 def apply(j,sign):
  a,b=int(u[j]),int(v[j]);ca,cb=int(pc[j]),int(rc[j]);counts24[a,1]+=sign;counts24[b,0]+=sign
  for key,other in [((a,1),b),((b,0),a)]:
   peers[key][other]+=sign
   if not peers[key][other]:del peers[key][other]
   if not peers[key]:del peers[key]
  pk=(a,b);pairs[pk]+=sign
  if not pairs[pk]:del pairs[pk]
  money[moneykey(a,ca,1)]+=sign*paid[j];money[moneykey(b,cb,0)]+=sign*received[j]
 def amount(a,c,d):return max(0.,money.get(moneykey(a,c,d),0.))
 start=0
 while start<n:
  t=int(ts[start]);end=int(np.searchsorted(ts,t,side='right'))
  while h1<start and ts[h1]<t-3600:
   counts1[u[h1],1]-=1;counts1[v[h1],0]-=1;h1+=1
  while h24<start and ts[h24]<t-86400:apply(h24,-1);h24+=1
  for j in range(start,end):
   a,b=int(u[j]),int(v[j]);ca,cb=int(pc[j]),int(rc[j]);ain=amount(a,ca,0);aout=amount(a,ca,1);bin=amount(b,cb,0);bout=amount(b,cb,1);lin=last_in.get((a,ca),-1)
   x[j]=[counts1[a,0],counts1[a,1],counts1[b,0],counts1[b,1],counts24[a,0],counts24[a,1],counts24[b,0],counts24[b,1],len(peers.get((a,0),())),len(peers.get((a,1),())),len(peers.get((b,0),())),len(peers.get((b,1),())),t-last[a] if last[a]>=0 else -1,t-last[b] if last[b]>=0 else -1,pairs.get((a,b),0),t-lin if lin>=t-86400 and lin>=0 else -1,ain,aout,bin,bout,min(1.,paid[j]/ain) if ain>1e-8 else 0.]
  for j in range(start,end):
   counts1[u[j],1]+=1;counts1[v[j],0]+=1;apply(j,1);last[u[j]]=t;last[v[j]]=t;last_in[(int(v[j]),int(rc[j]))]=t
  if progress and start//500000!=end//500000:print('PRIOR-STATE ROWS',end,flush=True)
  start=end
 return x

def main():
 start=time.perf_counter();T.mkdir(exist_ok=True)
 raw=pl.read_csv(RAW/'tx.csv',schema_overrides={k:pl.String for k in EXPECTED})
 if raw.columns!=EXPECTED:raise ValueError('unexpected raw column contract')
 n=raw.height;fields=[]
 for name in EXPECTED:
  s=raw[name];freq=s.value_counts().sort('count',descending=True);top=freq.row(0)
  fields.append({'column':name,'raw_dtype':str(s.dtype),'nulls':s.null_count(),'blank_strings':int((s.str.strip_chars()=='').sum()),'unique':s.n_unique(),'top_value':top[0],'top_count':top[1],'top_fraction':top[1]/n,'constant':s.n_unique()<=1,'near_constant_over99pct':top[1]/n>.99})
 pl.DataFrame(fields).write_csv(T/'column_quality.csv')
 duplicates=n-raw.unique().height
 d=raw.with_row_index('SourceRowPosition').with_columns(pl.col('Timestamp').str.strptime(pl.Datetime,format='%Y-%m-%d %H:%M:%S',strict=False).alias('ts'),pl.col('Amount Paid').cast(pl.Float64,strict=False),pl.col('Amount Received').cast(pl.Float64,strict=False),pl.col('Is Laundering').cast(pl.Int8,strict=False))
 conversion=d.select(pl.col('ts').null_count(),pl.col('Amount Paid').null_count(),pl.col('Amount Received').null_count(),pl.col('Is Laundering').null_count()).to_dicts()[0]
 if any(conversion.values()):save('parse_errors.json',conversion);raise ValueError('critical parse error; no rows silently dropped')
 y0=d['Is Laundering'].to_numpy();assert set(np.unique(y0))<={0,1}
 critical={'nonpositive_paid':int((d['Amount Paid']<=0).sum()),'nonpositive_received':int((d['Amount Received']<=0).sum()),'nonfinite_paid':int((~d['Amount Paid'].is_finite()).sum()),'nonfinite_received':int((~d['Amount Received'].is_finite()).sum())}
 if critical['nonfinite_paid'] or critical['nonfinite_received']:raise ValueError('nonfinite amounts')
 d=d.with_columns((pl.col('From Bank')+'\x1f'+pl.col('From Account')).alias('sender'),(pl.col('To Bank')+'\x1f'+pl.col('To Account')).alias('receiver'))
 selfmask=d['sender']==d['receiver'];conflicts=d.group_by(EXPECTED[:-1]).agg(pl.col('Is Laundering').n_unique().alias('labels')).filter(pl.col('labels')>1).height
 allaccounts=pl.concat([d['sender'],d['receiver']]).unique(maintain_order=True).to_frame('accountkey').with_row_index('id');acc={s:i for i,s in enumerate(allaccounts['accountkey'])};cc=sorted(set(d['Payment Currency'])|set(d['Receiving Currency']));cmap={c:i for i,c in enumerate(cc)}
 originalts=d['ts'].dt.epoch('s').to_numpy();inversions=int(np.sum(originalts[1:]<originalts[:-1]));d=d.sort(['ts','SourceRowPosition']);ts=d['ts'].dt.epoch('s').to_numpy();y=d['Is Laundering'].to_numpy();u=np.array([acc[s] for s in d['sender']],np.int32);v=np.array([acc[s] for s in d['receiver']],np.int32);pc=np.array([cmap[c] for c in d['Payment Currency']],np.int16);rc=np.array([cmap[c] for c in d['Receiving Currency']],np.int16);paid=d['Amount Paid'].to_numpy();received=d['Amount Received'].to_numpy();src=d['SourceRowPosition'].to_numpy()
 del raw
 summary={'purpose':'Development EDA, no model training/evaluation','source':json.loads((O/'download_manifest.json').read_text()),'rows':n,'columns':len(EXPECTED),'positives':int(y.sum()),'negatives':int((y==0).sum()),'positive_percent':100*float(y.mean()),'negative_to_positive_ratio':float(np.sum(y==0)/max(y.sum(),1)),'raw_column_quality':fields,'critical_parse_failures':conversion,'critical_amount_quality':critical,'exact_duplicate_excess':duplicates,'conflicting_label_feature_groups':conflicts,'unique_bank_account_keys':allaccounts.height,'self_transfers':int(selfmask.sum()),'self_transfers_positive':int(d.filter((pl.col('sender')==pl.col('receiver'))&(pl.col('Is Laundering')==1)).height),'source_adjacent_timestamp_inversions':inversions,'first_timestamp':str(d['ts'][0]),'last_timestamp':str(d['ts'][-1]),'timestamp_groups':int(np.unique(ts).size),'currency_values':cc,'source_timezone':'Not specified in CSV; calendar summaries use recorded naive timestamps, not a verified UTC claim','no_rows_removed':True}
 for name,cols in [('format',['Payment Format']),('paid_currency',['Payment Currency']),('received_currency',['Receiving Currency']),('format_currency',['Payment Format','Payment Currency'])]:
  g=groups(d,cols);g.write_csv(T/(name+'_distribution.csv'));summary[name]=g.to_dicts()
 times=d.with_columns(pl.col('ts').dt.date().cast(pl.String).alias('day'),pl.col('ts').dt.strftime('%Y-%m').alias('month'),pl.col('ts').dt.hour().alias('hour'),pl.col('ts').dt.weekday().alias('weekday'))
 for name in ['day','month','hour','weekday']:
  g=groups(times,[name]);g.write_csv(T/(name+'_distribution.csv'));summary[name]=g.to_dicts()
 groupsizes=d.group_by('ts').len().sort('ts');ends=np.cumsum(groupsizes['len'].to_numpy());bound=[int(ends[np.searchsorted(ends,n*f)]) for f in [.6,.8]];pop=[]
 for label,a,b in [('early60',0,bound[0]),('middle20',bound[0],bound[1]),('late20',bound[1],n)]:
  yy=y[a:b];pop.append({'segment':label,'start_event_row':a,'end_event_row_exclusive':b,'rows':b-a,'positives':int(yy.sum()),'prevalence':float(yy.mean()),'first_timestamp':str(d['ts'][a]),'last_timestamp':str(d['ts'][b-1])})
 summary['descriptive_time_segments']=pop;summary['all_segments_are_EDA_exposed_not_untouched_holdouts']=True
 # Native-amount distributions are always separated by the respective currency.
 amounts=[]
 for side,values,cur in [('paid',paid,pc),('received',received,rc)]:
  for c,k in cmap.items():
   for label in [0,1]:
    a=values[(cur==k)&(y==label)];amounts.append({'side':side,'currency':c,'label':label,**stats(a),'round_100_fraction':float(np.mean(np.isclose(np.mod(a,100),0,atol=.005))) if len(a) else None})
 summary['amount_statistics']=amounts;pl.DataFrame(amounts).write_csv(T/'native_amount_statistics.csv')
 same=pc==rc;delta=received-paid;eq=np.isclose(received,paid,atol=.005,rtol=0)
 summary['currency_flow_groups']=[]
 for lab in [0,1]:
  mask=y==lab;summary['currency_flow_groups'].append({'label':lab,'transactions':int(mask.sum()),'cross_currency':int(np.sum(mask&~same)),'same_currency':int(np.sum(mask&same)),'same_currency_equal_amount':int(np.sum(mask&same&eq)),'same_currency_received_less':int(np.sum(mask&same&(delta<-.005))),'same_currency_received_more':int(np.sum(mask&same&(delta>.005)))})
 # Entity tables are inspected as observations, not assumed current/prediction-safe KYC.
 pinfo,pframes=profiles(d);summary['profiles']=pinfo
 profilekeys=set().union(*(set(p['accountkey']) for p in pframes));person,merchant=pframes;overlap=set(person['accountkey'])&set(merchant['accountkey']);missing=set(acc)-profilekeys
 summary['profile_join']={'transaction_accounts':len(acc),'unique_profile_accounts':len(profilekeys),'person_merchant_key_overlap':len(overlap),'unmatched_transaction_account_keys':len(missing),'sender_rows_without_profile':int(np.sum([s not in profilekeys for s in d['sender']])),'receiver_rows_without_profile':int(np.sum([s not in profilekeys for s in d['receiver']]))}
 age=person.select(['accountkey','person_age']).unique(subset='accountkey');agejoin=d.select(['sender','Is Laundering']).join(age,left_on='sender',right_on='accountkey',how='left').with_columns(pl.when(pl.col('person_age').is_null()).then(pl.lit('no person profile')).when(pl.col('person_age')<25).then(pl.lit('under25')).when(pl.col('person_age')<45).then(pl.lit('25to44')).when(pl.col('person_age')<65).then(pl.lit('45to64')).otherwise(pl.lit('65plus')).alias('age_group'));summary['sender_profile_age']=groups(agejoin,['age_group']).to_dicts()
 # Causal histories are derived independently of all labels.
 print('BASIC EDA',n,int(y.sum()),summary['unique_bank_account_keys'],summary['format'],flush=True);save('summary_basic.json',summary)
 x=prior_features(ts,u,v,pc,rc,paid,received,len(acc),progress=True);assert np.all(np.isfinite(x))
 fstats=[]
 for i,feature in enumerate(FEATURES):
  if 'Amount' in feature:continue # handled with explicit currency identity below
  for label in [0,1]:
   aa=x[y==label,i];fstats.append({'feature':feature,'label':label,**stats(aa),'zero_fraction':float(np.mean(aa==0)),'missing_sentinel_fraction':float(np.mean(aa==-1))})
 summary['prior_state_statistics']=fstats;pl.DataFrame(fstats).write_csv(T/'prior_state_statistics.csv')
 # Full account-history coverage, incident labeled sender events vs all normal transactions: different units.
 first={}
 for j in np.flatnonzero(y==1):first.setdefault(int(u[j]),int(j))
 firstids=np.array(list(first.values()),int);summary['history_coverage']=[]
 for label,ids in [('first_labeled_sender_events',firstids),('all_labeled_transactions',np.flatnonzero(y==1)),('all_normal_transactions',np.flatnonzero(y==0))]:
  z=x[ids];summary['history_coverage'].append({'unit':label,'n':len(ids),'no_prior_sender_activity':int(np.sum(z[:,12]<0)),'no_prior_currency_inbound24h':int(np.sum(z[:,15]<0)),'sender_prior_total24h_under2':int(np.sum(z[:,4]+z[:,5]<2)),'sender_in3_or_out3_24h':int(np.sum((z[:,8]>=3)|(z[:,9]>=3))),'prior_pair_seen24h':int(np.sum(z[:,14]>0)),'prior_currency_inbound_lag_le60s':int(np.sum((z[:,15]>=0)&(z[:,15]<=60)))})
 corrfeatures=[i for i,n in enumerate(FEATURES) if 'Amount' not in n];ids=np.sort(np.random.default_rng(20261116).choice(n,size=min(100000,n),replace=False));sample=x[ids][:,corrfeatures].astype(float);labs=y[ids];valid=np.std(sample,axis=0)>0;names=[FEATURES[i] for i,keep in zip(corrfeatures,valid) if keep];z=np.column_stack([sample[:,valid],labs]);sp=spearmanr(z).statistic;pe=np.corrcoef(z,rowvar=False);summary['correlation']={'names':names+['Is Laundering'],'spearman':sp.tolist(),'pearson':pe.tolist(),'rows':len(ids),'sample_selection':'uniform100000 rows without replacement,seed20261116,independent of labels','positive_rows':int(labs.sum()),'limitations':'Missing recency uses -1; mixed currency native amounts excluded; correlations are descriptive, no feature selection or predictive claim'}
 # Currency-specific amount/prior-flow comparison; no sums between currencies.
 native=[]
 for c,k in cmap.items():
  for label in [0,1]:
   mask=(pc==k)&(y==label)
   for fi in [16,17]:native.append({'currency':c,'label':label,'feature':FEATURES[fi],**stats(x[mask,fi])})
 summary['prior_native_flow_statistics']=native;pl.DataFrame(native).write_csv(T/'prior_native_flow_statistics.csv')
 # Descriptive histograms for plots; density/box summaries use full class populations.
 hist=[]
 for fi in [0,1,8,9,12,14,15,20]:
  bins=np.linspace(0,1,31) if fi==20 else np.linspace(0,math.log10(86401) if fi in [12,15] else math.log10(501),45)
  for label in [0,1]:
   a=x[y==label,fi];ok=a>=0;vals=a[ok] if fi==20 else np.log10(1+a[ok]);counts,edges=np.histogram(vals,bins=bins);hist.append({'feature':FEATURES[fi],'label':label,'edges':edges.tolist(),'counts':counts.tolist(),'valid_rows':int(ok.sum()),'outside_display_range':int(np.sum((vals<bins[0])|(vals>bins[-1]))),'log1p_base10':fi!=20})
 summary['histograms']=hist
 summary['account_activity']=[]
 for label,mask in [('all',np.ones(n,bool)),('positive',y==1)]:
  out=np.bincount(u[mask],minlength=len(acc));inc=np.bincount(v[mask],minlength=len(acc));summary['account_activity'].append({'cohort':label,'unique_senders':int(np.sum(out>0)),'unique_receivers':int(np.sum(inc>0)),'unique_involved_accounts':int(np.sum(out+inc>0)),'outgoing_transactions_per_active_sender':stats(out[out>0]),'incoming_transactions_per_active_receiver':stats(inc[inc>0])})
 # Pair repetition is descriptive across the whole ledger; not a prediction-time feature.
 pg=d.group_by(['sender','receiver']).agg(pl.len().alias('count'),pl.col('Is Laundering').sum().alias('positive'));summary['whole_period_pairs']={'unique_directed_pairs':pg.height,'repeated_directed_pairs':int((pg['count']>1).sum()),'max_pair_transactions':int(pg['count'].max()),'positive_pairs':int((pg['positive']>0).sum())}
 # Diagnose endpoint ID syntax without proposing IDs as predictors.
 summary['account_id_provenance']={'endpoint_label':'bank + unit-separator + original account string','numeric_IDs_not_predictors':True,'person_metadata_prediction_time_availability_unverified':True,'generation_artifacts_are_not_validated_signals':True}
 summary['elapsed_seconds']=time.perf_counter()-start;summary['environment']={'python':sys.version,'polars':pl.__version__,'numpy':np.__version__,'platform':platform.platform(),'threads':4}
 save('summary.json',summary);print('COMPLETE',summary['elapsed_seconds'],flush=True)
if __name__=='__main__':main()
