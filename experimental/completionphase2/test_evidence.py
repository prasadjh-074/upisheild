"""Regression checks for benchmark evidence accounting, not fraud accuracy."""
import importlib.util,json,tempfile,unittest
from pathlib import Path
S=importlib.util.spec_from_file_location('phase2_reports',Path(__file__).with_name('build_reports.py'));m=importlib.util.module_from_spec(S);S.loader.exec_module(m)
class EvidenceTests(unittest.TestCase):
 def test_semantic_versions_not_parsed_as_latency(self):
  with tempfile.TemporaryDirectory(dir=m.O/'work') as d:
   p=Path(d)/'bench.txt';p.write_text('sample_count=10000 successful=10000 errors=0\np99_ms=0.492 redis_version=8.10.2\n');r=m.parsebench(p);self.assertEqual(r['redis_version'],'8.10.2');self.assertEqual(r['p99_ms'],.492);self.assertEqual(r['successful'],10000)
 def test_default_drops_remain_in_denominator(self):
  d=m.read(m.W/'burst_default/result.json');r=d['replay_metrics'];self.assertGreater(r['api_dropped'],0);self.assertEqual(r['candidate_count'],r['api_accepted']+r['api_dropped']);self.assertEqual(d['latency']['validated_input_ready_to_SSE']['samples'],r['api_accepted']-d['warmup_candidates'])
 def test_fixture_warmup_and_id_safety_accounting(self):
  for i in [1,2,3]:
   d=m.read(m.W/f'e2e_run{i}/result.json');self.assertEqual(d['latency']['validated_input_ready_to_SSE']['samples'],d['replay_metrics']['api_accepted']-d['warmup_candidates']);self.assertFalse(d['errors']);self.assertEqual(d['duplicate_event_ids'],0);self.assertTrue(d['manual_review_only'])
if __name__=='__main__':unittest.main()
