"""Pinned author-release acquisition only. Does not install or run publisher code."""
from pathlib import Path
import subprocess,json,hashlib,time,re,datetime
R=Path(__file__).resolve().parents[2]
O=R/'reports/ml/transxion_eda_20261116'

def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
def get(url):
 return subprocess.check_output(['curl','--fail','--location','--retry','2','--connect-timeout','20','--max-time','60','-sS',url])
def dump(p,x):p.write_text(json.dumps(x,indent=2)+'\n')
def main():
 raw=O/'raw';raw.mkdir(exist_ok=True);(O/'work').mkdir(exist_ok=True)
 manifest=O/'download_manifest.json'
 if manifest.exists():
  previous=json.loads(manifest.read_text())
  for item in previous['files']:
   if sha(raw/item['file'])!=item['sha256']:raise RuntimeError('Existing pinned download changed')
  print('EXISTING PINNED DOWNLOAD VERIFIED',previous['commit'],flush=True);return
 before=O/'protected_hashes_before.json'
 if not before.exists():
  prior=json.loads((R/'reports/final_completion/ml_precision_research/protected_hashes_before.json').read_text())
  tracked=subprocess.check_output(['git','ls-files'],cwd=R,text=True).splitlines();paths=set(prior)|set(tracked)
  dump(before,{p:sha(R/p) for p in sorted(paths) if (R/p).is_file()})
 print('PROTECTED BASELINE RECORDED',flush=True)
 api=json.loads(get('https://api.github.com/repos/chaos-max/TransXion/commits/main'));rev=api['sha'];base='https://raw.githubusercontent.com/chaos-max/TransXion/'+rev+'/'
 docs={}
 for remote,local in [('README.md','README.upstream.md'),('txsim/LICENSE','txsim.LICENSE'),('aml-terraformer/LICENSE','aml-terraformer.LICENSE')]:
  (raw/local).write_bytes(get(base+remote));docs[remote]={'sha256':sha(raw/local),'path':str((raw/local).relative_to(R))}
 tree=json.loads(get('https://api.github.com/repos/chaos-max/TransXion/git/trees/'+rev+'?recursive=1'));dump(raw/'repository_tree.json',tree)
 license_paths=[t['path'] for t in tree['tree'] if 'licen' in t['path'].lower()]
 ptr=get(base+'data/tx.csv').decode();(raw/'tx.csv.lfs-pointer').write_text(ptr)
 oid=re.search(r'oid sha256:([0-9a-f]{64})',ptr).group(1);size=int(re.search(r'size (\d+)',ptr).group(1))
 protocol={'created_before_csv_download':True,'recorded_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'dataset':'TransXion','pinned_commit':rev,'purpose':'Full-label exploratory data analysis only; no model training, scoring, tuning or production edits','exposure_status':'Full downloaded ledger becomes development evidence; not an untouched external holdout','label_source':'Publisher-provided simulation labels only; no AI/reviewer outcomes added','ordering':'Retain raw source order; analytical views sort timestamp then original row; equal-time prior histories derived before group ingestion','currency_policy':'No pooled native-amount totals or invented FX; by-side currency summaries','EDA_scope':['schema/missing/duplicates/labels','class/format/currency/time','amount distributions','causal account activity/recency/repeated pairs','entity profiles and potential shortcuts','IBM row-overlap and contract compatibility'],'benchmark_claim':'Publisher counts are hypotheses to reconcile, not assumed file facts'}
 dump(O/'analysis_protocol.json',protocol)
 downloaded=[]
 for remote,expected_sha,expected_size in [('data/tx.csv',oid,size),('data/person.csv',None,None),('data/merchant.csv',None,None)]:
  p=raw/Path(remote).name;url=('https://media.githubusercontent.com/media/chaos-max/TransXion/'+rev+'/'+remote) if expected_sha else base+remote
  if not p.exists():
   part=p.with_suffix(p.suffix+'.part');started=time.monotonic();subprocess.run(['curl','--fail','--location','--retry','2','--connect-timeout','20','--max-time','900','-sS','--output',str(part),url],check=True);part.rename(p);seconds=time.monotonic()-started
  else:seconds=None
  actual=sha(p)
  if expected_sha and actual!=expected_sha:raise RuntimeError('LFS SHA mismatch')
  if expected_size and p.stat().st_size!=expected_size:raise RuntimeError('LFS size mismatch')
  downloaded.append({'file':p.name,'url':url,'sha256':actual,'bytes':p.stat().st_size,'expected_lfs_sha256':expected_sha,'expected_lfs_bytes':expected_size,'lfs_integrity_verified':bool(expected_sha),'download_seconds':seconds})
  print('DOWNLOADED',p.name,p.stat().st_size,actual,flush=True)
 dump(O/'download_manifest.json',{'dataset':'TransXion','publisher_repository':'https://github.com/chaos-max/TransXion','commit':rev,'commit_date':api['commit']['committer']['date'],'retrieved_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'license_paths_in_repository':license_paths,'software_license':'MIT in two component directories; root README directs to these','data_license_scope':'No separate data/ license found; repository distribution suggests intended research access, but CSV-specific reuse/redistribution terms not explicitly verified. Local academic EDA only; no dataset redistribution or commercial-use claim.','publisher_code_executed':False,'files':downloaded,'documentation':docs,'raw_files_unchanged_after_download':True})
if __name__=='__main__':main()
