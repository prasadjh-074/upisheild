"""Sequential post-fit stages. No tuning or fitting here."""
from pathlib import Path
import json,subprocess,sys,time,os
R=Path(__file__).resolve().parents[2];O=R/'reports/final_completion/ml_precision_research';W=O/'work';names=['A_corrected_context','B_behavior_only','C_motif_regularized','C_motif_weight3'];started=time.monotonic()
while True:
 try:
  done=[json.loads((O/f'results/{n}.json').read_text()) for n in names]
  if len(done)==4:break
 except (FileNotFoundError,json.JSONDecodeError):pass
 if time.monotonic()-started>900:raise RuntimeError('waiting for fits timed out; no selection/evaluation attempted')
 time.sleep(5)
env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',GOCACHE='/tmp/upisheild-go-cache');stages=[]
def run(name,args):
 with (W/(name+'.txt')).open('w') as log:r=subprocess.run(args,cwd=R,env=env,stdout=log,stderr=subprocess.STDOUT)
 stages.append({'stage':name,'exit_code':r.returncode});(O/'pipeline_stages.json').write_text(json.dumps(stages,indent=2)+'\n')
 if r.returncode:raise RuntimeError('stage failed: '+name)
run('lock',[sys.executable,'experimental/mlprecision/evaluate.py','lock'])
run('evaluate',[sys.executable,'experimental/mlprecision/evaluate.py','evaluate'])
run('permutation',[sys.executable,'experimental/mlprecision/analyze.py','perturb'])
run('python_inference',[sys.executable,'experimental/mlprecision/analyze.py','inference'])
run('build_go_inference',['go','build','-o',str(W/'predict'),'./experimental/mlprecision/predictcmd'])
d=json.loads((O/'python_inference.json').read_text());run('go_inference',['/usr/bin/time','-l','-o',str(O/'go_inference_native_resources.txt'),str(W/'predict'),'-model',d['model_path'],'-schema',d['schema_path'],'-schema-sha',d['schema_sha256'],'-fixture',str(W/'encoded_parity_fixture.json')])
(O/'go_inference.json').write_text((W/'go_inference.txt').read_text());print('ALL POST-FIT STAGES COMPLETE',flush=True)
