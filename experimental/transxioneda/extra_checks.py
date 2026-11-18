"""Focused diagnostics prompted by observed amount precision/profile differences."""
from analyze import *
def main():
 d=pl.read_csv(RAW/'tx.csv',schema_overrides={k:pl.String for k in EXPECTED});paid=d['Amount Paid'].cast(pl.Float64).to_numpy();rec=d['Amount Received'].cast(pl.Float64).to_numpy();y=d['Is Laundering'].cast(pl.Int8).to_numpy();cny=d['Payment Currency'].to_numpy()=='CNY'
 rows=[]
 for name,mask in [('paid_off_0_01_native_grid',~np.isclose(paid,np.round(paid,2),atol=1e-8,rtol=0)),('received_off_0_01_native_grid',~np.isclose(rec,np.round(rec,2),atol=1e-8,rtol=0))]:
  for label in [0,1]:
   m=cny&(y==label);rows.append({'condition':name,'currency':'CNY','label':label,'population_rows':int(m.sum()),'rows_meeting_condition':int(np.sum(m&mask)),'fraction':float(np.mean(mask[m]))})
 person=pl.read_csv(RAW/'person.csv',schema_overrides={'bank':pl.String,'bank_account_number':pl.String});merchant=pl.read_csv(RAW/'merchant.csv',schema_overrides={'bank':pl.String,'bank_account_number':pl.String});pkeys=set((person['bank']+'\x1f'+person['bank_account_number']).to_list());mkeys=set((merchant['bank']+'\x1f'+merchant['bank_account_number']).to_list());s=(d['From Bank']+'\x1f'+d['From Account']).to_list();r=(d['To Bank']+'\x1f'+d['To Account']).to_list();out=[]
 for side,keys in [('sender',s),('receiver',r)]:
  tag=np.array(['person' if k in pkeys else 'merchant' if k in mkeys else 'unmatched' for k in keys])
  for category in sorted(set(tag)):
   mask=tag==category;out.append({'side':side,'profile_kind':category,'transactions':int(mask.sum()),'positive_labels':int(y[mask].sum()),'prevalence':float(y[mask].mean())})
 # Account-level involvement is a descriptive incident proxy, not labels for every account transaction.
 native=np.column_stack([np.log1p(paid[cny]),np.log1p(rec[cny]),y[cny]]);corr=np.corrcoef(native,rowvar=False)
 save('focused_artifact_diagnostics.json',{'amount_precision_CNY':rows,'endpoint_profile_kind':out,'CNY_log_amount_pearson':{'columns':['log1p paid CNY','log1p received CNY','Is Laundering'],'matrix':corr.tolist(),'rows':int(cny.sum())},'interpretation':'Post-EDA diagnostic; no model/feature selection. High merchant label prevalence and off-grid decimals may reflect generation or embedding mechanics, not real risk. Profile kind is static metadata, not an adjudicated label.'})
 print(json.dumps({'precision':rows,'profile_kind':out,'CNY_logamount_correlation':corr.tolist()},indent=2))
if __name__=='__main__':main()
