import unittest,importlib.util,json
from pathlib import Path
import numpy as np
P=Path(__file__).with_name('study.py');s=importlib.util.spec_from_file_location('phase6',P);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)

class StudyTests(unittest.TestCase):
 def test_no_format_columns(self):
  pre=json.loads((m.OLD/'preprocessing.json').read_text());groups=m.feature_groups(pre)
  self.assertEqual(len(groups['A_frozen']),148)
  self.assertTrue(all(pre['matrix_source_features'][i]!='PaymentFormat' for i in groups['B_no_format']))
 def test_behaviour_excludes_all_base_inputs(self):
  pre=json.loads((m.OLD/'preprocessing.json').read_text());groups=m.feature_groups(pre)
  self.assertFalse(set(groups['C_behaviour_graph'])&set(pre['feature_groups']['basic']))
  self.assertEqual(len(groups['C_behaviour_graph']),64)
 def test_weighting_preserves_mass_and_negatives(self):
  y=np.array([1,1,1,1,1,0,0]);f=np.array(['ACH','ACH','ACH','ACH','Cash','Wire','ACH']);w,info=m.positive_format_weights(y,f)
  self.assertAlmostEqual(w[y==1].sum(),5)
  np.testing.assert_array_equal(w[y==0],1)
  self.assertGreater(w[4],w[0]);self.assertNotIn('Wire',info['positive_multiplier'])
 def test_queue_uses_arrival_not_future_score(self):
  idx=m.p5.causal_queue(np.array([.5,.99,.8]),np.array([0,1,2]),.4,1)
  np.testing.assert_array_equal(idx,[0])
 def test_queue_daily_global_cap_and_router_threshold(self):
  p=np.array([.3,.8,.9,.2]);t=np.array([0,0,86400,86400]);c=np.array([.2,.9,.8,.1])
  np.testing.assert_array_equal(m.p5.causal_queue(p,t,c,1),[0,2])
 def test_queue_rejects_reordering(self):
  with self.assertRaises(ValueError):m.p5.causal_queue(np.array([.5,.7]),np.array([2,1]),.4,2)
 def test_queue_no_label_argument(self):
  import inspect
  self.assertNotIn('labels',inspect.signature(m.p5.causal_queue).parameters)
 def test_permutation_strata_deterministic(self):
  key=np.array([1,1,2,2,2]);a=m.p5.permutation(key,42);b=m.p5.permutation(key,42)
  np.testing.assert_array_equal(a,b);np.testing.assert_array_equal(key[a],key)
 def test_zero_alert_precision_interval_unavailable(self):
  d=m.measure(np.array([0,1]),np.array([.01,.1]),.9)
  self.assertFalse(d['precision_defined']);self.assertEqual(d['precision_wilson_95'],[None,None]);self.assertEqual(d['fn'],1)
 def test_frozen_threshold_and_support_policy(self):
  plan=json.loads((m.OUT/'experiment_plan.json').read_text())
  self.assertEqual(plan['frozen_threshold'],.09536953007773108)
  self.assertEqual(plan['E_eligible_formats'],['ACH','Cheque','Credit Card'])
  self.assertEqual(plan['capacities'],[25,50,100,200])

class CompletedEvidenceTests(unittest.TestCase):
 def test_feature_masks_exclude_forbidden_metadata(self):
  pre=json.loads((m.OLD/'preprocessing.json').read_text());forbidden={'Is_Laundering','FromID','ToID','Timestamp','SourceRowPosition','EventTimePosition','Split','EvaluationSegment'}
  self.assertFalse(set(pre['matrix_source_features'])&forbidden)
 def test_all_comparisons_preserve_evaluation_population(self):
  methods=json.loads((m.OUT/'model_comparison.json').read_text())['methods']
  for name,pops in methods.items():
   for split,rows,positives in [('validation',m.B-m.A,1083),('historical_test',m.N-m.B,1797)]:
    d=pops[split]['overall'];self.assertEqual(d['rows'],rows);self.assertEqual(d['positives'],positives)
    ach=pops[split]['by_format']['ACH'];non=pops[split]['by_format']['non-ACH']
    for key in ['rows','positives','alerts','tp','fp','fn','tn']:self.assertEqual(d[key],ach[key]+non[key])
 def test_queue_budget_and_format_accounting(self):
  for row in json.loads((m.OUT/'review_capacity_analysis.json').read_text())['rows']:
   self.assertTrue(all(d['alerts']<=row['capacity'] for d in row['daily']))
   self.assertEqual(sum(d['alerts'] for d in row['daily']),row['overall']['alerts'])
   self.assertEqual(row['by_format']['ACH']['alerts']+row['by_format']['non-ACH']['alerts'],row['overall']['alerts'])
 def test_evaluated_models_keep_validation_lock(self):
  lock=json.loads((m.OUT/'evaluation_lock.json').read_text())['models']
  for name,r in lock.items():
   actual=json.loads((m.OUT/'results'/(name+'.json')).read_text())
   self.assertEqual(actual['threshold'],r['threshold']);self.assertEqual(actual['model_sha256'],r['model_sha256']);self.assertTrue(actual['historical_test_scored'])

if __name__=='__main__':unittest.main()
