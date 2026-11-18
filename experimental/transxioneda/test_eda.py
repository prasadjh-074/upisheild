"""Focused causal-history checks; no datasets/models/review pilot required."""
import unittest,inspect
import numpy as np
from analyze import prior_features,FEATURES
class PriorStateTests(unittest.TestCase):
 def runrows(self,rows):
  ar=np.asarray(rows,float);return prior_features(ar[:,0].astype(np.int64),ar[:,1].astype(np.int32),ar[:,2].astype(np.int32),ar[:,3].astype(np.int16),ar[:,4].astype(np.int16),ar[:,5],ar[:,6],6)
 def test_same_timestamp_isolation(self):
  x=self.runrows([[0,0,1,0,0,10,10],[0,1,2,0,0,5,5],[1,1,3,0,0,2,2]])
  self.assertEqual(x[1,4],0);self.assertEqual(x[1,16],0);self.assertEqual(x[2,4],1);self.assertEqual(x[2,16],10)
 def test_expiration_and_inclusive_boundary(self):
  x=self.runrows([[0,0,1,0,0,10,10],[3600,1,2,0,0,2,2],[86400,1,2,0,0,3,3],[86401,1,2,0,0,4,4]])
  self.assertEqual(x[1,0],1);self.assertEqual(x[2,4],1);self.assertEqual(x[3,4],0);self.assertEqual(x[3,16],0)
 def test_currency_separation_and_fx_sides(self):
  x=self.runrows([[0,0,1,0,1,100,70],[1,1,2,0,0,10,10],[2,1,2,1,1,10,10]])
  self.assertEqual(x[1,16],0);self.assertEqual(x[2,16],70)
 def test_future_events_do_not_change_past(self):
  first=[[0,0,1,0,0,10,10],[1,1,2,0,0,5,5]];a=self.runrows(first);b=self.runrows(first+[[2,2,3,0,0,1000,1000]]);np.testing.assert_array_equal(a,b[:2])
 def test_unique_peers_and_repeated_pair_expire(self):
  x=self.runrows([[0,0,1,0,0,10,10],[1,0,1,0,0,20,20],[2,0,2,0,0,5,5],[3,0,1,0,0,1,1],[86402,0,1,0,0,1,1]])
  self.assertEqual(x[3,9],2);self.assertEqual(x[3,14],2);self.assertEqual(x[4,14],1)
 def test_order_and_alignment_fail_closed(self):
  with self.assertRaises(ValueError):self.runrows([[2,0,1,0,0,1,1],[1,0,1,0,0,1,1]])
 def test_reproducible_and_no_label_argument(self):
  rows=[[0,0,1,0,0,10,10],[10,1,2,0,0,5,5]];np.testing.assert_array_equal(self.runrows(rows),self.runrows(rows));self.assertNotIn('label',str(inspect.signature(prior_features)))
 def test_schema_and_missing_history(self):
  x=self.runrows([[0,0,1,0,0,1,1]]);self.assertEqual(x.shape[1],len(FEATURES));self.assertEqual(x[0,12],-1);self.assertEqual(x[0,15],-1);self.assertEqual(x[0,20],0)
if __name__=='__main__':unittest.main(verbosity=2)
