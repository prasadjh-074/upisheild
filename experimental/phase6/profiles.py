"""Per-format feature profiles, monetary values separated by their currency units."""
import importlib.util
from pathlib import Path
spec=importlib.util.spec_from_file_location('phase6',Path(__file__).with_name('study.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
import polars as pl
import numpy as np

def main():
 pre,x,y,ts,fmt=m.data();records=[]
 for split,a,b in [('train',0,m.A),('validation',m.A,m.B),('historical_test',m.B,m.N)]:
  frame=pl.scan_parquet(m.OLD/'features.parquet').slice(a,b-a).select(pre['numeric_features']+['PaymentCurrency','ReceivingCurrency','PaymentFormat','Is_Laundering']).collect(engine='streaming')
  for f in sorted(set(fmt)):
   for label in [0,1]:
    part=frame.filter((pl.col('PaymentFormat')==f)&(pl.col('Is_Laundering')==label))
    if not part.height:continue
    for feature in pre['numeric_features']:
     monetary='AmountInCurrency' in feature or 'MeanInCurrency' in feature or feature in ['LogPaidAmount','LogReceivedAmount'];currency_field='ReceivingCurrency' if feature.startswith('Receiver_') or feature=='LogReceivedAmount' else 'PaymentCurrency'
     groups=[(str(c),part.filter(pl.col(currency_field)==c)) for c in sorted(part[currency_field].unique().to_list())] if monetary else [('dimensionless_or_time_or_count',part)]
     for currency,sub in groups:
      s=sub[feature].cast(pl.Float64);records.append({'population':split,'format':str(f),'label':label,'feature':feature,'currency_or_unit':currency,'rows':sub.height,'non_missing':s.len()-s.null_count(),'mean':s.mean(),'std':s.std(),'min':s.min(),'p25':s.quantile(.25),'median':s.median(),'p75':s.quantile(.75),'max':s.max()})
  print('PROFILED',split,flush=True)
 m.write('feature_distributions_by_format.json',records)
if __name__=='__main__':main()
