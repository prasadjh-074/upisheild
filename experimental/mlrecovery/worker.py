from common import *
import argparse,joblib

def worker(name,test=False):
 run=next(r for r in read('experiment_plan.json')['runs'] if r['name']==name);path=O/f'results/{name}.json';pre,x,y,ts,src,u,v=data()
 if test:
  lock=read('selection_lock.json');assert name in lock['methods_to_score'];assert path.exists();result=read(f'results/{name}.json');a,b=B,N
 else:
  assert not (O/'selection_lock.json').exists();assert not path.exists();a,b=0,A
 t0=time.perf_counter();family=run['family']
 if family=='cat':
  from catboost import CatBoostClassifier
  if test:
   model=CatBoostClassifier();model.load_model(str(W/(name+'.cbm')));p=model.predict_proba(native_pool(x,B,N))[:,1]
  else:
   train=native_pool(x,0,A,np.asarray(y[:A]));val=native_pool(x,A,B,np.asarray(y[A:B]));model=CatBoostClassifier(**run['params']);model.fit(train,eval_set=val,early_stopping_rounds=60,verbose=100);p=model.predict_proba(val)[:,1];model.save_model(str(W/(name+'.cbm')));best=int(model.get_best_iteration())
 else:
  if family=='xgb':sys.path.insert(0,str(OLD/'deps'));from xgboost import XGBClassifier
  else:import lightgbm as lgb
  if test:
   model=joblib.load(W/(name+'.joblib'));p=model.predict_proba(encoded(x,B,N,run))[:,1]
  else:
   train=encoded(x,0,A,run);val=encoded(x,A,B,run)
   if family=='lgb':
    model=lgb.LGBMClassifier(**run['params']);model.fit(train,np.asarray(y[:A]),eval_set=[(val,np.asarray(y[A:B]))],callbacks=[lgb.early_stopping(60,first_metric_only=True,verbose=True),lgb.log_evaluation(100)]);best=int(model.best_iteration_)
   else:
    model=XGBClassifier(**run['params']);model.fit(train,np.asarray(y[:A]),eval_set=[(val,np.asarray(y[A:B]))],verbose=100);best=int(model.best_iteration)
   p=model.predict_proba(val)[:,1];joblib.dump(model,W/(name+'.joblib'),compress=3)
   if family=='lgb':model.booster_.save_model(str(W/(name+'.model.txt')))
 elapsed=time.perf_counter()-t0
 if test:
  check=model.predict_proba(native_pool(x,A,A+256) if family=='cat' else encoded(x,A,A+256,run))[:,1];expected=np.load(W/(name+'_validation.npy'),mmap_mode='r')[:256];error=float(np.max(np.abs(check-expected)))
  if error>1e-12:raise RuntimeError('Reloaded model predictions do not match saved validation scores')
  np.save(W/(name+'_historical.npy'),p);write(f'historical/{name}.json',{'method':name,'scoring_seconds':elapsed,'rows':len(p),'selection_lock_sha256':sha(O/'selection_lock.json'),'validation_reload_check':{'rows':256,'max_absolute_error':error,'tolerance':1e-12,'scope':'Python saved-weight reload, not Go serving parity'}});print('HISTORICAL SCORED',name,flush=True);return
 np.save(W/(name+'_validation.npy'),p);thresholds=threshold_table(np.asarray(y[A:B]),p);cut=thresholds['f1']['threshold'];q,_=queue(np.asarray(y[A:B]),p,ts[A:B],src[A:B],u[A:B],v[A:B],cut,100);f=read('format_contract.json');fmt=np.load(W/'format_codes.npy',mmap_mode='r')[A:B];ach=fmt==f['ACH_code'];m=metric(np.asarray(y[A:B]),p,cut)
 modelpath=W/(name+('.cbm' if family=='cat' else '.joblib'));result={'name':name,'configuration':run,'fit_and_validation_seconds':elapsed,'best_iteration':best,'peak_process_rss_bytes':int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),'validation':m,'validation_ACH':metric(np.asarray(y[A:B])[ach],p[ach],cut),'validation_nonACH':metric(np.asarray(y[A:B])[~ach],p[~ach],cut),'thresholds':thresholds,'validation100cases':q,'model_sha256':sha(modelpath),'model_path':str(modelpath.relative_to(R)),'historical_scored':False,'independent_validation':False,'production_model':False}
 # Four chronological validation blocks are descriptive stability checks, not new holdouts.
 ends=[0]+[int(np.searchsorted(ts[A:B],ts[A+int((B-A)*k/4)],side='left')) for k in [1,2,3]]+[B-A];result['validation_time_blocks']=[metric(np.asarray(y[A:B])[a:b],p[a:b],cut) for a,b in zip(ends[:-1],ends[1:])]
 write(f'results/{name}.json',result);print('RESULT',json.dumps({'name':name,'validation':m,'nonACH':result['validation_nonACH'],'best_iteration':best,'seconds':elapsed}),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('name');p.add_argument('--test',action='store_true');args=p.parse_args();worker(args.name,args.test)
