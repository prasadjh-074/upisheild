"""Read-only final provenance, ordering, protection and experiment checks."""
from study import *
import re,csv
from datetime import datetime,timezone

def main():
 before=read('protected_before.json');after={};changes=[]
 for name,expected in before.items():
  path=R/name;actual=c.sha(path) if path.is_file() else None;after[name]=actual
  if actual!=expected:changes.append({'path':name,'expected':expected,'actual':actual})
 save('protected_after.json',after)
 tests={}
 for name in ['focused_tests.txt','regression_tests.txt']:
  text=(O/name).read_text();m=re.findall(r'^Ran (\d+) tests? in ',text,re.M);tests[name]={'count':int(m[-1]) if m else None,'passed':bool(m) and text.rstrip().endswith('OK'),'sha256':c.sha(O/name)}
 releases={}
 for path in ['ml/release_status.json','event_time/release_status.json','event_time_v2/release_status.json','event_time_v3/release_status.json']:
  d=json.loads((R/path).read_text());releases[path]={'status':d.get('release_status',d.get('status')),'automated_actions_allowed':d['automated_actions_allowed']}
 models={}
 for name in ['A_nonACH','B_nonACH_weight3']:
  fit=read('fits/'+name+'.json');h=read('historical/'+name+'.json');models[name]={'weight_hash_matches':c.sha(W/(name+'.joblib'))==fit['model_sha256'],'reload_check':h,'historical_after_allocation_lock':(O/'historical'/f'{name}.json').stat().st_mtime>=(O/'allocation_lock.json').stat().st_mtime,'selection_hash_matches':h['selection_lock_sha256']==c.sha(O/'allocation_lock.json')}
 # Verify the exceptional mapped Bitcoin row directly against the immutable original ledger.
 pre,x,y,ts,src,u,v,fmt,names=inputs();r=read('pattern_provenance_check.json')['nonACH_listed_records'][0]
 with (R/'HI-Small_Trans.csv').open(newline='') as f:
  reader=csv.reader(f);header=next(reader)
  for pos,row in enumerate(reader):
   if pos==r['source']:break
  else:raise RuntimeError('Missing raw source row')
 parsed=int(datetime.strptime(row[0],'%Y/%m/%d %H:%M').replace(tzinfo=timezone.utc).timestamp());assert row[9]=='Bitcoin' and row[10]=='1' and parsed==ts[r['event']]
 save('bitcoin_pattern_raw_check.json',{'source_row_position':r['source'],'event_time_position':r['event'],'pattern_type':r['type'],'format':row[9],'label':int(row[10]),'raw_timestamp':row[0],'timestamp_matches_cached_row':True,'source_csv_sha256':after['HI-Small_Trans.csv'],'accounts_not_exported':True})
 ledger_order=bool(np.all(ts[1:]>=ts[:-1]) and np.all(src[1:][ts[1:]==ts[:-1]]>src[:-1][ts[1:]==ts[:-1]]))
 raw_prediction_hashes={str(p.relative_to(R)):c.sha(p) for p in W.glob('*_validation.npy')};raw_prediction_hashes.update({str(p.relative_to(R)):c.sha(p) for p in W.glob('*_historical.npy')})
 removed=[str(p.relative_to(R)) for p in (R/'reports/ml/transxion_eda_20261116').rglob('*.csv') if p.name in {'tx.csv','person.csv','merchant.csv'}]
 tracechecks=read('admission_verification.json');fi=read('feature_importance.json');history=read('history_verification.json')
 result={'created_UTC':datetime.now(timezone.utc).isoformat(),'protected_files_checked':len(before),'protected_changes':changes,'tests':tests,'release_files':releases,'manual_only_all_four':all(d['status']=='manual_review_only' and d['automated_actions_allowed'] is False for d in releases.values()),'model_fits':len(models),'models':models,'ordered_timestamp_then_source':ledger_order,'timestamp_groups_preserved_at_splits':bool(ts[c.A]>ts[c.A-1] and ts[c.B]>ts[c.B-1]),'raw_history_cache_mismatches':history['raw_latest_age_vs_cached_prior_flag_mismatches'],'independent_admission_checks':len(tracechecks),'all_admission_checks_passed':all(d['identical_to_independent_prefix_check'] and d['daily_limit_verified'] for d in tracechecks),'forbidden_predictor_columns':fi['forbidden_predictors_present'],'deleted_raw_TransXion_files_found':removed,'new_prediction_hashes':raw_prediction_hashes,'branch':subprocess.check_output(['git','branch','--show-current'],cwd=R,text=True).strip(),'HEAD':subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip(),'tracked_file_changes':subprocess.check_output(['git','diff','--name-only','HEAD'],cwd=R,text=True).splitlines(),'push_merge_deploy':False,'new_commit_created':False,'research_files_uncommitted':True,'completed_local_date':'2026-11-17 Asia/Kolkata','earlier_failed_assertion':{'log':'work/initial_provenance_assertion_failure.log','reason':'Inherited all-ACH provenance claim contradicted by actual mapping; corrected assertion to verify each mapped row against its declared and raw formats','resolved':True}}
 save('verification_evidence.json',result)
 assert not changes and result['manual_only_all_four'] and not removed and ledger_order and not fi['forbidden_predictors_present'] and history['raw_latest_age_vs_cached_prior_flag_mismatches']==0
 assert len(tracechecks)==24 and result['all_admission_checks_passed'] and all(t['passed'] for t in tests.values()) and all(d['weight_hash_matches'] and d['historical_after_allocation_lock'] and d['selection_hash_matches'] and d['reload_check']['reload_max_abs_error']<=1e-12 for d in models.values())
 print('VERIFIED',len(before),'protected files;',sum(t['count'] for t in tests.values()),'tests;24admission checks;4manual-only releases')
if __name__=='__main__':main()
