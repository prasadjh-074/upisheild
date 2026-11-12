"""Run existing numerical/causality regressions; no pilot and no fitting."""
import sys,unittest
from pathlib import Path
r=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(r))
suite=unittest.TestSuite()
for folder in ['ml','experimental/phase4','experimental/phase5','experimental/phase6','experimental/phase1b']:
 sys.path.insert(0,str(r/folder))
 for p in sorted((r/folder).glob('test_*.py')):
  if p.name=='test_blinded_review_tasks.py':continue
  suite.addTests(unittest.defaultTestLoader.loadTestsFromName(p.stem))
result=unittest.TextTestRunner(verbosity=2).run(suite)
sys.exit(not result.wasSuccessful())
