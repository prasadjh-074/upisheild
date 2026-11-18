"""Read-only frozen-model inference and schema audit; no fit/export/promotion."""
import os
os.environ.setdefault('OPENBLAS_NUM_THREADS','2');os.environ.setdefault('OMP_NUM_THREADS','4')
from pathlib import Path
import json,hashlib
import numpy as np,joblib
ROOT=Path.cwd();O=ROOT/'reports/final_completion/phase2';W=ROOT/'reports/ml/phase4/work'
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(4194304),b''):h.update(b)
 return h.hexdigest()
frozen=json.loads((ROOT/'reports/ml/phase5/frozen_model_manifest.json').read_text());pre=json.loads((W/'preprocessing.json').read_text());assert sha(ROOT/frozen['model_path'])==frozen['model_sha256'];assert sha(ROOT/frozen['preprocessing_path'])==frozen['preprocessing_sha256'];model=joblib.load(ROOT/frozen['model_path']);x=np.memmap(W/'features.f32',np.float32,'r',shape=tuple(pre['shape']));cached=np.load(W/'predictions/lgb_original_historical_test.npy',mmap_mode='r');indices=np.linspace(0,len(cached)-1,200,dtype=int);actual=model.predict_proba(np.ascontiguousarray(x[4062781+indices]))[:,1];err=float(np.max(np.abs(actual-cached[indices])));assert err<=1e-12
models={}
for directory in ['.','event_time','event_time_v3']:
 path=ROOT/directory/'lgbm_model.txt';threshold=ROOT/directory/'lgbm_threshold.txt'
 if path.exists():
  with path.open() as f:header=[next(f).strip() for _ in range(10)]
  models[directory]={'model_sha256':sha(path),'threshold_sha256':sha(threshold),'threshold_text':threshold.read_text().strip(),'header_first10':header}
result={'frozen_experimental_model_sha256':frozen['model_sha256'],'frozen_threshold':frozen['threshold'],'raw_features':83,'encoded_features':pre['shape'][1],'Go_live_input_features':12,'schema_compatible_with_current_Go_scorer':False,'frozen_prediction_reproduction_rows':200,'maximum_absolute_error':err,'tolerance':1e-12,'training_or_export_performed':False,'production_models':models,'feature_order_and_semantics':'count guard is necessary but does not certify ordering/window/timing/currency compatibility','released_model_modified':False,'new_model_promotion':False}
(O/'ml_audit_evidence.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
