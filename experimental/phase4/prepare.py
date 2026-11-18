"""Generate training-ready Parquet and train-fitted memory maps, without fitting models."""
import os
os.environ.setdefault('POLARS_MAX_THREADS','4')
from pathlib import Path
import json,hashlib,time,resource,platform
from decimal import Decimal
import numpy as np
import polars as pl
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'reports/ml/phase4';WORK=OUT/'work';N=5078345;A=3046861;B=4062781;CHUNK=150000

def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for block in iter(lambda:f.read(4194304),b''):h.update(block)
 return h.hexdigest()
def transform(x,names):
 assert np.isfinite(x[~np.isnan(x)]).all(),'nonfinite numeric source value'
 z=np.nan_to_num(x,nan=0.0,copy=True)
 for j,name in enumerate(names):
  if 'Log' not in name:z[:,j]=np.sign(z[:,j])*np.log1p(np.abs(z[:,j]))
 return z

def main():
 t=time.perf_counter();schema=json.loads((ROOT/'reports/ml/phase3/corrected_feature_schema.json').read_text());features=schema['feature_columns'];meta=schema['excluded_metadata_columns'];assert len(features)==83
 g=json.loads((WORK/'full_csv/manifest.json').read_text());assert g['status']=='complete' and g['emitted_rows']==N and g['sample_every_source_rows']==1 and g['summary']['rows_processed']==N
 assert g['summary']['schema_sha256']==json.loads((ROOT/'reports/ml/phase3/validation_evidence.json').read_text())['schema_sha256']
 csvpath=WORK/'full_csv/features.csv';assert sha(csvpath)==g['feature_sha256']
 assert not (WORK/'features.parquet').exists(),'refusing to overwrite Phase4 Parquet'
 cats=features[:3];nums=features[3:];money=[s for s in nums if 'AmountInCurrency' in s]
 types={s:pl.Float64 for s in nums};types.update({s:pl.String for s in cats+money});types.update({s:pl.Int64 for s in meta});types['Is_Laundering']=pl.Int8
 scan=pl.scan_csv(csvpath,schema_overrides=types,null_values='',infer_schema_length=1000)
 assert scan.collect_schema().names()==meta+features
 frame=scan.with_columns([pl.col(s).cast(pl.Decimal(25,6)) for s in money]).with_columns(pl.when(pl.col('EventTimePosition')<A).then(pl.lit('train')).when(pl.col('EventTimePosition')<B).then(pl.lit('validation')).otherwise(pl.lit('historical_test')).alias('Split'),pl.when(pl.col('Timestamp')<1662854400).then(pl.lit('ordinary')).otherwise(pl.lit('sparse_tail')).alias('EvaluationSegment'))
 tmp=WORK/'features.parquet.partial';frame.sink_parquet(tmp,compression='zstd',row_group_size=100000,maintain_order=True);tmp.rename(WORK/'features.parquet');pq=pl.scan_parquet(WORK/'features.parquet')
 quality=pq.select(pl.len().alias('rows'),pl.col('EventTimePosition').n_unique().alias('unique_events'),pl.col('SourceRowPosition').n_unique().alias('unique_sources'),pl.col('EventTimePosition').min().alias('first'),pl.col('EventTimePosition').max().alias('last'),pl.col('Is_Laundering').sum().alias('positives'),(pl.col('Timestamp').diff()<0).sum().alias('timestamp_inversions'),((pl.col('Timestamp')==pl.col('Timestamp').shift())&(pl.col('SourceRowPosition')<pl.col('SourceRowPosition').shift())).sum().alias('tie_inversions')).collect(engine='streaming').row(0,named=True)
 assert quality=={'rows':N,'unique_events':N,'unique_sources':N,'first':0,'last':N-1,'positives':5177,'timestamp_inversions':0,'tie_inversions':0},quality
 bounds=pq.filter(pl.col('EventTimePosition').is_in([A-1,A,B-1,B])).select('EventTimePosition','Timestamp').collect().to_dicts();assert bounds[0]['Timestamp']<bounds[1]['Timestamp'] and bounds[2]['Timestamp']<bounds[3]['Timestamp']
 populations=pq.group_by('Split','EvaluationSegment').agg(pl.len().alias('rows'),pl.col('Is_Laundering').sum().alias('positives')).collect(engine='streaming').sort('Split','EvaluationSegment').to_dicts()
 import csv
 with (ROOT/'reports/ml/phase3/generated_sample/features.csv').open() as f:sample=list(csv.DictReader(f))
 check=pq.filter(pl.col('EventTimePosition').is_in([int(r['EventTimePosition']) for r in sample])).collect().to_dicts();assert len(check)==526
 for old,new in zip(sample,check):
  for name in meta+features:
   if old[name]=='':assert new[name] is None
   elif name in cats:assert old[name]==new[name]
   elif name in money:assert Decimal(old[name])==new[name]
   else:assert np.isclose(float(old[name]),float(new[name]),rtol=1e-12,atol=1e-12),(name,old[name],new[name])
 # Reclaim only this phase's own intermediate CSV after Parquet/sample verification.
 csvbytes=csvpath.stat().st_size;csvpath.unlink()
 train=pq.slice(0,A);vocab={c:train.select(pl.col(c).unique().sort()).collect()[c].to_list() for c in cats};catmap={c:{v:i for i,v in enumerate(vocab[c])} for c in cats}
 total=np.zeros(len(nums),np.float64);sq=total.copy();missing=np.zeros(len(nums),np.int64)
 for start in range(0,A,CHUNK):
  c=train.slice(start,min(CHUNK,A-start)).select([pl.col(s).cast(pl.Float32) for s in nums]).collect(engine='streaming');x=c.to_numpy(order='c');missing+=np.isnan(x).sum(axis=0);z=transform(x,nums);total+=z.sum(axis=0,dtype=np.float64);sq+=(z.astype(np.float64)**2).sum(axis=0)
 mean=total/A;scale=np.sqrt(np.maximum(sq/A-mean**2,0));scale[scale<1e-8]=1;missidx=np.flatnonzero(missing>0)
 matrix_names=nums+[nums[i]+'__missing' for i in missidx];sources=nums+[nums[i] for i in missidx];offsets={}
 for c in cats:
  offsets[c]=len(matrix_names);matrix_names += [c+'='+v for v in vocab[c]]+[c+'=__UNKNOWN__'];sources += [c]*(len(vocab[c])+1)
 dim=len(matrix_names);X=np.memmap(WORK/'features.f32',dtype=np.float32,mode='w+',shape=(N,dim));arr={s:np.lib.format.open_memmap(WORK/(s+'.npy'),mode='w+',dtype=(np.int8 if s=='Is_Laundering' else np.int64),shape=(N,)) for s in meta}
 unknown={s:{c:0 for c in cats} for s in ['train','validation','historical_test']}
 for start in range(0,N,CHUNK):
  size=min(CHUNK,N-start);c=pq.slice(start,size).select(meta+features+['Split']).collect(engine='streaming');x=c.select([pl.col(s).cast(pl.Float32) for s in nums]).to_numpy(order='c');z=transform(x,nums);block=np.zeros((size,dim),dtype=np.float32);block[:,:len(nums)]=(z-mean)/scale;block[:,len(nums):len(nums)+len(missidx)]=np.isnan(x[:,missidx]);splitcol=c['Split'].to_numpy()
  for cat in cats:
   values=c[cat].to_list();codes=np.array([catmap[cat].get(v,len(vocab[cat])) for v in values],dtype=np.int32);block[np.arange(size),offsets[cat]+codes]=1
   for splitname in unknown:unknown[splitname][cat]+=int(((splitcol==splitname)&(codes==len(vocab[cat]))).sum())
  assert np.isfinite(block).all();X[start:start+size]=block
  for s in meta:arr[s][start:start+size]=c[s].to_numpy()
 X.flush()
 def group(name):
  if name in cats or name.startswith('Log'):return 'basic'
  if 'LogPaidVs' in name or 'AmountInCurrency' in name or 'MeanInCurrency' in name or 'PassRatioInCurrency' in name or 'NoInboundInCurrency' in name or 'RapidForwarding' in name:return 'currency'
  if any(s in name for s in ['Peers','FanIn','FanOut','Pair','OutInCountRatio']):return 'graph'
  return 'temporal'
 groups={name:[i for i,s in enumerate(sources) if group(s) in wanted] for name,wanted in {'basic':{'basic'},'basic_temporal':{'basic','temporal'},'basic_graph':{'basic','graph'},'basic_currency':{'basic','currency'},'all':{'basic','temporal','graph','currency'}}.items()};assert len(groups['all'])==dim
 pre={'fit_range':[0,A],'imputer':'constant zero after missing detection; no distribution fitting outside train','numeric_transform':'sign-preserving log1p except already logged fields','numeric_features':nums,'mean_training':mean.tolist(),'scale_training':scale.tolist(),'missing_indicator_numeric_indices':missidx.tolist(),'categorical_vocabulary_training':vocab,'unknown_category_counts':unknown,'matrix_features':matrix_names,'matrix_source_features':sources,'feature_groups':groups,'shape':[N,dim],'dtype':'float32','source_schema_sha256':g['summary']['schema_sha256']}
 (WORK/'preprocessing.json').write_text(json.dumps(pre,indent=2)+'\n');(OUT/'preprocessing_audit.json').write_text(json.dumps(pre,indent=2)+'\n')
 y=np.load(WORK/'Is_Laundering.npy',mmap_mode='r');rng=np.random.default_rng(42);positive=np.flatnonzero(y[:A]==1);negative=np.flatnonzero(y[:A]==0);sampled=np.sort(np.r_[positive,rng.choice(negative,min(len(negative),100*len(positive)),replace=False)]);np.save(WORK/'train_undersample_100to1.npy',sampled)
 sender=np.load(WORK/'FromID.npy',mmap_mode='r');receiver=np.load(WORK/'ToID.npy',mmap_mode='r');trainaccounts=np.union1d(sender[:A],receiver[:A]);overlap={}
 for name,a,b in [('validation',A,B),('historical_test',B,N)]:
  accounts=np.union1d(sender[a:b],receiver[a:b]);overlap[name]={'distinct_accounts':len(accounts),'accounts_seen_in_train':int(np.isin(accounts,trainaccounts).sum()),'transaction_endpoints_both_seen_in_train_fraction':float((np.isin(sender[a:b],trainaccounts)&np.isin(receiver[a:b],trainaccounts)).mean())}
 for item in populations:item['positive_prevalence']=item['positives']/item['rows']
 result={'status':'complete','generator_manifest':g,'parquet_path':str((WORK/'features.parquet').relative_to(ROOT)),'parquet_sha256':sha(WORK/'features.parquet'),'parquet_bytes':(WORK/'features.parquet').stat().st_size,'temporary_csv_bytes_removed_after_verification':csvbytes,'quality':quality,'populations':populations,'sample_crosscheck_rows':526,'matrix_shape':[N,dim],'matrix_sha256':sha(WORK/'features.f32'),'preprocessing_fit_range':[0,A],'undersample_training_rows':len(sampled),'undersample_positive_rows':len(positive),'account_overlap':overlap,'metadata_excluded':meta+['Split','EvaluationSegment'],'elapsed_seconds':time.perf_counter()-t,'peak_rss_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss if platform.system()=='Darwin' else resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,'preparation_only':True}
 (OUT/'full_feature_generation_manifest.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:result[k] for k in ['status','parquet_bytes','matrix_shape','undersample_training_rows','elapsed_seconds','peak_rss_bytes']},indent=2))
if __name__=='__main__':main()
