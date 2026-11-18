"""Isolated non-ACH audit and fixed causal individual-alert budgets."""
import sys,os
os.environ.setdefault('POLARS_MAX_THREADS','2')
from pathlib import Path
R=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(R/'experimental/mlrecovery'))
import common as c
import numpy as np,json,time,subprocess
import polars as pl
from sklearn.metrics import precision_recall_curve
O=R/'reports/ml/non_ach_recovery_20261116';W=O/'work';PREV=c.O

def save(n,d):
 p=O/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d,indent=2,allow_nan=False,default=lambda v:v.item() if isinstance(v,np.generic) else str(v))+'\n')
def read(n):return json.loads((O/n).read_text())
def metric(y,p,cut,ap=True):
 m=c.metric(y,p,cut,ap)
 if len(y):m['tn']=len(y)-m['tp']-m['fp']-m['fn'];m['fp_per_tp']=m['fp']/m['tp'] if m['tp'] else None
 return m
def inputs():
 pre,x,y,ts,src,u,v=c.data();fmt=np.load(PREV/'work/format_codes.npy',mmap_mode='r');names=json.loads((PREV/'format_contract.json').read_text())['names'];assert names[0]=='ACH';return pre,x,y,ts,src,u,v,fmt,names

def setup():
 if (O/'experiment_manifest.json').exists():raise RuntimeError('already frozen')
 W.mkdir(parents=True,exist_ok=True);(O/'.gitignore').write_text('/work/\n')
 old=json.loads((PREV/'protected_hashes_before.json').read_text());paths=set(old)
 paths.update(str(p.relative_to(R)) for p in PREV.rglob('*') if p.is_file() and '/work/' not in str(p))
 paths.update(str(p.relative_to(R)) for p in (R/'experimental/mlrecovery').rglob('*.py'))
 paths.update(str(p.relative_to(R)) for p in (PREV/'work').glob('*.joblib'))
 paths.update(str(p.relative_to(R)) for p in (PREV/'work').glob('*.npy'))
 paths.update(str(p.relative_to(R)) for p in (PREV/'work').glob('*.cbm'))
 save('protected_before.json',{p:c.sha(R/p) for p in sorted(paths) if (R/p).is_file()})
 save('experiment_manifest.json',{'created_unix':time.time(),'branch':subprocess.check_output(['git','branch','--show-current'],cwd=R,text=True).strip(),'commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip(),'splits':{'train':[0,c.A],'validation':[c.A,c.B],'historical':[c.B,c.N]},'selection':'validation only; historical already examined, diagnostic only','thresholds':'per-format max validation F1 with>=20candidate support; separate precision10/50percent support20 audit; no-positive train/val formats ineligible','allocations':[[100,0],[90,10],[75,25]],'ACH_model':'frozen Phase4 cut0.09536953007773108','nonACH_controls':['frozen_Phase4','November16_ensemble'],'queue':'first eligible arrivals; no unused-slot transfer;100individual alerts/day; interval starts empty,partial first day full quota','operational_gate':'validation nonACH>=3TP across>=2UTCdays; nonACH precision>=10%; totalTP>=100/0baseline; totalFP<=baseline; tie totalTP then fewerFP then lexical. Research gate only, not deployment permission.','max_new_fits':2,'training_gate':'only after audit establishes a supported missing representation signal; otherwise stop fits','prohibited':['production changes','review labels','review pilot','TransXion recreation','push','deploy']})
 print('preserved',len(paths),flush=True)

def scores(split):
 suffix='validation' if split=='validation' else 'historical_test'
 result={'frozen_Phase4':np.load(c.OLD/f'predictions/lgb_original_{suffix}.npy',mmap_mode='r'),'November16_ensemble':np.load(PREV/f'work/ensemble_xgb_depth6_lgb0.5_{"validation" if split=="validation" else "historical"}.npy',mmap_mode='r')}
 if (O/'targeted_threshold_lock.json').exists():
  for name in read('targeted_threshold_lock.json')['thresholds']:result[name]=np.load(W/(name+'_'+split+'.npy'),mmap_mode='r')
 return result

def audit():
 if (O/'score_audit.json').exists():raise RuntimeError('Score audit already saved; use a fresh research copy')
 pre,x,y,ts,src,u,v,fmt,names=inputs();counts=[];audits=[];thresholds={};curves={}
 for split,a,b in [('train',0,c.A),('validation',c.A,c.B),('historical',c.B,c.N)]:
  for j,n in enumerate(names):
   mask=fmt[a:b]==j;yy=y[a:b][mask];counts.append({'split':split,'format':n,'rows':len(yy),'positives':int(yy.sum()),'negatives':len(yy)-int(yy.sum()),'positive_sender_accounts':len(np.unique(u[a:b][mask][yy==1])),'positive_days':len(np.unique(ts[a:b][mask][yy==1]//86400))})
 # Selection only reads validation predictions here.
 for method,p in scores('validation').items():
  thresholds[method]={}
  for j,n in enumerate(names):
   if n=='ACH':continue
   mask=fmt[c.A:c.B]==j;yy=y[c.A:c.B][mask];pp=p[mask]
   if not len(yy) or not yy.sum():thresholds[method][n]={'threshold':None,'status':'no_validation_positives'};continue
   t=c.threshold_table(yy,pp,minimum=20);thresholds[method][n]=dict(t['f1'])
   order=np.argsort(-pp,kind='stable');s=pp[order];ends=np.r_[np.flatnonzero(s[:-1]!=s[1:]),len(s)-1];tp=np.cumsum(yy[order])[ends];ct=ends+1;rr=tp/yy.sum();prec=tp/ct
   curves[method+'_'+n]={'recall':rr[::max(1,len(rr)//1000)].tolist(),'precision':prec[::max(1,len(rr)//1000)].tolist(),'scope':'display subsample only; cutoff optimization uses all tied-score boundaries'}
   for target in [.1,.5]:
    ids=np.flatnonzero((ct>=20)&(prec>=target));t['precision'+str(target)]={'threshold':float(s[ends[ids[-1]]]),'alerts':int(ct[ids[-1]]),'precision':float(prec[ids[-1]]),'recall':float(rr[ids[-1]])} if len(ids) else {'threshold':None,'status':'unsupported'}
   thresholds[method][n]['other_policies']=t
 save('threshold_lock.json',{'created_unix':time.time(),'selection_population':'validation','thresholds':thresholds})
 for split,a,b in [('validation',c.A,c.B),('historical',c.B,c.N)]:
  for method,p in scores(split).items():
   for j,n in enumerate(names):
    mask=fmt[a:b]==j;yy=y[a:b][mask];pp=p[mask]
    if not len(yy):continue
    cut=.09536953007773108 if method=='frozen_Phase4' else .1255730585489297
    t=thresholds[method].get(n,{}).get('threshold');dist={str(label):np.quantile(pp[yy==label],[0,.25,.5,.75,.9,.99,1]).tolist() if np.any(yy==label) else [] for label in [0,1]}
    audits.append({'method':method,'split':split,'format':n,'global':metric(yy,pp,cut),'format_threshold':metric(yy,pp,t) if t is not None else None,'score_quantiles_0_25_50_75_90_99_100':dist,'chronological_days':[{'UTC_day':int(day),**metric(yy[ts[a:b][mask]//86400==day],pp[ts[a:b][mask]//86400==day],t if t is not None else 2.)} for day in np.unique(ts[a:b][mask]//86400)]})
 save('score_audit.json',{'counts':counts,'rows':audits});save('pr_curves.json',curves)
 # Verify existing router result from machine-readable source, correcting 'rule' terminology.
 prior=json.loads((R/'reports/ml/phase6/model_comparison.json').read_text());save('prior_router_evidence.json',prior['methods']['E_format_router'])
 print('SCORE AUDIT COMPLETE',flush=True)

def history(ts,u,v):
 if len(ts)!=len(u) or len(ts)!=len(v) or np.any(ts[1:]<ts[:-1]):raise ValueError('unaligned or unordered history')
 last={};age=np.full(len(ts),-1,np.int64);bound=np.r_[0,np.flatnonzero(ts[1:]!=ts[:-1])+1,len(ts)]
 for a,b in zip(bound[:-1],bound[1:]):
  t=int(ts[a]);
  for i in range(a,b):
   old=last.get(int(u[i]));age[i]=t-old if old is not None else -1
  for i in range(a,b):last[int(v[i])]=t
 return age

def shift():
 if (O/'behavior_shift.json').exists():raise RuntimeError('Pre-fit shift evidence is immutable')
 pre,x,y,ts,src,u,v,fmt,names=inputs();age=history(ts[:c.B],u[:c.B],v[:c.B]);np.save(W/'prior_inbound_age.npy',age)
 columns=['EventTimePosition','Is_Laundering','PaymentFormat','PaymentCurrency','ReceivingCurrency','Sender_HasPriorIn_86400s','Sender_FanIn3_86400s','Sender_FanOut3_86400s','Sender_RapidForwarding_86400s','PairPriorCount_86400s','Receiver_HasPriorIn_86400s','Sender_InCount_86400s','Sender_OutCount_86400s']
 f=pl.read_parquet(c.OLD/'features.parquet',columns=columns).head(c.B);rows=[]
 for split,a,b in [('train',0,c.A),('validation',c.A,c.B)]:
  for j,n in enumerate(names):
   for label in [0,1]:
    mask=(fmt[a:b]==j)&(y[a:b]==label);ids=np.flatnonzero(mask)+a
    if not len(ids):continue
    z=f[ids];aa=age[ids];rows.append({'split':split,'format':n,'label':label,'rows':len(ids),'no_earlier_inbound':int((aa<0).sum()),'inbound_older_than24h':int((aa>86400).sum()),'inbound_within24h':int(((aa>=0)&(aa<=86400)).sum()),'unique_senders':len(np.unique(u[ids])),'sender_equals_receiver':int((u[ids]==v[ids]).sum()),'positive_or_negative_UTC_days':len(np.unique(ts[ids]//86400)),'means':{col:float(z[col].mean()) for col in columns[5:]},'payment_currencies':z.group_by('PaymentCurrency').len().to_dicts()})
 daily=(f.with_columns(pl.Series('UTC_day',np.asarray(ts[:c.B]//86400))).group_by(['UTC_day','PaymentFormat','Is_Laundering']).agg(pl.len().alias('rows'),pl.col('Sender_HasPriorIn_86400s').mean().alias('prior_inbound_fraction'),pl.col('Sender_FanOut3_86400s').mean().alias('fanout_fraction')).sort(['UTC_day','PaymentFormat','Is_Laundering']).to_dicts())
 patterns=json.loads((R/'reports/ml/phase6/work/pattern_rows.json').read_text());pattern_formats={n:sum(r['format']==n for r in patterns) for n in names}
 save('behavior_shift.json',{'scope':'train/validation only','history_definition':'latest strictly earlier inbound timestamp, all retained earlier history; equal-time group observed only after every query','groups':rows,'same_format_day_comparisons':daily,'provenance':{'declared_pattern_formats':pattern_formats,'exhaustive_nonACH_roles_available':False},'causal_explanation_established':False});print('SHIFT AUDIT COMPLETE',flush=True)

def history_check():
 pre,x,y,ts,src,u,v,fmt,names=inputs();age=np.load(W/'prior_inbound_age.npy',mmap_mode='r');actual=pl.read_parquet(c.OLD/'features.parquet',columns=['Sender_HasPriorIn_86400s']).head(c.B).to_series().to_numpy();expected=(age>=0)&(age<=86400);rows=[];train_senders=np.unique(u[:c.A][y[:c.A]==1])
 for split,a,b in [('train',0,c.A),('validation',c.A,c.B)]:
  for j,name in enumerate(names):
   for label in [0,1]:
    ids=np.flatnonzero((fmt[a:b]==j)&(y[a:b]==label))+a;known=age[ids];known=known[known>=0]
    if len(ids):rows.append({'split':split,'format':name,'label':label,'rows':len(ids),'inbound_age_quantile_seconds':np.quantile(known,[0,.25,.5,.75,.9,1]).tolist() if len(known) else [],'positive_senders_also_in_training':int(np.isin(u[ids],train_senders).sum()) if label else None})
 save('history_verification.json',{'compared_rows':c.B,'raw_latest_age_vs_cached_prior_flag_mismatches':int(np.sum(expected!=actual)),'window_boundary':'[t-86400,t); strictly earlier groups','groups':rows,'scope':'all retained prior activity, queried before equal-time updates; not a new model feature'})

def allocate(eligible,ts,fmt,achcap,noncap):
 if achcap+noncap!=100 or min(achcap,noncap)<0:raise ValueError('nonnegative budgets must total100')
 if len(eligible)!=len(ts) or len(fmt)!=len(ts):raise ValueError('unaligned queue inputs')
 chosen=np.zeros(len(ts),bool);used={}
 if np.any(ts[1:]<ts[:-1]):raise ValueError('unordered')
 for i in np.flatnonzero(eligible):
  key=(int(ts[i]//86400),int(fmt[i]==0));cap=achcap if fmt[i]==0 else noncap
  if used.get(key,0)<cap:chosen[i]=True;used[key]=used.get(key,0)+1
 return chosen,used

def evaluate(only_validation=False):
 pre,x,y,ts,src,u,v,fmt,names=inputs();thresholds=read('threshold_lock.json')['thresholds'];rows=[];selected=None
 if (O/'targeted_threshold_lock.json').exists():thresholds.update(read('targeted_threshold_lock.json')['thresholds'])
 for split,a,b in [('validation',c.A,c.B),('historical',c.B,c.N)]:
  if split=='historical':assert (O/'allocation_lock.json').exists()
  pred=scores(split);ff=fmt[a:b];tt=ts[a:b];yy=y[a:b];ach=(ff==0)&(pred['frozen_Phase4']>=.09536953007773108)
  for method,p in pred.items():
   eligible=ach.copy()
   for j,n in enumerate(names):
    if j==0:continue
    cut=thresholds[method].get(n,{}).get('threshold')
    if cut is not None:eligible|=(ff==j)&(p>=cut)
   for ac,nc in [[100,0],[90,10],[75,25]]:
    chosen,used=allocate(eligible,tt,ff,ac,nc);groups={}
    for group,mask in {'all':np.ones(len(yy),bool),'ACH':ff==0,'nonACH':ff!=0,'Cheque':ff==names.index('Cheque'),'Credit Card':ff==names.index('Credit Card'),'ordinary':tt<c.TAIL,'late':tt>=c.TAIL}.items():
     groups[group]=metric(yy[mask],chosen[mask].astype(float),.5,False)
    row={'method':method,'split':split,'ACH_budget':ac,'nonACH_budget':nc,'groups':groups,'nonACH_TP_days':len(np.unique(tt[chosen&(yy==1)&(ff!=0)]//86400)),'days':[{'UTC_day':int(day),'rows':int((tt//86400==day).sum()),'ACH_admitted':used.get((int(day),1),0),'nonACH_admitted':used.get((int(day),0),0)} for day in np.unique(tt//86400)]};rows.append(row)
  part=[r for r in rows if r['split']==split];base=part[0]['groups']
  for r in part:
   g=r['groups'];r['ACH_TP_lost']=base['ACH']['tp']-g['ACH']['tp'];r['incremental_nonACH_TP']=g['nonACH']['tp'];r['incremental_total_FP']=g['all']['fp']-base['all']['fp'];r['nonACH_FP_per_TP']=g['nonACH']['fp']/g['nonACH']['tp'] if g['nonACH']['tp'] else None;r['utilization_observed_days']=g['all']['alerts']/(100*len(r['days']));r['passes_research_gate']=g['nonACH']['tp']>=3 and r['nonACH_TP_days']>=2 and (g['nonACH']['precision'] or 0)>=.1 and g['all']['tp']>=base['all']['tp'] and g['all']['fp']<=base['all']['fp']
  if split=='validation':
   eligible=[r for r in part if r['passes_research_gate']];selected=min(eligible,key=lambda r:(-r['groups']['all']['tp'],r['groups']['all']['fp'],r['method'],r['nonACH_budget'])) if eligible else part[0]
   decision={'selection':'validation only','method':selected['method'],'ACH_budget':selected['ACH_budget'],'nonACH_budget':selected['nonACH_budget'],'nonACH_policy_qualified':bool(eligible)}
   if (O/'allocation_lock.json').exists():
    old=read('allocation_lock.json');assert all(old[k]==v for k,v in decision.items()),'validation choice changed after lock'
   else:save('allocation_lock.json',{'created_unix':time.time(),**decision})
   if only_validation:save('validation_allocation_metrics.json',rows);print('VALIDATION ALLOCATION LOCKED',decision,flush=True);return
 save('metrics.json',{'score_audit':read('score_audit.json'),'allocations':rows,'selection':read('allocation_lock.json'),'new_fits':len(list((O/'fits').glob('*.json'))) if (O/'fits').exists() else 0,'historical_diagnostic_only':True});print('QUEUE EVALUATION COMPLETE',flush=True)

def evaluate_validation():evaluate(True)

if __name__=='__main__':globals()[sys.argv[1]]()
