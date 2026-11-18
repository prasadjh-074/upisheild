"""Resume the first fit, finish the bounded experiment, lock before new history scoring."""
from study import *
import subprocess

def invoke(args,log,timeout=900):
 with (W/log).open('w') as f:
  result=subprocess.run([sys.executable,'-u',*args],cwd=R,stdout=f,stderr=subprocess.STDOUT,timeout=timeout)
 if result.returncode:raise RuntimeError('Failed stage '+log+'; inspect its log')

def main():
 deadline=time.monotonic()+900
 while not (O/'fits/A_nonACH.json').exists():
  if time.monotonic()>deadline:raise RuntimeError('First fit did not finish')
  time.sleep(2)
 invoke(['experimental/nonachrecovery/fit.py','B_nonACH_weight3'],'B_nonACH_weight3.log')
 if (O/'targeted_threshold_lock.json').exists():raise RuntimeError('Threshold lock already exists')
 thresholds={name:read('fits/'+name+'.json')['thresholds'] for name in ['A_nonACH','B_nonACH_weight3']}
 save('targeted_threshold_lock.json',{'created_unix':time.time(),'training_plan_sha256':c.sha(O/'training_plan.json'),'validation_only':True,'thresholds':thresholds,'fit_hashes':{n:c.sha(O/'fits'/f'{n}.json') for n in thresholds}})
 invoke(['experimental/nonachrecovery/study.py','evaluate_validation'],'validation_allocation.log')
 print('ALLOCATION LOCKED',read('allocation_lock.json'),flush=True)
 for name in thresholds:invoke(['experimental/nonachrecovery/fit.py',name,'--test'],name+'_historical.log')
 invoke(['experimental/nonachrecovery/study.py','evaluate'],'allocation_evaluation.log')
 print('ALL CONTROLLED FITS AND QUEUES COMPLETE',flush=True)
if __name__=='__main__':main()
