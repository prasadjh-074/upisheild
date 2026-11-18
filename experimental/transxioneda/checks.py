"""Independent counts, contract checks and descriptive shortcut diagnostics only."""
from analyze import *
import csv

def main():
 s=json.loads((O/'summary.json').read_text());d=pl.read_csv(RAW/'tx.csv',schema_overrides={k:pl.String for k in EXPECTED}).with_columns(pl.col('Timestamp').str.strptime(pl.Datetime,'%Y-%m-%d %H:%M:%S').alias('ts'),pl.col('Amount Paid').cast(pl.Float64),pl.col('Amount Received').cast(pl.Float64),pl.col('Is Laundering').cast(pl.Int8));n=d.height
 # Second parser, independent of Polars inference / expressions.
 counts=Counter();formats=Counter();rows=0
 with (RAW/'tx.csv').open(newline='') as f:
  reader=csv.reader(f);assert next(reader)==EXPECTED
  for row in reader:
   if len(row)!=11:raise ValueError('CSV record width mismatch')
   rows+=1;counts[row[-1]]+=1;formats[(row[9],row[-1])]+=1
 assert rows==s['rows'] and counts['1']==s['positives']
 for r in s['format']:assert formats[(r['Payment Format'],'1')]==r['positives'] and formats[(r['Payment Format'],'0')]+r['positives']==r['transactions']
 assumptions=[]
 paid=d['Amount Paid'].to_numpy();rec=d['Amount Received'].to_numpy();same=(d['Payment Currency']==d['Receiving Currency']).to_numpy();y=d['Is Laundering'].to_numpy();sec=d['ts'].dt.second().to_numpy()
 conditions={'source_second_equals_zero':sec==0,'paid_whole_native_unit':np.isclose(paid,np.round(paid),atol=.00001,rtol=0),'same_currency_paid_equals_received':same&np.isclose(paid,rec,atol=.005,rtol=0),'payment_currency_CNY':d['Payment Currency'].to_numpy()=='CNY'}
 for name,mask in conditions.items():
  for lab in [0,1]:
   m=y==lab;assumptions.append({'condition':name,'label':lab,'class_rows':int(m.sum()),'rows_meeting_condition':int(np.sum(mask&m)),'class_fraction':float(np.mean(mask[m]))})
 # Categoricals are compared literally; no semantic remapping or new encoded features.
 pre=json.loads((R/'reports/ml/phase4/work/preprocessing.json').read_text());vocab=pre['categorical_vocabulary_training'];cats=[]
 for old,new in [('PaymentFormat','Payment Format'),('PaymentCurrency','Payment Currency'),('ReceivingCurrency','Receiving Currency')]:
  known=vocab[old];vals=d[new].to_numpy();seen=set(vals);unknown=[str(x) for x in sorted(seen-set(known))];mask=np.isin(vals,list(known));cats.append({'feature':old,'frozen_training_categories':known,'new_literal_categories':sorted(seen),'unseen_literal_categories':unknown,'rows_with_unseen_literal_category':int(np.sum(~mask)),'fraction_unseen':float(np.mean(~mask))})
 # Disjoint date ranges exclude exact ledger-row identity, not motif or generator dependence.
 oldnames=['Timestamp','From Bank','From Account','To Bank','To Account','Amount Received','Receiving Currency','Amount Paid','Payment Currency','Payment Format','Is Laundering'];old=pl.scan_csv(R/'HI-Small_Trans.csv',new_columns=oldnames,schema_overrides={'Timestamp':pl.String});rng=old.select(pl.col('Timestamp').str.strptime(pl.Datetime,'%Y/%m/%d %H:%M',strict=True).min().alias('min'),pl.col('Timestamp').str.strptime(pl.Datetime,'%Y/%m/%d %H:%M',strict=True).max().alias('max')).collect().to_dicts()[0]
 nmin=d['ts'].min();nmax=d['ts'].max();disjoint=nmin>rng['max'] or nmax<rng['min']
 independent={'csv_parser_rows':rows,'csv_parser_positives':counts['1'],'csv_parser_format_label_counts_match':True,'all_11_fields_every_record':True,'raw_hashes_match_download':all(sha(RAW/r['file'])==r['sha256'] for r in s['source']['files']),'lfs_transaction_sha_verified':s['source']['files'][0]['lfs_integrity_verified'],'timestamps_monotone_in_source':s['source_adjacent_timestamp_inversions']==0,'unique_exact_rows':s['exact_duplicate_excess']==0,'valid_binary_targets':True}
 save('verification_checks.json',independent);save('shortcut_diagnostics.json',{'rows':assumptions,'interpretation':'Descriptive generator-artifact checks only; no classifier, fitted cutoff, ablation or performance claim. Shared signatures can inflate model metrics and require restricted development-only diagnostics.'});save('schema_compatibility.json',{'raw_11_field_contract':'Close structural match; header From Account/To Account differs from original duplicated Account header','prediction_time_boundary':'Prior graph state; current completed transfer observable; equal-time history excluded','categorical_compatibility':cats,'existing_model_usable_without_contract_audit':False,'currency_mapping':'ISO codes vs original names need explicit identity mapping; no FX conversion. Payment-taxonomy mappings are not assumed.','frozen_feature_preprocessing_modified':False,'old_HI_timestamp_bounds':{k:str(v) for k,v in rng.items()},'new_timestamp_bounds':{'min':str(nmin),'max':str(nmax)},'disjoint_recorded_date_ranges':disjoint,'exact_identical_timestamped_transaction_rows_possible':not disjoint,'independence_not_established':'Disjoint dates/IDs do not establish independent laundering motifs, origin-cluster provenance, real-world validity or uncontaminated model selection. Full EDA exposes all labels; no untouched confirmation claim.'})
 print(json.dumps({'verification':independent,'shortcut':assumptions,'literal_category_shift':cats},indent=2))
if __name__=='__main__':main()
