"""Read-only integrity verification against the baseline capture."""
from study import *
import subprocess

def main():
 before=json.loads((O/'protected_hashes_before.json').read_text());bad=[]
 for rel,expected in before.items():
  p=R/rel
  if not p.is_file() or sha(p)!=expected:bad.append(rel)
 releases=[]
 for rel in before:
  if Path(rel).name=='release_status.json' and 'submission' not in rel and 'phase' not in rel:
   doc=json.loads((R/rel).read_text());releases.append({'path':rel,'release_status':doc.get('release_status',doc.get('status')),'automated_actions_allowed':doc.get('automated_actions_allowed')})
 assert not bad,bad
 # Only these four actual model release files, not copied evidentiary reports.
 paths=['ml/release_status.json','event_time/release_status.json','event_time_v2/release_status.json','event_time_v3/release_status.json']
 release_check=[]
 for rel in paths:
  d=json.loads((R/rel).read_text());assert d.get('release_status',d.get('status'))=='manual_review_only',rel;assert d['automated_actions_allowed'] is False,rel;release_check.append({'path':rel,'sha256':sha(R/rel),'manual_review_only':True,'automated_actions_allowed':False})
 result={'protected_files_checked':len(before),'mismatches':bad,'all_unchanged':not bad,'release_files':release_check,'branch':subprocess.check_output(['git','branch','--show-current'],cwd=R,text=True).strip(),'existing_tracked_changes':subprocess.check_output(['git','diff','--name-only'],cwd=R,text=True).splitlines(),'notes':'Existing submission, raw datasets, frozen models/thresholds and prior review/research artifacts are byte-preserved. New research files are outside baseline.'}
 write('protected_hashes_after.json',result);print(json.dumps(result,indent=2))
if __name__=='__main__':main()
