"""Validate the reused evaluation annotation against fresh exact raw joins."""
import importlib.util,json
import numpy as np
import study as s

def validate():
 spec=importlib.util.spec_from_file_location('patterns',s.ROOT/'ml/evaluate_pattern_recall.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 records=m.load_patterns(s.ROOT/'HI-Small_Patterns.txt');matches=m.join_exactly(s.ROOT/'HI-Small_Trans.csv',records);cached=json.loads((s.ROOT/'reports/ml/phase6/work/pattern_rows.json').read_text());lookup={(int(r['source']),r['type'],int(r['attempt'])) for r in cached};actual=set()
 for r in records:
  assert len(matches[r['raw']])==1;actual.add((matches[r['raw']][0],r['pattern'],r['ring_id']))
 assert actual==lookup and len(actual)==3209
 src=np.load(s.OLD/'SourceRowPosition.npy',mmap_mode='r')
 assert all(src[r['event']]==r['source'] for r in cached)
 s.write('pattern_join_verification.json',{'exact_unique_joins':len(actual),'cache_matches_new_exact_raw_joins':True,'cached_annotation_sha256':s.sha(s.ROOT/'reports/ml/phase6/work/pattern_rows.json'),'raw_sha256':s.sha(s.ROOT/'HI-Small_Trans.csv'),'pattern_source_sha256':s.sha(s.ROOT/'HI-Small_Patterns.txt'),'used_for_tuning':False})
 return cached
if __name__=='__main__':validate()
