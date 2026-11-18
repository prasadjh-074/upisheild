"""Currency/format inventory of already examined source files; no model evaluation."""
from pathlib import Path
import json,hashlib
import polars as pl
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'reports/ml/phase5'
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(4194304),b''):h.update(b)
 return h.hexdigest()
def main():
 old=json.loads((ROOT/'event_time_v3/causal_transaction_attribute_ablation/confirmation_20261105/confirmation_report.json').read_text())['source'];path=Path(old['raw_path']);before=sha(path);assert before==old['raw_sha256']
 cols=['Timestamp','FromBank','FromAccount','ToBank','ToAccount','AmountReceived','ReceivingCurrency','AmountPaid','PaymentCurrency','PaymentFormat','Is_Laundering'];frame=pl.scan_csv(path,new_columns=cols,infer_schema_length=0).select('PaymentCurrency','ReceivingCurrency','PaymentFormat').collect(engine='streaming');profiles={}
 for c in frame.columns:
  stats=frame.group_by(c).len().sort('len',descending=True).to_dicts();profiles[c]=[{'value':r[c],'rows':r['len'],'share':r['len']/frame.height} for r in stats]
 after=sha(path);assert before==after
 hi=json.loads((ROOT/'reports/ml/eda_summary.json').read_text());hi_profiles={}
 for oldname,newname in [('Payment Currency','PaymentCurrency'),('Receiving Currency','ReceivingCurrency'),('Payment Format','PaymentFormat')]:hi_profiles[newname]=[{'value':r['value'],'rows':r['count'],'share':r['count']/hi['rows']} for r in hi['raw_categories'][oldname]['top_values']]
 result={'purpose':'descriptive distributions of previously examined files only; no independent scores','HI_Small':{'rows':hi['rows'],'profiles':hi_profiles,'source_sha256':hi['inputs']['HI-Small_Trans.csv']['sha256']},'LI_Small':{'rows':frame.height,'profiles':profiles,'source_sha256_before':before,'source_sha256_after':after,'already_used_in_confirmation_20261105':True},'AMLSim_normalized':{'currency_and_format_distribution':'unavailable in local normalized five-field file; no invented units'}}
 (OUT/'dataset_currency_profiles.json').write_text(json.dumps(result,indent=2)+'\n')
 lines=['# Currency and transaction-format distributions','', 'These are descriptive source profiles, not independent model-validation results. LI-Small matches its previously recorded November 5 source hash, confirming prior exposure. AMLSim normalized currency/format fields are unavailable.','','| Dataset | Field | Category | Rows | Share |','| --- | --- | --- | --- | --- |']
 for name,source in [('HI-Small',result['HI_Small']),('LI-Small',result['LI_Small'])]:
  for c,stats in source['profiles'].items():
   for r in stats:lines.append(f"| {name} | {c} | {r['value']} | {r['rows']} | {100*r['share']:.3f}% |")
 (OUT/'dataset_currency_comparison.md').write_text('\n'.join(lines)+'\n');print('Currency/format source inventory complete; LI source hash unchanged.')
if __name__=='__main__':main()
