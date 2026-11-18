"""Two predeclared pooled fits; no new features; saved only to ignored work/."""
from study import *
import joblib,lightgbm as lgb,resource

def fit(name,test=False):
 plan=read('training_plan.json');run=next(r for r in plan['fits'] if r['name']==name)
 pre,x,y,ts,src,u,v,fmt,names=inputs();start=time.perf_counter()
 if test:
  lock=read('allocation_lock.json');model=joblib.load(W/(name+'.joblib'));a,b=c.B,c.N
 else:
  assert not (O/'fits'/f'{name}.json').exists();assert not (O/'targeted_threshold_lock.json').exists()
  ids=np.flatnonzero(fmt[:c.A]!=0);val=np.flatnonzero(fmt[c.A:c.B]!=0)+c.A
  model=lgb.LGBMClassifier(**run['params']);model.fit(np.asarray(x[ids]),np.asarray(y[ids]),eval_set=[(x[val], y[val])],callbacks=[lgb.early_stopping(60,first_metric_only=True),lgb.log_evaluation(100)])
  joblib.dump(model,W/(name+'.joblib'),compress=3);a,b=c.A,c.B
 suffix='historical_test' if test else 'validation';p=np.load(c.OLD/f'predictions/lgb_original_{suffix}.npy').copy();ids=np.flatnonzero(fmt[a:b]!=0)
 p[ids]=model.predict_proba(np.asarray(x[ids+a]))[:,1]
 np.save(W/(name+'_'+('historical' if test else 'validation')+'.npy'),p)
 if test:
  vv=np.flatnonzero(fmt[c.A:c.B]!=0)[:256];actual=model.predict_proba(np.asarray(x[vv+c.A]))[:,1];expected=np.load(W/(name+'_validation.npy'))[vv];err=float(np.max(np.abs(actual-expected)));assert err<=1e-12
  save('historical/'+name+'.json',{'selection_lock_sha256':c.sha(O/'allocation_lock.json'),'reload_rows':len(vv),'reload_max_abs_error':err,'seconds':time.perf_counter()-start,'rows':b-a});return
 cuts={}
 for j,n in enumerate(names):
  if j==0:continue
  mask=fmt[a:b]==j;yy=y[a:b][mask]
  cuts[n]=c.threshold_table(yy,p[mask],20)['f1'] if len(yy) and yy.sum() else {'threshold':None,'status':'no_validation_positives'}
 non=fmt[a:b]!=0
 save('fits/'+name+'.json',{'name':name,'params':run['params'],'model_sha256':c.sha(W/(name+'.joblib')),'best_iteration':model.best_iteration_,'fit_and_validation_seconds':time.perf_counter()-start,'peak_process_rss_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'training_rows':len(np.flatnonzero(fmt[:c.A]!=0)),'training_positives':int(y[:c.A][fmt[:c.A]!=0].sum()),'thresholds':cuts,'nonACH_validation_AP':float(c.average_precision_score(y[a:b][non],p[non])),'prediction_contract':'ACH probabilities from frozen Phase4; new model predicts nonACH only; routing is not jointly calibrated'})
 print('FIT FINISHED',name,'AP',c.average_precision_score(y[a:b][non],p[non]),flush=True)

if __name__=='__main__':fit(sys.argv[1],'--test' in sys.argv)
