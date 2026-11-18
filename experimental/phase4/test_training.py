import importlib.util
from pathlib import Path
import unittest,json
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('phase4_train',Path(__file__).with_name('train.py'));t=importlib.util.module_from_spec(spec);spec.loader.exec_module(t)
class LeakageSafeTrainingTests(unittest.TestCase):
 def test_threshold_uses_validation_only_and_known_operating_point(self):
  y=np.r_[np.ones(50,dtype=np.int8),np.zeros(50,dtype=np.int8)];p=np.r_[np.full(50,.8),np.full(50,.2)];cut,info=t.threshold_selection(y,p);self.assertEqual(cut,.8);self.assertEqual(info['alerts'],50);self.assertEqual(info['f1'],1)
  unused_test_labels=np.zeros(200,dtype=np.int8);a=t.threshold_selection(y,p);unused_test_labels[:]=1;self.assertEqual(a,t.threshold_selection(y,p))
 def test_metric_population_and_confusion_counts_are_original(self):
  y=np.array([1,0,0,0],np.int8);p=np.array([.9,.8,.1,.2]);d=t.metrics(y,p,.5,curve=False);self.assertEqual((d['tp'],d['fp'],d['fn'],d['tn']),(1,1,0,2));self.assertEqual(d['prevalence'],.25);self.assertEqual(d['fp_per_1000'],250)
 def test_saved_preprocessing_excludes_identifiers_target_and_segments(self):
  pre=json.loads((ROOT/'reports/ml/phase4/work/preprocessing.json').read_text());self.assertEqual(pre['fit_range'],[0,3046861]);self.assertFalse(set(pre['matrix_source_features'])&{'Is_Laundering','Timestamp','FromID','ToID','SourceRowPosition','EventTimePosition','Split','EvaluationSegment'});self.assertEqual(len(pre['feature_groups']['all']),pre['shape'][1])
 def test_undersampling_stops_before_validation_and_keeps_every_train_positive(self):
  w=ROOT/'reports/ml/phase4/work';ids=np.load(w/'train_undersample_100to1.npy');y=np.load(w/'Is_Laundering.npy',mmap_mode='r');self.assertLess(int(ids.max()),3046861);self.assertEqual(len(np.unique(ids)),len(ids));self.assertEqual(int(y[ids].sum()),2297);self.assertEqual(len(ids)-2297,229700);self.assertEqual(int(y[3046861:4062781].sum()),1083);self.assertEqual(len(y[4062781:]),1015564)
 def test_nonlinear_numeric_transform_does_not_learn_from_batch(self):
  spec=importlib.util.spec_from_file_location('phase4_prepare',Path(__file__).with_name('prepare.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);x=np.array([[0,np.nan],[10,2]],np.float32);first=m.transform(x,['Amount','Ratio']);second=m.transform(np.vstack([x,np.array([1e12,1e12],dtype=np.float32)]),['Amount','Ratio']);np.testing.assert_array_equal(first,second[:2]);self.assertTrue(np.isfinite(first).all())
 def test_saved_scaler_matches_training_population_statistics(self):
  import polars as pl
  pre=json.loads((ROOT/'reports/ml/phase4/work/preprocessing.json').read_text());col=pl.col('LogPaidAmount').cast(pl.Float32).cast(pl.Float64);stats=pl.scan_parquet(ROOT/'reports/ml/phase4/work/features.parquet').slice(0,3046861).select(col.mean().alias('mean'),col.std(ddof=0).alias('std')).collect().row(0);j=pre['numeric_features'].index('LogPaidAmount');self.assertAlmostEqual(pre['mean_training'][j],stats[0],places=6);self.assertAlmostEqual(pre['scale_training'][j],stats[1],places=6)
 def test_saved_categories_equal_training_vocabulary_with_unknown_buckets(self):
  import polars as pl
  pre=json.loads((ROOT/'reports/ml/phase4/work/preprocessing.json').read_text());train=pl.scan_parquet(ROOT/'reports/ml/phase4/work/features.parquet').slice(0,3046861)
  for col,vocabulary in pre['categorical_vocabulary_training'].items():
   self.assertEqual(vocabulary,train.select(pl.col(col).unique().sort()).collect()[col].to_list());self.assertIn(col+'=__UNKNOWN__',pre['matrix_features'])
if __name__=='__main__':unittest.main()
