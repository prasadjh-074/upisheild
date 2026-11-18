"""Shared research-only helpers; frozen source and caches are read-only."""
import os
os.environ.setdefault('OMP_NUM_THREADS','4');os.environ.setdefault('OPENBLAS_NUM_THREADS','2');os.environ.setdefault('POLARS_MAX_THREADS','4')
from pathlib import Path
import json,sys,hashlib,time,resource,platform
import numpy as np
from sklearn.metrics import average_precision_score,brier_score_loss,log_loss
R=Path(__file__).resolve().parents[2];O=R/'reports/ml/ml_recovery_20261116';W=O/'work';OLD=R/'reports/ml/phase4/work';A=3046861;B=4062781;N=5078345;TAIL=1662854400
sys.path.insert(0,str(R/'experimental/mlprecision'))
from queues import select_cases

def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
def write(name,d):
 p=O/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d,indent=2,allow_nan=False,default=lambda v:v.item() if isinstance(v,np.generic) else str(v))+'\n')
def read(n):return json.loads((O/n).read_text())
def data():
 pre=json.loads((OLD/'preprocessing.json').read_text());x=np.memmap(OLD/'features.f32',np.float32,'r',shape=tuple(pre['shape']));arrays=[np.load(OLD/(k+'.npy'),mmap_mode='r') for k in ['Is_Laundering','Timestamp','SourceRowPosition','FromID','ToID']];return pre,x,*arrays

def wilson(k,n):
 if not n:return [None,None]
 z=1.95996398454;p=k/n;d=1+z*z/n;c=(p+z*z/(2*n))/d;h=z*np.sqrt(p*(1-p)/n+z*z/(4*n*n))/d;return [max(0.,float(c-h)),min(1.,float(c+h))]
def metric(y,p,cut,ap=True):
 if not len(y):return {'rows':0}
 chosen=p>=cut;tp=int(np.sum(chosen&(y==1)));alerts=int(chosen.sum());pos=int(y.sum());fp=alerts-tp;den=alerts+pos
 r={'rows':len(y),'positives':pos,'prevalence':float(y.mean()),'threshold':cut,'tp':tp,'fp':fp,'fn':pos-tp,'alerts':alerts,'precision':tp/alerts if alerts else None,'recall':tp/pos if pos else None,'f1':2*tp/den if den else 0.,'precision_wilson95':wilson(tp,alerts),'recall_wilson95':wilson(tp,pos),'fp_per1000':1000*fp/len(y),'alert_rate':alerts/len(y)}
 if ap:r['average_precision']=float(average_precision_score(y,p)) if pos else None
 return r

def threshold_table(y,p,minimum=50):
 if len(y)!=len(p) or not np.isfinite(p).all():raise ValueError('invalid scores')
 order=np.argsort(-p,kind='stable');s=p[order];ends=np.r_[np.flatnonzero(s[:-1]!=s[1:]),len(y)-1];count=ends+1;tp=np.cumsum(y[order],dtype=np.int64)[ends];prec=tp/count;rec=tp/max(int(y.sum()),1);f1=2*tp/(count+int(y.sum()));z=1.95996398454;den=1+z*z/count;lower=(prec+z*z/(2*count)-z*np.sqrt(prec*(1-prec)/count+z*z/(4*count*count)))/den;support=count>=minimum
 def choose(mask,objective):
  ids=np.flatnonzero(mask)
  if not len(ids):return {'status':'no_supported_threshold','threshold':None,'minimum_alerts':minimum}
  sort=np.lexsort((s[ends[ids]],-rec[ids],-objective[ids]));i=int(ids[sort[0]])
  return {'status':'selected','threshold':float(s[ends[i]]),'alerts':int(count[i]),'tp':int(tp[i]),'fp':int(count[i]-tp[i]),'precision':float(prec[i]),'recall':float(rec[i]),'f1':float(f1[i]),'precision_wilson95':wilson(int(tp[i]),int(count[i]))}
 result={'f1':choose(support,f1)}
 for target in [.5,.75,.9]:result['precision'+str(target)]=choose(support&(prec>=target),rec)
 result['wilson90']=choose(support&(prec>=.9)&(lower>=.9),rec)
 return result

def queue(y,p,ts,src,u,v,cut,cap):
 ids,w=select_cases(p,ts,src,u,v,cut,cap);chosen=np.zeros(len(y),bool);chosen[ids]=True;result=metric(y,chosen.astype(float),.5,False);result['workload']=w;result['ordinary']=metric(y[ts<TAIL],chosen[ts<TAIL].astype(float),.5,False);result['tail']=metric(y[ts>=TAIL],chosen[ts>=TAIL].astype(float),.5,False);return result,chosen

def encoded(x,a,b,run):
 xx=np.asarray(x[a:b],np.float32)
 if run['extras']:
  e=np.memmap(R/'reports/final_completion/ml_precision_research/work/replay1/extras.f32',np.float32,'r',shape=(N,15));xx=np.concatenate([xx,e[a:b]],axis=1)
 return xx

def category_order(contract):
 names=contract['names'];vocab=contract['vocabulary']
 if len(names)!=len(set(names)) or set(names)!=set(vocab):raise ValueError('categorical column order does not match vocabulary')
 return names

def native_frame(x,a,b):
 import pandas as pd
 pre=json.loads((OLD/'preprocessing.json').read_text());cols=[i for i,n in enumerate(pre['matrix_source_features']) if n not in pre['categorical_vocabulary_training']];d=pd.DataFrame(np.asarray(x[a:b][:,cols]),columns=[pre['matrix_features'][i] for i in cols]);codes=np.load(W/'category_codes.npy',mmap_mode='r');contract=read('category_contract.json');vocab=contract['vocabulary'];names=category_order(contract)
 for j,name in enumerate(names):d[name]=pd.Categorical.from_codes(np.asarray(codes[a:b,j]),categories=vocab[name]+['__UNKNOWN__'])
 return d,names

def native_pool(x,a,b,labels=None):
 from catboost import Pool
 d,names=native_frame(x,a,b)
 return Pool(d,label=labels,cat_features=names)
