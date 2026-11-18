"""Validation-only model/threshold selection. Historical arrays forbidden here."""
from common import *

def lock():
 if (O/'selection_lock.json').exists():raise RuntimeError('selection already locked')
 pre,x,y,ts,src,u,v=data();yy=np.asarray(y[A:B]);rows={};preds={};candidates=[]
 frozen=np.load(OLD/'predictions/lgb_original_validation.npy');cut=.09536953007773108
 rows['frozen_Phase4']={'name':'frozen_Phase4','validation':metric(yy,frozen,cut),'thresholds':threshold_table(yy,frozen),'reference':True};preds['frozen_Phase4']=frozen
 for run in read('experiment_plan.json')['runs']:
  path=O/f'results/{run["name"]}.json'
  if not path.exists():continue
  r=read(f'results/{run["name"]}.json');rows[run['name']]=r;preds[run['name']]=np.load(W/(run['name']+'_validation.npy'));candidates.append(run)
 lgbs=[r['name'] for r in candidates if r['family']=='lgb'];ensembles={}
 if lgbs:
  best=min(lgbs,key=lambda n:(-rows[n]['validation']['average_precision'],-rows[n]['validation']['f1'],n))
  for other in [r['name'] for r in candidates if r['family'] in ['xgb','cat']]:
   for alpha in [.25,.5,.75]:
    name=f'ensemble_{other}_lgb{alpha}';pp=alpha*preds[best]+(1-alpha)*preds[other];table=threshold_table(yy,pp);m=metric(yy,pp,table['f1']['threshold']);r={'name':name,'validation':m,'thresholds':table,'weights':{best:alpha,other:1-alpha},'new_model_fit':False};rows[name]=r;preds[name]=pp;ensembles[name]=r['weights'];np.save(W/(name+'_validation.npy'),pp)
 ranked=sorted(rows,key=lambda n:(-rows[n]['validation']['average_precision'],-rows[n]['validation']['f1'],n));winner=ranked[0]
 output={'selected':winner,'created_unix':time.time(),'selection_inputs':'validation only','historical_previously_examined':True,'current_historical_predictions_scored':False,'methods_to_score':[r['name'] for r in candidates],'ensembles':ensembles,'thresholds':{n:r['thresholds'] for n,r in rows.items()},'validation_ranking':[{'name':n,'AP':rows[n]['validation']['average_precision'],'F1':rows[n]['validation']['f1']} for n in ranked],'results':rows,'primary_threshold':rows[winner]['thresholds']['f1']['threshold'],'production_promotion':False,'independent_validation':False}
 write('selection_lock.json',output);print('LOCKED',winner,output['validation_ranking'][:4],flush=True)
if __name__=='__main__':lock()
