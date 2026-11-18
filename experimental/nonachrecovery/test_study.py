import unittest
import numpy as np
from study import allocate,history
class Tests(unittest.TestCase):
 def test_same_timestamp_history_isolation(self):
  age=history(np.array([1,1,2]),np.array([1,2,2]),np.array([2,3,4]));self.assertEqual(age.tolist(),[-1,-1,1])
 def test_future_event_does_not_change_past(self):
  t=np.array([1,2,3]);u=np.array([1,2,3]);v=np.array([2,3,1]);self.assertEqual(history(t,u,v)[:2].tolist(),history(t[:2],u[:2],v[:2]).tolist())
 def test_no_slot_transfer(self):
  chosen,_=allocate(np.ones(200,bool),np.ones(200,int),np.ones(200,int),90,10);self.assertEqual(chosen.sum(),10)
 def test_daily_limit_and_reset(self):
  t=np.repeat([1,86401],300);f=np.tile(np.r_[np.zeros(150,int),np.ones(150,int)],2);a,used=allocate(np.ones(600,bool),t,f,75,25);self.assertEqual(a.sum(),200);self.assertTrue(all(v<=75 for v in used.values()))
 def test_arrival_order_no_retroactive_ranking(self):
  a,_=allocate(np.ones(30,bool),np.arange(30),np.ones(30,int),90,10);self.assertEqual(np.flatnonzero(a).tolist(),list(range(10)))
 def test_bad_budget_and_order_rejected(self):
  with self.assertRaises(ValueError):allocate(np.ones(2,bool),np.array([2,1]),np.zeros(2,int),90,10)
  with self.assertRaises(ValueError):allocate(np.ones(2,bool),np.array([1,2]),np.zeros(2,int),100,10)
 def test_deterministic_and_labels_absent(self):
  import inspect
  self.assertNotIn('label',str(inspect.signature(allocate)));args=(np.ones(30,bool),np.arange(30),np.ones(30,int),90,10);self.assertEqual(allocate(*args)[0].tolist(),allocate(*args)[0].tolist())
 def test_append_future_candidates_preserves_previous_admission(self):
  e=np.ones(50,bool);t=np.arange(50);f=np.tile([0,1],25);self.assertEqual(allocate(e,t,f,90,10)[0][:30].tolist(),allocate(e[:30],t[:30],f[:30],90,10)[0].tolist())
 def test_inbound_boundary_and_missing_history(self):
  self.assertEqual(history(np.array([0,86400,86401]),np.array([1,2,2]),np.array([2,3,4])).tolist(),[-1,86400,86401])
 def test_unaligned_data_rejected(self):
  with self.assertRaises(ValueError):allocate(np.ones(3,bool),np.arange(2),np.zeros(2,int),90,10)
  with self.assertRaises(ValueError):history(np.array([2,1]),np.array([1,2]),np.array([2,3]))
if __name__=='__main__':unittest.main()
