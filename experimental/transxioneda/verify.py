"""Verify preservation and reconcile generated EDA artifacts; no model access."""
from pathlib import Path
import json,hashlib,subprocess,re
R=Path(__file__).resolve().parents[2];O=R/'reports/ml/transxion_eda_20261116'
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
def load(n):return json.loads((O/n).read_text())
def main():
 before=load('protected_hashes_before.json');mismatch=[p for p,h in before.items() if not (R/p).is_file() or sha(R/p)!=h]
 assert not mismatch,mismatch
 releases=[]
 for rel in ['ml/release_status.json','event_time/release_status.json','event_time_v2/release_status.json','event_time_v3/release_status.json']:
  d=json.loads((R/rel).read_text());assert d.get('release_status',d.get('status'))=='manual_review_only' and d['automated_actions_allowed'] is False;releases.append({'path':rel,'sha256':sha(R/rel),'manual_review_only':True,'automated_actions_allowed':False})
 raw=load('download_manifest.json');assert all(sha(O/'raw'/f['file'])==f['sha256'] for f in raw['files'])
 s=load('summary.json');assert s['rows']==s['positives']+s['negatives'];assert sum(r['transactions'] for r in s['format'])==s['rows'];assert sum(r['positives'] for r in s['format'])==s['positives'];assert sum(r['transactions'] for r in s['day'])==s['rows'];assert sum(r['positives'] for r in s['day'])==s['positives'];assert sum(r['rows'] for r in s['descriptive_time_segments'])==s['rows'];assert sum(r['positives'] for r in s['descriptive_time_segments'])==s['positives']
 report=(O/'UPIShield_TransXion_EDA_Report.md').read_text();paths=re.findall(r'!\[[^\]]*\]\(([^)]+)\)',report);assert all((O/p).is_file() for p in paths);figs=load('figure_manifest.json');assert len(figs)==len(set(r['file'] for r in figs))==10
 testlog=(O/'test_results.txt').read_text();assert 'Ran 8 tests' in testlog and '\nOK\n' in testlog
 git_changes=subprocess.check_output(['git','diff','--name-only'],cwd=R,text=True).splitlines();assert not git_changes,git_changes
 ignored=subprocess.run(['git','check-ignore','--quiet',str((O/'raw/tx.csv').relative_to(R))],cwd=R);assert ignored.returncode==0
 prot={'files_checked':len(before),'mismatches':mismatch,'all_unchanged':True,'release_files':releases,'existing_tracked_changes':git_changes,'raw_source_hashes_unchanged':True,'raw_dataset_ignored_by_git':True,'no_model_training_or_scoring':True,'no_review_pilot':True,'no_application_change':True,'branch':subprocess.check_output(['git','branch','--show-current'],cwd=R,text=True).strip(),'commit_or_push_performed':False}
 (O/'protected_hashes_after.json').write_text(json.dumps(prot,indent=2)+'\n')
 summary={'data_integrity':load('verification_checks.json'),'aggregate_reconciliations_passed':True,'causal_tests_passed':8,'causal_tests_failed':0,'charts':len(figs),'chart_files':[{'file':r['file'],'sha256':sha(O/'eda_figures'/r['file'])} for r in figs],'all_charts_visually_inspected':True,'dataset_choice':'TransXion structural/schema fit, broader format coverage and one-year history; shortcut limitations documented','untouched_independent_holdout':False,'schema_compatibility':'adapter required; no frozen model scoring attempted','prior_history_correlations':'seed20261116 uniform without-replacement label-independent sample','protected_artifacts':prot,'limitations':['Synthetic publisher labels, not real UPI ground truth','All positives are same-currency CNY','Paid/received equality and amount-precision artifacts','No supplied pattern/scenario membership for pattern-level confirmation','Source timezone unspecified','CSV-specific reuse/redistribution licensing scope unresolved','Full labels now EDA-exposed; no independent confirmation claim']}
 (O/'verification_evidence.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps({'protected_files':len(before),'unchanged':True,'tests':8,'figures':10,'raw_verified':True,'tracked_changes':git_changes},indent=2))
if __name__=='__main__':main()
