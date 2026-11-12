"""Predeclared finite research. Fits/predictions stay in ignored work/."""
import os
os.environ.setdefault('OMP_NUM_THREADS','4');os.environ.setdefault('OPENBLAS_NUM_THREADS','2');os.environ.setdefault('POLARS_MAX_THREADS','4')
from pathlib import Path
import sys,json,time,hashlib,resource,platform,argparse
import numpy as np
import polars as pl
import joblib
from sklearn.metrics import average_precision_score,log_loss,brier_score_loss
from queues import select_cases
R=Path(__file__).resolve().parents[2];O=R/'reports/final_completion/ml_precision_research';W=O/'work';OLD=R/'reports/ml/phase4/work'
A=3046861;B=4062781;N=5078345;TAIL=1662854400

def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(4194304),b''):h.update(b)
 return h.hexdigest()
def write(n,d):
 p=O/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d,indent=2,default=lambda x:x.item() if isinstance(x,np.generic) else str(x))+'\n')
def arrays():
 pre=json.loads((OLD/'preprocessing.json').read_text());x=np.memmap(OLD/'features.f32',np.float32,'r',shape=tuple(pre['shape']));e=np.memmap(W/'replay1/extras.f32',np.float32,'r',shape=(N,15));y=np.load(OLD/'Is_Laundering.npy',mmap_mode='r');ts=np.load(OLD/'Timestamp.npy',mmap_mode='r');src=np.load(OLD/'SourceRowPosition.npy',mmap_mode='r');u=np.load(OLD/'FromID.npy',mmap_mode='r');v=np.load(OLD/'ToID.npy',mmap_mode='r');return pre,x,e,y,ts,src,u,v

def initialize():
 if (O/'experiment_plan.json').exists():raise RuntimeError('plan exists')
 pre=json.loads((OLD/'preprocessing.json').read_text());behavior=[i for i,s in enumerate(pre['matrix_source_features']) if s not in ['PaymentFormat','PaymentCurrency','ReceivingCurrency']]
 runs=[{'name':'A_corrected_context','columns':list(range(148)),'extras':False,'weight':1,'regularized':False},{'name':'B_behavior_only','columns':behavior,'extras':False,'weight':1,'regularized':False},{'name':'C_motif_regularized','columns':behavior,'extras':True,'weight':1,'regularized':False},{'name':'C_motif_weight3','columns':behavior,'extras':True,'weight':3,'regularized':False}]
 write('experiment_plan.json',{'created_unix':time.time(),'seed':42,'training':[0,A],'validation':[A,B],'historical_diagnostic':[B,N],'ordinary_tail_boundary':TAIL,'runs':runs,'maximum_new_fits':4,'early_stopping':'validation average_precision only,40rounds;600trees maximum for all4fits','threshold_policy':'maximum validation transaction F1,at least50candidate transactions; tie higher recall then lower threshold','primary_selection':'highest validation transaction F1 after causal100-case/day admission; ties higher validation AP,lowerFP,lexicalname','hybrid':'only evaluate alpha0.10,0.25 convex combinations with label-independent current rule indicators using bestC; accept only higher validation AP AND nonlower validation100case F1 than C; otherwise skip historical D','budgets':[25,50,100,200],'case_policy':'online same-UTC-day connected candidate accounts; no slot refund on merge, no retrospective credit; repeat-account and oversize cases >100transactions disclosed','independent_validation':False,'no_downloads':True,'decision_gate':'new candidate needs positive ordinary validation100-case TP and either >=0.01 validationAP gain or >=0.01 validation100case F1 gain over frozen+rules without losing validation queue precision; historical remains diagnostic; SHADOW additionally requires verified shared live schema,parity,timeout,window-memory bounds,none presumed','source_schema_sha256':sha(R/'reports/ml/phase3/corrected_feature_schema.json'),'preprocessing_sha256':sha(OLD/'preprocessing.json'),'feature_extensions':'15 prior motifs/concentration/velocity/flow fields; no categorical format/currency code or IDs in B/C','training_or_queue_labels':'original Is_Laundering only for supervised training and post-admission evaluation; no reviewer labels'})

def threshold(y,p):
 order=np.argsort(-p,kind='stable');s=p[order];yy=y[order];ends=np.r_[np.flatnonzero(s[:-1]!=s[1:]),len(y)-1];count=ends+1;tp=np.cumsum(yy,dtype=np.int64)[ends];positives=int(y.sum());f1=2*tp/(count+positives);recall=tp/max(positives,1);rank=np.lexsort((s[ends],-recall,-f1));i=next(i for i in rank if count[i]>=50)
 return float(s[ends[i]])
def wilson(k,n):
 if not n:return [None,None]
 z=1.95996398454;p=k/n;d=1+z*z/n;c=(p+z*z/(2*n))/d;h=z*np.sqrt(p*(1-p)/n+z*z/(4*n*n))/d;return [float(c-h),float(c+h)]
def metrics(y,p,cut):
 if not len(y):return {'rows':0}
 pred=p>=cut;tp=int(np.sum((y==1)&pred));fp=int(pred.sum())-tp;pos=int(y.sum());f1=2*tp/(int(pred.sum())+pos) if int(pred.sum())+pos else 0
 return {'rows':len(y),'positives':pos,'prevalence':float(np.mean(y)),'alerts':int(pred.sum()),'tp':tp,'fp':fp,'precision':tp/int(pred.sum()) if pred.any() else None,'recall':tp/pos if pos else None,'f1':f1,'average_precision':float(average_precision_score(y,p)) if pos else None,'fp_per1000':1000*fp/len(y),'precision_wilson95':wilson(tp,int(pred.sum())),'recall_wilson95':wilson(tp,pos)}
def queue_metrics(y,p,ts,src,u,v,cut,cap):
 ids,work=select_cases(p,ts,src,u,v,cut,cap);chosen=np.zeros(len(y),bool);chosen[ids]=True;d=metrics(y,chosen.astype(float),.5);d.pop('average_precision',None);d['workload']=work;return d,chosen

def matrix(x,e,a,b,run):
 base=np.ascontiguousarray(x[a:b][:,run['columns']]);return np.concatenate([base,np.asarray(e[a:b])],axis=1) if run['extras'] else base

def worker(name):
 if (O/'selection_lock.json').exists() or (O/f'results/{name}.json').exists():raise RuntimeError('fit locked or completed')
 plan=json.loads((O/'experiment_plan.json').read_text());run=next(x for x in plan['runs'] if x['name']==name);pre,x,e,y,ts,src,u,v=arrays();xt=matrix(x,e,0,A,run);xv=matrix(x,e,A,B,run)
 import lightgbm as lgb
 params=dict(n_estimators=800 if run['regularized'] else 600,learning_rate=.04 if run['regularized'] else .05,num_leaves=15,max_depth=4,min_child_samples=500 if run['regularized'] else 300,subsample=.8,subsample_freq=1,colsample_bytree=.9,reg_lambda=30 if run['regularized'] else 10,reg_alpha=.1 if run['regularized'] else 0,min_split_gain=.02 if run['regularized'] else .01,scale_pos_weight=run['weight'],max_bin=63 if run['regularized'] else 127,n_jobs=4,random_state=42,verbosity=-1,metric='average_precision',deterministic=True,force_col_wise=True)
 model=lgb.LGBMClassifier(**params);started=time.perf_counter();model.fit(xt,y[:A],eval_set=[(xv,y[A:B])],callbacks=[lgb.early_stopping(40,first_metric_only=True,verbose=False)])
 fit=time.perf_counter()-started;p=model.predict_proba(xv)[:,1];cut=threshold(np.asarray(y[A:B]),p);q,_=queue_metrics(np.asarray(y[A:B]),p,ts[A:B],src[A:B],u[A:B],v[A:B],cut,100)
 np.save(W/(name+'_validation.npy'),p);joblib.dump(model,W/(name+'.joblib'),compress=3);model.booster_.save_model(str(W/(name+'.model.txt')))
 schema={'version':'mlprecision-prior-motifs-v1','base_preprocessing_sha256':sha(OLD/'preprocessing.json'),'base_encoded_columns':run['columns'],'names':[pre['matrix_features'][i] for i in run['columns']]+(json.loads((W/'replay1/manifest.json').read_text())['names'] if run['extras'] else []),'dtype':'float32','prediction_boundary':'completed observed transfer,pre-group graph state','threshold':cut,'model_sha256':sha(W/(name+'.model.txt'))}
 write(f'results/{name}.schema.json',schema)
 result={'name':name,'configuration':run,'parameters':params,'fit_seconds':fit,'best_iteration':model.best_iteration_,'peak_process_rss_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'feature_count':xt.shape[1],'threshold':cut,'validation':metrics(np.asarray(y[A:B]),p,cut),'validation100cases':q,'model_sha256':sha(W/(name+'.joblib')),'text_model_sha256':schema['model_sha256'],'historical_scored':False,'gain_importance':sorted([{'feature':n,'gain':float(g)} for n,g in zip(schema['names'],model.booster_.feature_importance(importance_type='gain'))],key=lambda r:-r['gain'])}
 write(f'results/{name}.json',result);print(json.dumps({k:result[k] for k in ['name','fit_seconds','best_iteration','threshold','validation','validation100cases']},indent=2),flush=True)

if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['init','worker']);parser.add_argument('--name');args=parser.parse_args()
 if args.mode=='init':initialize()
 else:worker(args.name)
