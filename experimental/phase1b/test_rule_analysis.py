import unittest
import numpy as np
import study as s
import analyze as a
class CausalAnalysisTests(unittest.TestCase):
 def fixture(self):
  p=np.zeros(3,s.DT);p['Timestamp']=[100,101,102];p['Event']=[0,1,2];p['From']=[1,3,2];p['To']=[2,4,3];return p
 def test_quota_first_arrival_and_no_split_reset(self):
  p=self.fixture();ids=a.causal_queue(p,np.arange(3),1,'streaming');np.testing.assert_array_equal(ids,[0]);self.assertEqual(sum(p['Event'][ids]>=1),0)
 def test_batch_budget_uses_availability_day(self):
  p=self.fixture();p['Timestamp']=[0,86399,86400];np.testing.assert_array_equal(a.causal_queue(p,np.arange(3),1,'daily_batch'),[0,2])
 def test_weekly_close_strict_boundary(self):
  monday=4*86400;self.assertEqual(a.availability(monday,'weekly_batch'),monday+7*86400);self.assertEqual(a.availability(monday-1,'weekly_batch'),monday)
 def test_later_case_merge_is_descriptive_and_label_blind(self):
  p=self.fixture();roots,created=a.cases(p,np.arange(3),'streaming');self.assertEqual(created.sum(),2);self.assertEqual(len(set(roots)),1);p['Label']=1;r,c=a.cases(p,np.arange(3),'streaming');np.testing.assert_array_equal(r,roots);np.testing.assert_array_equal(c,created)
 def test_case_precision_is_not_fabricated(self):
  p=self.fixture();roots,created=a.cases(p,np.arange(3),'streaming');m=a.case_metrics(p,np.arange(3),roots,created,0,3);self.assertIsNone(m['adjudicated_case_precision']);self.assertEqual(m['largest_group_candidate_records'],3)
if __name__=='__main__':unittest.main()
