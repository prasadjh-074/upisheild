import unittest,inspect
import numpy as np
from common import threshold_table,metric,select_cases,category_order
class ThresholdTests(unittest.TestCase):
 def test_category_codes_follow_declared_order_not_dictionary_order(self):
  contract={'names':['format','payment_currency','receiving_currency'],'vocabulary':{'payment_currency':['USD','INR'],'receiving_currency':['USD','INR'],'format':['ACH','Cash']}}
  self.assertEqual(category_order(contract),['format','payment_currency','receiving_currency'])
 def test_invalid_category_contract_rejected(self):
  with self.assertRaises(ValueError):category_order({'names':['format','format'],'vocabulary':{'format':['ACH'],'currency':['USD']}})
 def test_tied_scores_are_never_split(self):
  y=np.r_[np.ones(30,dtype=int),np.zeros(70,dtype=int)];p=np.r_[np.full(40,.9),np.full(60,.1)];t=threshold_table(y,p,minimum=50);self.assertEqual(t['f1']['alerts'],100);self.assertEqual(t['f1']['tp'],30)
 def test_no_precision_target_has_no_fake_threshold(self):
  y=np.r_[np.ones(5,dtype=int),np.zeros(95,dtype=int)];p=np.linspace(1,0,100);t=threshold_table(y,p);self.assertEqual(t['precision0.9']['status'],'no_supported_threshold');self.assertIsNone(t['precision0.9']['threshold'])
 def test_counts_match_selected_threshold(self):
  rng=np.random.default_rng(42);y=rng.integers(0,2,1000);p=np.round(rng.random(1000),2);t=threshold_table(y,p)
  for r in t.values():
   if r['threshold'] is not None:
    m=metric(y,p,r['threshold']);self.assertEqual(m['alerts'],r['alerts']);self.assertEqual(m['tp'],r['tp'])
 def test_high_precision_with_low_count_fails_support(self):
  y=np.r_[np.ones(10,dtype=int),np.zeros(100,dtype=int)];p=np.r_[np.ones(10),np.zeros(100)];r=threshold_table(y,p)['wilson90'];self.assertIsNone(r['threshold'])
 def test_precision_undefined_with_no_alerts(self):
  m=metric(np.array([0,1]),np.array([.1,.2]),.9);self.assertIsNone(m['precision']);self.assertEqual(m['recall'],0)
 def test_queue_excludes_labels_from_admission(self):
  self.assertNotIn('label',str(inspect.signature(select_cases)));p=np.array([.9,.9,.9]);ts=np.array([1,2,3]);src=np.arange(3);u=np.array([1,3,5]);v=np.array([2,4,6]);ids,w=select_cases(p,ts,src,u,v,.5,1);np.testing.assert_array_equal(ids,[0]);self.assertEqual(w['new_case_admission_slots'],1)
 def test_deleted_data_stays_absent(self):
  from common import R
  for n in ['tx.csv','person.csv','merchant.csv']:self.assertFalse((R/'reports/ml/transxion_eda_20261116/raw'/n).exists())
if __name__=='__main__':unittest.main(verbosity=2)
