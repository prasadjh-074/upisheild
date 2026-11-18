"""Bounded Phase4 worker/runner. Test scoring is forbidden before a selection lock."""
import os
os.environ.setdefault('OPENBLAS_NUM_THREADS','2');os.environ.setdefault('OMP_NUM_THREADS','4');os.environ.setdefault('POLARS_MAX_THREADS','4')
from pathlib import Path
import json,time,sys,platform,resource,warnings,subprocess,argparse
import numpy as np
import joblib
from sklearn.metrics import average_precision_score,roc_auc_score,precision_recall_curve
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'reports/ml/phase4';W=OUT/'work';A=3046861;B=4062781;N=5078345;SEED=42
sys.path.insert(0,str(W/'deps'))

def rss():
 v=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss;return int(v if platform.system()=='Darwin' else v*1024)
def plan():
 common={'group':'all','training':'original','positive_weight':1}
 runs=[{**common,'name':'logreg_weighted_under100','family':'logreg','training':'under100'}, {**common,'name':'rf_balanced_under100','family':'rf','training':'under100'}, {**common,'name':'xgb_original','family':'xgb'},{**common,'name':'xgb_weight10','family':'xgb','positive_weight':10},{**common,'name':'lgb_original','family':'lgb'},{**common,'name':'lgb_weight10','family':'lgb','positive_weight':10},{**common,'name':'lgb_under100','family':'lgb','training':'under100'}]
 runs += [{**common,'name':'logistic_sgd_original','family':'sgd','balanced':False},{**common,'name':'logistic_sgd_weighted_original','family':'sgd','balanced':True}]
 runs += [{**common,'name':'lgb_ablation_'+g,'family':'lgb','group':g} for g in ['basic','basic_temporal','basic_graph','basic_currency']]
 return {'seed':SEED,'runs':runs,'threshold_policy':'validation maximum F1 with >=50 candidate transactions; ties higher recall then lower threshold; aspirational goals reported separately','selection_policy':'highest validation AP, then validation F1, then lower fit seconds; no historical-test inspection before lock','feature_version':'phase3-causal-currency-v1','threads':{'lgb':4,'xgb':2,'rf':2},'validation_and_test_rebalanced':False,'goal_precision_recall_f1':[.2,.2,.2],'stretch_precision_recall':[.4,.4]}

def threshold_selection(y,p):
 order=np.argsort(p,kind='stable');s=p[order];yy=y[order];starts=np.r_[0,np.flatnonzero(s[1:]!=s[:-1])+1];cut=s[starts];positive=np.r_[0,np.cumsum(yy,dtype=np.int64)];count=len(y)-starts;tp=int(y.sum())-positive[starts];precision=tp/count;recall=tp/int(y.sum());f1=np.divide(2*precision*recall,precision+recall,out=np.zeros_like(precision),where=precision+recall>0)
 allowed=count>=50;rank=np.lexsort((cut,-recall,-f1));idx=int(next(i for i in rank if allowed[i]));goal=allowed&(precision>=.2)&(recall>=.2)&(f1>=.2)
 top=[int(i) for i in rank if allowed[i]][:10]
 return float(cut[idx]),{'selected_threshold':float(cut[idx]),'precision':float(precision[idx]),'recall':float(recall[idx]),'f1':float(f1[idx]),'alerts':int(count[idx]),'validation_thresholds_evaluated':len(starts),'any_validation_threshold_reaches_20pct_all_three':bool(goal.any()),'selected_reaches_20pct_all_three':bool(goal[idx]),'top_validation_thresholds':[{'threshold':float(cut[i]),'precision':float(precision[i]),'recall':float(recall[i]),'f1':float(f1[i]),'alerts':int(count[i])} for i in top]}

def metrics(y,p,threshold,timestamps=None,sources=None,curve=True):
 if not len(y):return {'rows':0,'status':'empty_segment'}
 pos=int(y.sum());pred=p>=threshold;tp=int(np.sum(pred&(y==1)));fp=int(np.sum(pred&(y==0)));fn=pos-tp;tn=len(y)-pos-fp
 precision=tp/(tp+fp) if tp+fp else 0;recall=tp/pos if pos else None
 result={'rows':len(y),'positives':pos,'prevalence':float(y.mean()),'threshold':float(threshold),'alerts':int(pred.sum()),'tp':tp,'fp':fp,'fn':fn,'tn':tn,'precision':precision,'recall':recall,'f1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0,'average_precision':float(average_precision_score(y,p)) if pos else None,'roc_auc':float(roc_auc_score(y,p)) if 0<pos<len(y) else None,'fp_per_1000':1000*fp/len(y),'goals_met':bool(recall is not None and precision>=.2 and recall>=.2 and 2*tp/(2*tp+fp+fn)>=.2)}
 order=np.argsort(-p,kind='stable');result['at_k']={}
 for k in [50,100,500,1000]:
  size=min(k,len(y));true=int(y[order[:size]].sum());result['at_k'][str(k)]={'selected':size,'tp':true,'precision':true/size,'recall':true/pos if pos else None}
 if timestamps is not None:
  days=timestamps//86400;result['retrospective_daily_top_k']={}
  for k in [50,100,500,1000]:
   selected=[];expected=0.0
   for day in np.unique(days):
    ids=np.flatnonzero(days==day);rank=np.lexsort((sources[ids],timestamps[ids],-p[ids]));selected.extend(ids[rank[:k]].tolist());expected+=min(k,len(ids))*float(y[ids].mean())
   true=int(y[selected].sum());result['retrospective_daily_top_k'][str(k)]={'selected':len(selected),'tp':true,'precision':true/len(selected),'recall':true/pos if pos else None,'random_within_day_expected_precision':expected/len(selected),'random_within_day_expected_recall':expected/pos if pos else None,'interpretation':'day-close ranking, not causal live admission; segment population and random expectation required'}
 if curve and pos:
  pr,re,_=precision_recall_curve(y,p,drop_intermediate=True);result['pr_curve']={'precision':pr.tolist(),'recall':re.tolist(),'exact_average_precision':result['average_precision']}
 return result

def data():
 pre=json.loads((W/'preprocessing.json').read_text());x=np.memmap(W/'features.f32',dtype=np.float32,mode='r',shape=tuple(pre['shape']));y=np.load(W/'Is_Laundering.npy',mmap_mode='r');return pre,x,y

def build(config):
 if config['family']=='sgd':
  from sklearn.linear_model import SGDClassifier
  return SGDClassifier(loss='log_loss',penalty='l2',alpha=.0001,class_weight='balanced' if config['balanced'] else None,max_iter=30,tol=.001,average=True,random_state=SEED,early_stopping=False)
 if config['family']=='logreg':
  from sklearn.linear_model import LogisticRegression
  return LogisticRegression(C=.1,class_weight='balanced',solver='saga',max_iter=200,tol=.001,random_state=SEED)
 if config['family']=='rf':
  from sklearn.ensemble import RandomForestClassifier
  return RandomForestClassifier(n_estimators=120,max_depth=12,min_samples_leaf=30,max_features='sqrt',class_weight='balanced',n_jobs=2,random_state=SEED)
 if config['family']=='xgb':
  from xgboost import XGBClassifier
  return XGBClassifier(n_estimators=250,max_depth=4,learning_rate=.05,subsample=.8,colsample_bytree=.9,tree_method='hist',max_bin=64,scale_pos_weight=config['positive_weight'],objective='binary:logistic',eval_metric='aucpr',early_stopping_rounds=30,n_jobs=2,random_state=SEED)
 from lightgbm import LGBMClassifier
 return LGBMClassifier(n_estimators=600,learning_rate=.05,num_leaves=15,max_depth=4,min_child_samples=300,subsample=.8,subsample_freq=1,colsample_bytree=.9,reg_lambda=10,min_split_gain=.01,scale_pos_weight=config['positive_weight'],max_bin=127,n_jobs=4,random_state=SEED,verbosity=-1)

def subset(x,a,b,cols,allcols):
 if len(cols)==allcols:return x[a:b]
 return np.ascontiguousarray(x[a:b][:,cols])
def worker(name):
 np.random.seed(SEED);config=next(c for c in json.loads((OUT/'experiment_plan.json').read_text())['runs'] if c['name']==name);pre,x,y=data();cols=pre['feature_groups'][config['group']];dim=x.shape[1];xv=subset(x,A,B,cols,dim);yv=np.asarray(y[A:B]);indices=np.load(W/'train_undersample_100to1.npy') if config['training']=='under100' else None
 if indices is not None:xt=np.ascontiguousarray(x[indices][:,cols]);yt=np.asarray(y[indices])
 else:xt=subset(x,0,A,cols,dim);yt=np.asarray(y[:A])
 model=build(config);params=model.get_params();started=time.perf_counter()
 with warnings.catch_warnings(record=True) as captured:
  warnings.simplefilter('always')
  if config['family']=='lgb':
   import lightgbm as lgb
   model.fit(xt,yt,eval_set=[(xv,yv)],eval_metric='average_precision',callbacks=[lgb.early_stopping(40,first_metric_only=True,verbose=False)])
  elif config['family']=='xgb':model.fit(xt,yt,eval_set=[(xv,yv)],verbose=False)
  else:model.fit(xt,yt)
 fit_seconds=time.perf_counter()-started;fit_peak=rss();pv=model.predict_proba(xv)[:,1].astype(np.float64);threshold,selection=threshold_selection(yv,pv)
 timestamps=np.load(W/'Timestamp.npy',mmap_mode='r');sources=np.load(W/'SourceRowPosition.npy',mmap_mode='r');val=metrics(yv,pv,threshold,timestamps[A:B],sources[A:B]);np.save(W/'predictions'/(name+'_validation.npy'),pv)
 model.predict_proba(xv[:1]);single=[];batch=[]
 for index in np.linspace(0,len(xv)-1024,100,dtype=int):
  t=time.perf_counter_ns();model.predict_proba(xv[index:index+1]);single.append((time.perf_counter_ns()-t)/1e6)
 for index in np.linspace(0,len(xv)-1024,20,dtype=int):
  t=time.perf_counter_ns();model.predict_proba(xv[index:index+1024]);batch.append((time.perf_counter_ns()-t)/1e6)
 if config['family']=='lgb':imp=model.booster_.feature_importance(importance_type='gain');kind='training split gain'
 elif hasattr(model,'coef_'):imp=np.abs(model.coef_[0]);kind='absolute standardized logistic coefficient'
 else:imp=model.feature_importances_;kind='tree impurity importance' if config['family']=='rf' else 'tree gain importance'
 importance=[{'feature':pre['matrix_features'][cols[i]],'source_feature':pre['matrix_source_features'][cols[i]],'importance':float(imp[i])} for i in np.argsort(-imp)]
 modelpath=W/'models'/(name+'.joblib');joblib.dump(model,modelpath,compress=3)
 versions={}
 for lib in ['numpy','sklearn','lightgbm','xgboost']:
  try:versions[lib]=getattr(__import__(lib),'__version__','unknown')
  except ImportError:pass
 row={'name':name,'config':config,'estimator_class':type(model).__name__,'parameters':params,'seed':SEED,'feature_version':pre['source_schema_sha256'],'feature_group':config['group'],'transformed_features':len(cols),'training_rows':len(yt),'training_positives':int(yt.sum()),'training_prevalence':float(yt.mean()),'fit_seconds':fit_seconds,'fit_peak_rss_bytes':fit_peak,'worker_peak_rss_bytes':rss(),'warnings':list(dict.fromkeys(str(w.message) for w in captured)),'versions':versions,'best_iteration':int(getattr(model,'best_iteration_',0) or getattr(model,'best_iteration',0) or 0),'threshold_selection':selection,'validation':val,'importance_kind':kind,'feature_importance':importance,'latency':{'scope':'model predict_proba on preprocessed features; excludes feature generation, preprocessing, IO, API and browser','single_row_samples':len(single),'single_row_p50_ms':float(np.median(single)),'single_row_p95_ms':float(np.percentile(single,95)),'single_row_p99_ms':float(np.percentile(single,99)),'batch_rows':1024,'batch_samples':len(batch),'batch_p50_ms':float(np.median(batch)),'batch_p99_ms':float(np.percentile(batch,99))},'model_path':str(modelpath.relative_to(ROOT)),'historical_test_scored':False}
 (OUT/'results'/(name+'.json')).write_text(json.dumps(row,indent=2,default=str)+'\n');print(json.dumps({'name':name,'fit_seconds':fit_seconds,'validation_ap':val['average_precision'],'precision':val['precision'],'recall':val['recall'],'f1':val['f1'],'warnings':row['warnings']},indent=2),flush=True)

def evaluate_test(name):
 lock=json.loads((OUT/'selection_lock.json').read_text());assert name in lock['evaluated_candidates']
 row=json.loads((OUT/'results'/(name+'.json')).read_text());pre,x,y=data();cols=pre['feature_groups'][row['feature_group']];xt=subset(x,B,N,cols,x.shape[1]);model=joblib.load(ROOT/row['model_path']);p=model.predict_proba(xt)[:,1].astype(np.float64);threshold=row['threshold_selection']['selected_threshold'];np.save(W/'predictions'/(name+'_historical_test.npy'),p)
 ts=np.load(W/'Timestamp.npy',mmap_mode='r')[B:];src=np.load(W/'SourceRowPosition.npy',mmap_mode='r')[B:];yy=np.asarray(y[B:]);row['historical_test_diagnostic']=metrics(yy,p,threshold,ts,src);row['historical_test_segments']={}
 for segment,mask in [('ordinary',ts<1662854400),('sparse_tail',ts>=1662854400)]:row['historical_test_segments'][segment]=metrics(yy[mask],p[mask],threshold,ts[mask],src[mask],curve=False)
 # Fixed, labeled diagnostic examples; never fed back into training or selection.
 errors={}
 for kind,mask in [('false_positive',(yy==0)&(p>=threshold)),('false_negative',(yy==1)&(p<threshold))]:
  ids=np.flatnonzero(mask);order=np.lexsort((src[ids],ts[ids],-p[ids]));errors[kind]=[{'event_time_position':int(B+i),'source_row_position':int(src[i]),'timestamp':int(ts[i]),'score':float(p[i]),'label':int(yy[i]),'segment':'ordinary' if ts[i]<1662854400 else 'sparse_tail'} for i in ids[order[:20]]]
 row['error_samples_diagnostic_only']=errors;row['historical_test_scored']=True;(OUT/'results'/(name+'.json')).write_text(json.dumps(row,indent=2,default=str)+'\n');print(name,'historical diagnostic AP',row['historical_test_diagnostic']['average_precision'],flush=True)

def run():
 assert (OUT/'full_feature_generation_manifest.json').exists()
 for directory in [W/'models',W/'predictions',OUT/'results',OUT/'logs']:directory.mkdir(exist_ok=True)
 planpath=OUT/'experiment_plan.json'
 if planpath.exists():assert json.loads(planpath.read_text())==plan()
 else:planpath.write_text(json.dumps(plan(),indent=2)+'\n')
 env=os.environ.copy();env['PYTHONPATH']=str(W/'deps')+os.pathsep+str(ROOT);env['PYTHONDONTWRITEBYTECODE']='1';env['OPENBLAS_NUM_THREADS']='2';env['OMP_NUM_THREADS']='4';env['POLARS_MAX_THREADS']='4'
 results=[]
 for config in plan()['runs']:
  name=config['name'];path=OUT/'results'/(name+'.json')
  if not path.exists():
   print('TRAIN',name,flush=True)
   with (OUT/'logs'/(name+'.txt')).open('w') as f:r=subprocess.run([sys.executable,__file__,'--worker',name],cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT)
   if r.returncode:raise RuntimeError(f'{name} failed; see its log; no test scored')
  row=json.loads(path.read_text());results.append(row);print('VALIDATION',name,'AP',row['validation']['average_precision'],'fit_s',row['fit_seconds'],flush=True)
 ranked=sorted(results,key=lambda r:(-r['validation']['average_precision'],-r['validation']['f1'],r['fit_seconds']));winner=ranked[0]
 lock={'selected_model':winner['name'],'selection_policy':plan()['selection_policy'],'validation_only':True,'threshold_policy':plan()['threshold_policy'],'selected_threshold':winner['threshold_selection']['selected_threshold'],'evaluated_candidates':[r['name'] for r in results],'validation_ranking':[{k:r[k] for k in ['name','fit_seconds','worker_peak_rss_bytes']}|{'validation_ap':r['validation']['average_precision'],'validation_f1':r['validation']['f1']} for r in ranked],'historical_test_predictions_available_at_lock':False,'created_unix_time':time.time()}
 lockpath=OUT/'selection_lock.json'
 if lockpath.exists():assert json.loads(lockpath.read_text())['selected_model']==winner['name']
 else:lockpath.write_text(json.dumps(lock,indent=2)+'\n')
 print('SELECTION LOCKED',winner['name'],flush=True)
 for row in results:
  name=row['name'];old=json.loads((OUT/'results'/(name+'.json')).read_text())
  if old['historical_test_scored']:continue
  with (OUT/'logs'/(name+'_test.txt')).open('w') as f:r=subprocess.run([sys.executable,__file__,'--test',name],cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT)
  if r.returncode:raise RuntimeError(name+' test evaluation failed')
  print('DIAGNOSTIC COMPLETE',name,flush=True)
 registry={'feature_data':json.loads((OUT/'full_feature_generation_manifest.json').read_text()),'plan':plan(),'selection':json.loads(lockpath.read_text()),'experiments':[json.loads((OUT/'results'/(c['name']+'.json')).read_text()) for c in plan()['runs']],'independent_confirmation':False,'release_status':'manual_review_only','automated_actions_allowed':False}
 (OUT/'model_experiment_registry.json').write_text(json.dumps(registry,indent=2,default=str)+'\n');print('ALL EXPERIMENTS COMPLETE',flush=True)
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--worker');parser.add_argument('--test');args=parser.parse_args()
 if args.worker:worker(args.worker)
 elif args.test:evaluate_test(args.test)
 else:run()
