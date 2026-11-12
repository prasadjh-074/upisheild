import unittest
import numpy as np
from queues import select_cases
class CaseQueueTests(unittest.TestCase):
 def runq(self,scores,ts,send,recv,cap=1):return select_cases(np.asarray(scores),np.asarray(ts),np.arange(len(ts)),np.asarray(send),np.asarray(recv),.5,cap)
 def test_dedup_and_capacity(self):
  ids,d=self.runq([1]*4,[1,2,3,4],[1,2,7,8],[2,3,8,9]);self.assertEqual(ids.tolist(),[0,1]);self.assertEqual(d['new_case_admission_slots'],1)
 def test_bridge_does_not_retroactively_credit_rejected_rows(self):
  ids,d=self.runq([1]*3,[1,2,3],[1,7,2],[2,8,7]);self.assertEqual(ids.tolist(),[0,2])
 def test_same_day_deterministic_and_future_independent(self):
  a,_=self.runq([1,1],[1,1],[1,3],[2,4]);b,_=self.runq([1,1,1],[1,1,2],[1,3,2],[2,4,3]);self.assertEqual(a.tolist(),[0]);self.assertEqual(b[b<2].tolist(),a.tolist())
 def test_daily_reset_and_repeat_workload(self):
  ids,d=self.runq([1,1],[1,86401],[1,1],[2,3]);self.assertEqual(ids.tolist(),[0,1]);self.assertEqual(d['days_with_candidates'][1]['repeat_account_new_cases'],1)
 def test_merges_do_not_refund_capacity(self):
  ids,d=self.runq([1]*4,[1,2,3,4],[1,3,2,9],[2,4,3,10],2);self.assertEqual(ids.tolist(),[0,1,2]);self.assertEqual(d['new_case_admission_slots'],2)
 def test_label_free_signature_and_oversize_warning(self):
  import inspect
  self.assertNotIn('label',str(inspect.signature(select_cases)))
  ids,d=self.runq([1]*101,np.arange(101),[1]*101,list(range(2,103)));self.assertTrue(d['unreviewable_case_warning'])

class ValidationLockTests(unittest.TestCase):
 def test_minimum_validation_support(self):
  from study import threshold,metrics
  p=np.arange(100,dtype=float)/100;y=np.r_[np.zeros(80,dtype=int),np.ones(20,dtype=int)]
  cut=threshold(y,p);m=metrics(y,p,cut);self.assertEqual(m['alerts'],50);self.assertEqual(m['tp'],20)
 def test_historical_metrics_cannot_change_model_ranking(self):
  from evaluate import chosen_rank
  a={'validation100cases':{'f1':.5,'fp':2},'validation':{'average_precision':.4},'historical':{'f1':1}}
  before=chosen_rank('A',a);a['historical']={'f1':0};self.assertEqual(before,chosen_rank('A',a))

if __name__=='__main__':unittest.main(verbosity=2)
