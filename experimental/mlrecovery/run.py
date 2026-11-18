"""Bounded sequential workers; never edits or deploys the existing release."""
from common import *
import subprocess

def main():
 plan=read('experiment_plan.json');stage=[];env=os.environ.copy();env['PYTHONDONTWRITEBYTECODE']='1';env['OMP_NUM_THREADS']='4';env['OPENBLAS_NUM_THREADS']='2';env['POLARS_MAX_THREADS']='4'
 first=O/'results/lgb_budget1800.json';deadline=time.monotonic()+1800
 while not first.exists():
  if time.monotonic()>deadline:raise RuntimeError('Initial budget worker did not finish; no test scoring')
  time.sleep(2)
 def runone(command,log,timeout=1200):
  with (W/log).open('w') as f:
   try:p=subprocess.run(command,cwd=R,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=timeout);return p.returncode
   except subprocess.TimeoutExpired:return 'timeout'
 for run in plan['runs']:
  name=run['name'];path=O/f'results/{name}.json';python=str(W/'cat_runtime/bin/python') if run['family']=='cat' else sys.executable
  if path.exists():stage.append({'name':name,'stage':'train','exit_code':0,'completed_before_runner':True});continue
  if run['family']=='cat' and not (W/'cat_runtime/bin/python').exists():stage.append({'name':name,'stage':'train','exit_code':'runtime_unavailable'});continue
  print('TRAIN',name,flush=True);rc=runone([python,str(R/'experimental/mlrecovery/worker.py'),name],name+'.log');stage.append({'name':name,'stage':'train','exit_code':rc});write('execution_stages.json',stage);print('FINISHED',name,rc,flush=True)
  # Failures are explicitly retained. No failed candidate is silently presented as tested.
 rc=runone([sys.executable,str(R/'experimental/mlrecovery/selection_lock.py')],'selection.log');stage.append({'stage':'lock','exit_code':rc});write('execution_stages.json',stage)
 if rc:raise RuntimeError('Selection failed; no historical scoring')
 lock=read('selection_lock.json');families={r['name']:r['family'] for r in plan['runs']}
 for name in lock['methods_to_score']:
  python=str(W/'cat_runtime/bin/python') if families[name]=='cat' else sys.executable;rc=runone([python,str(R/'experimental/mlrecovery/worker.py'),name,'--test'],name+'_historical.log',600);stage.append({'name':name,'stage':'historical','exit_code':rc});write('execution_stages.json',stage)
  if rc:raise RuntimeError('Historical diagnostic failed: '+name)
  print('DIAGNOSTIC',name,flush=True)
 print('ALL FITS AND LOCKED DIAGNOSTICS COMPLETE',flush=True)
if __name__=='__main__':main()
