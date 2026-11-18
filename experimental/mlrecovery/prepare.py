from common import *
import polars as pl

def main():
 pre,x,y,ts,src,u,v=data();cols=['PaymentFormat','PaymentCurrency','ReceivingCurrency'];frame=pl.read_parquet(OLD/'features.parquet',columns=cols);vocab=pre['categorical_vocabulary_training'];codes=np.empty((N,3),np.int8)
 for j,k in enumerate(cols):
  mapping={c:i for i,c in enumerate(vocab[k])};codes[:,j]=frame[k].replace_strict(mapping,default=len(mapping)).cast(pl.Int8).to_numpy()
 np.save(W/'category_codes.npy',codes);write('category_contract.json',{'vocabulary':vocab,'fitted_on_training_only':True,'source_preprocessing_sha256':sha(OLD/'preprocessing.json'),'names':cols,'unknown_sentinel':'__UNKNOWN__','native_numeric_inputs':'identical108normalized/imputed numerical/missing columns as frozen preprocessing','no_ids_no_timestamps_no_labels':True})
 names=vocab['PaymentFormat'];np.save(W/'format_codes.npy',codes[:,0]);write('format_contract.json',{'names':names,'ACH_code':names.index('ACH')})
 fmt=codes[:,0];parts=[]
 for split,a,b in [('train',0,A),('validation',A,B)]:
  for code,name in enumerate(names):
   mask=fmt[a:b]==code;yy=np.asarray(y[a:b])[mask];parts.append({'split':split,'format':name,'rows':len(yy),'positive_labels':int(yy.sum()),'prevalence':float(yy.mean()) if len(yy) else None})
 write('development_label_support.json',parts)
 # Examine training fit quality only; historical arrays are not used here.
 import joblib
 model=joblib.load(OLD/'models/lgb_original.joblib');rng=np.random.default_rng(20261116);ids=np.sort(rng.choice(A,250000,replace=False));p=model.predict_proba(np.asarray(x[ids]))[:,1];table=threshold_table(np.asarray(y[A:B]),np.load(OLD/'predictions/lgb_original_validation.npy'));cut=.09536953007773108
 write('baseline_capacity_audit.json',{'frozen_model_best_iteration':model.best_iteration_,'configured_max_iterations':model.get_params()['n_estimators'],'best_iteration_fraction_of_cap':model.best_iteration_/model.get_params()['n_estimators'],'training_diagnostic_sample':'seed20261116 uniform250000rows; no balanced resampling','training_sample':metric(np.asarray(y[ids]),p,cut),'training_sample_positive_labels':int(y[ids].sum()),'validation_operating_points':table,'hypothesis':'Model selection was close to600-tree ceiling; extending cap is a controlled budget experiment, not proof of underfitting. Deeper/motif/native-model controls are separately predeclared.','historical_used_for_this_diagnostic':False})
 print('PREPARED native categories; frozen best',model.best_iteration_,'of',model.get_params()['n_estimators'],flush=True)
if __name__=='__main__':main()
