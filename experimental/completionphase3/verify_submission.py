"""Read-only acceptance checks for the final academic package."""
from pathlib import Path
import json,re,unittest,zipfile,xml.etree.ElementTree as ET
from pypdf import PdfReader
from docx import Document
R=Path(__file__).resolve().parents[2];S=R/'reports/final_completion/submission';O=R/'reports/final_completion/phase3'
def read(p):return json.loads(p.read_text())
class SubmissionAcceptance(unittest.TestCase):
 def test_trace_benchmark_uses_actual_production_queue(self):
  def block(p):
   t=p.read_text();return t[t.index('type AsyncSink struct'):t.index('type HTTPSink struct')]
  self.assertEqual(block(R/'internal/replayer/replayer.go'),block(R/'experimental/completionphase3/replaytrace.go'))
 def test_live_benchmark_denominators_and_safety(self):
  e=read(O/'verification_evidence.json');self.assertEqual(e['tests']['Go_passed'],152);self.assertEqual(e['tests']['Python_passed'],59)
  for d in e['repaired_default_queue_bursts']:
   self.assertEqual(d['queue_capacity'],256);self.assertEqual(d['replay_metrics']['api_accepted'],1100);self.assertEqual(d['replay_metrics']['api_dropped'],0);self.assertEqual(d['latency']['validated_input_ready_to_SSE']['samples'],1000)
  self.assertTrue(all(x['release_status']=='manual_review_only' and x['automated_actions_allowed'] is False for x in e['release_statuses'].values()))
 def test_synopsis_has_exact_original_cover_and_three_students(self):
  original=PdfReader('/Users/prasadhemadri99/Downloads/UPIShield_Synopsis.pdf');final=PdfReader(S/'UPIShield_Corrected_Synopsis.pdf')
  self.assertEqual(final.pages[0].get_contents().get_data(),original.pages[0].get_contents().get_data());self.assertEqual(len(final.pages),9)
  text='\n'.join(p.text for p in Document(S/'UPIShield_Corrected_Synopsis.docx').paragraphs)
  for v in ['1DA24IS074','1DA24IS083','1DA24IS089','2025–26','45 minutes','90 minutes']:self.assertIn(v,text)
  doc=Document(S/'UPIShield_Corrected_Synopsis.docx');plan=doc.tables[-1];self.assertEqual(len(plan.columns),5);self.assertEqual(len(plan.rows),9)
  refs=[p.text for p in doc.paragraphs if re.match(r'^\[\d\]',p.text)];self.assertEqual([re.match(r'^\[(\d)\]',x)[1] for x in refs],list('123456'))
 def test_report_and_slides_agree_with_evidence(self):
  report='\n'.join(p.extract_text() or '' for p in PdfReader(S/'UPIShield_Final_Technical_Report.pdf').pages)
  self.assertIn('381300',report.replace(',',''));self.assertNotIn('accounts0.',report);self.assertNotRegex(report,r'p90[0-9]');self.assertRegex(report,r'p90\s+381300')
  for v in ['6.54%','66.89%','0.155','403.871','manual-review','unverified']:self.assertIn(v,report)
  with zipfile.ZipFile(S/'UPIShield_Final_Presentation.pptx') as z:
   names=[n for n in z.namelist() if re.fullmatch(r'ppt/slides/slide\d+\.xml',n)];self.assertEqual(len(names),9)
   text=' '.join(' '.join(ET.fromstring(z.read(n)).itertext()) for n in names)
   for v in ['6.54%','66.89%','0.155','403.871','Manual review','unverified']:self.assertIn(v,text)
 def test_no_raw_data_models_credentials_or_review_files_in_package(self):
  forbidden={'.csv','.parquet','.f32','.npy','.joblib','.pkl','.env','.xlsx'}
  for p in S.iterdir():
   self.assertNotIn(p.suffix,forbidden);self.assertNotIn('blinded_review',p.name);self.assertNotIn('lgbm_model',p.name)
  self.assertEqual(read(S/'dashboard_evidence.json')['matchingCards'],1)
 def test_every_requirement_has_evidence_and_four_way_status(self):
  d=read(S/'requirements_traceability.json')['requirements'];self.assertEqual(len(d),25)
  for r in d:self.assertIn(r['status'],{'PASS','FAIL','PARTIAL','UNVERIFIED'});self.assertTrue(r['evidence']);self.assertTrue(r['limitation'])
if __name__=='__main__':unittest.main(verbosity=2)
