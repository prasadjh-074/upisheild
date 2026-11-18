import unittest,importlib.util
from pathlib import Path
import numpy as np
s=importlib.util.spec_from_file_location('study',Path(__file__).with_name('study.py'));m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class Tests(unittest.TestCase):
 def test_packed_layout(self):self.assertEqual(m.DT.itemsize,118)
 def test_predicate_label_independence(self):
  p=np.zeros(3,m.DT);p['InAmount']=10000;p['OutAmount']=9000;p['FanIn6']=3;c=m.configs()[7];a=m.featuremask(p,c);p['Label']=1;np.testing.assert_array_equal(a,m.featuremask(p,c))
 def test_cooldown_boundary_currency_and_rejection(self):
  p=np.zeros(4,m.DT);p['Account']=1;p['Timestamp']=[100,101,200,3700];p['Currency']=[0,0,1,0]
  np.testing.assert_array_equal(m.cooldown(p,np.arange(4),3600),[0,2,3])
 def test_grid_contains_recall_tradeoffs(self):
  kinds={c['kind'] for c in m.configs()};self.assertTrue({'single_signal','all_three','pass_fan','rapid_flow','velocity','motifs'}.issubset(kinds))
 def test_test_excluded_from_selection_plan(self):
  import json
  d=json.loads((m.OUT/'experiment_plan.json').read_text());self.assertEqual(d['tuning_boundaries']['validation'],[m.A,m.B]);self.assertTrue(d['no_test_selection'])
if __name__=='__main__':unittest.main()
