"""Post-lock integrity, validation ablation and isolated inference evidence."""
from study import *

def integrity():
 pre,x,e,y,ts,src,u,v=arrays();one=json.loads((W/'replay1/manifest.json').read_text());two=json.loads((W/'replay2/manifest.json').read_text());assert one['features_sha256']==two['features_sha256']==sha(W/'replay1/extras.f32')
 # Independently verify the complete source-row/time mapping, not labels.
 raw=pl.read_csv(R/'HI-Small_Trans.csv',columns=['Timestamp']).with_row_index('source').with_columns(pl.col('Timestamp').str.strptime(pl.Datetime,format='%Y/%m/%d %H:%M').dt.epoch('s')).sort(['Timestamp','source'])
 assert np.array_equal(raw['source'].to_numpy(),src) and np.array_equal(raw['Timestamp'].to_numpy(),ts)
 names=one['names'];stats=[]
 for j,name in enumerate(names):
  col=np.asarray(e[:A,j]);stats.append({'name':name,'training_rows':A,'nonzero_training':int(np.count_nonzero(col)),'min_training':float(col.min()),'max_training':float(col.max()),'mean_training':float(col.mean())})
 assert np.all(np.isfinite(e));assert np.all((e[:,:4]>=0)&(e[:,:4]<=1));assert np.all((e[:,6:10]>=0)&(e[:,6:10]<=24));assert np.all((e[:,10:12]>=0)&(e[:,10:12]<=5));assert np.all((e[:,12]>=0)&(e[:,12]<=1));assert np.all(np.abs(e[:,13:])<=1)
 av=np.load(W/'A_corrected_context_validation.npy');old=np.load(OLD/'predictions/lgb_original_validation.npy');delta=float(np.max(np.abs(av-old)))
 write('feature_integrity_evidence.json',{'rows':N,'timestamp_groups':one['base_summary']['timestamp_groups'],'extension_columns':15,'deterministic_full_replay_hash':one['features_sha256'],'two_full_replays_byte_identical':True,'full_source_and_timestamp_mapping_independently_verified':True,'base_schema_unchanged':sha(R/'reports/ml/phase3/corrected_feature_schema.json'),'base_train_preprocessing_unchanged':sha(OLD/'preprocessing.json'),'extension_statistics_train_only':stats,'full_finite_and_bounds_checks':True,'control_validation_vs_frozen_max_abs_error':delta,'path_limits':'5hops,16branch,4096work; same-currency only; values can undercount capped paths','loop_memory_bound':'offline full-input load and lifetime account/currency ID maps; not a verified bounded online server'})
 print('INTEGRITY VERIFIED',delta,flush=True)

def perturb():
 lock=json.loads((O/'selection_lock.json').read_text());plan=json.loads((O/'experiment_plan.json').read_text());pre,x,e,y,ts,src,u,v=arrays();names=[r['name'] for r in plan['runs'] if r['extras']];name=min(names,key=lambda n:(-lock['validation_results'][n]['validation100cases']['f1'],-lock['validation_results'][n]['validation']['average_precision'],n));run=next(r for r in plan['runs'] if r['name']==name);model=joblib.load(W/(name+'.joblib'))
 ids=np.arange(A,B,7);base=np.concatenate([np.ascontiguousarray(x[ids][:,run['columns']]),np.asarray(e[ids])],axis=1);yy=np.asarray(y[ids]);fmt=pl.read_parquet(OLD/'features.parquet',columns=['PaymentFormat','PaymentCurrency']);f=fmt['PaymentFormat'].to_numpy()[ids];c=fmt['PaymentCurrency'].to_numpy()[ids];keys=np.array([str(int(t//86400))+'|'+str(ff)+'|'+str(cc) for t,ff,cc in zip(ts[ids],f,c)]);unique=np.unique(keys);baseline=model.predict_proba(base)[:,1];before=float(average_precision_score(yy,baseline));offset=len(run['columns']);groups={'concentration_and_reciprocity':list(range(6)),'velocity_lift':list(range(6,10)),'temporal_motifs':[10,11],'currency_flow':[12,13,14],'all_extensions':list(range(15))};rows=[]
 for group,cols in groups.items():
  for seed in [42,43]:
   rng=np.random.default_rng(seed);permuted=np.arange(len(ids))
   for key in unique:
    rr=np.flatnonzero(keys==key);permuted[rr]=rng.permutation(rr)
   z=base.copy();positions=np.asarray(cols)+offset;z[:,positions]=base[permuted[:,None],positions[None,:]];pp=model.predict_proba(z)[:,1];ap=float(average_precision_score(yy,pp));rows.append({'group':group,'seed':seed,'sample_rows':len(ids),'positives':int(yy.sum()),'baseline_sample_ap':before,'permuted_sample_ap':ap,'ap_drop':before-ap})
 write('validation_ablation.json',{'method':name,'sample_rule':'every7th validation event,independent of labels','strata':'UTCday × format × paymentcurrency','labels_used_for_grouping':False,'results':rows,'limitations':'conditional permutation model-dependence diagnostic; histories can be incoherent; not a causal effect, independent pattern holdout, or feature-selection input; no threshold changed'})
 print('ABLATIONS COMPLETE',flush=True)

def inference():
 lock=json.loads((O/'selection_lock.json').read_text());name=lock['selected_candidate'];cfg=lock['validation_results'][name]
 if name.startswith('D_'):name=cfg['base']
 plan=json.loads((O/'experiment_plan.json').read_text());run=next(r for r in plan['runs'] if r['name']==name);pre,x,e,y,ts,src,u,v=arrays();model=joblib.load(W/(name+'.joblib'));ids=np.linspace(A,B-1,256,dtype=int);xx=np.ascontiguousarray(x[ids][:,run['columns']]);xx=np.concatenate([xx,e[ids]],axis=1) if run['extras'] else xx
 p=model.predict_proba(xx)[:,1];fixture=[{'features':row.astype(float).tolist(),'python_probability':float(score)} for row,score in zip(xx,p)];(W/'encoded_parity_fixture.json').write_text(json.dumps(fixture));lat=[]
 for i in range(100):model.predict_proba(xx[i%len(xx):i%len(xx)+1])
 for i in range(1000):
  row=xx[i%len(xx):i%len(xx)+1];start=time.perf_counter_ns();model.predict_proba(row);lat.append((time.perf_counter_ns()-start)/1e6)
 repeat=model.predict_proba(xx)[:,1];assert np.array_equal(p,repeat)
 write('python_inference.json',{'method':name,'samples':1000,'warmup':100,'p50_ms':float(np.percentile(lat,50)),'p95_ms':float(np.percentile(lat,95)),'p99_ms':float(np.percentile(lat,99)),'max_prediction_repeat_difference':float(np.max(np.abs(p-repeat))),'feature_count':xx.shape[1],'peak_process_rss_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'scope':'cached preprocessed256-row inputs; model loading/Python imports reflected in processRSS; feature generation,preprocessing and integrated stack excluded','schema_path':str((O/f'results/{name}.schema.json').relative_to(R)),'schema_sha256':sha(O/f'results/{name}.schema.json'),'model_path':str((W/(name+'.model.txt')).relative_to(R))})
 print('INFERENCE',name,flush=True)

if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('mode',choices=['integrity','perturb','inference']);args=p.parse_args();globals()[args.mode]()
