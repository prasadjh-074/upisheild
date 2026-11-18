"""Prepare descriptive PR displays for the four frozen controls; no selection."""
from study import *
def main():
 pre,x,y,ts,src,u,v,fmt,names=inputs();yy=y[c.A:c.B];ff=fmt[c.A:c.B];curves={}
 for name,p in scores('validation').items():
  for f in ['Cheque','Credit Card']:
   mask=ff==names.index(f);z=np.asarray(p[mask]);labels=yy[mask];order=np.argsort(-z,kind='stable');s=z[order];ends=np.r_[np.flatnonzero(s[:-1]!=s[1:]),len(s)-1];tp=np.cumsum(labels[order])[ends];rec=tp/labels.sum();prec=tp/(ends+1);ids=np.unique(np.r_[np.linspace(0,len(ends)-1,min(1200,len(ends)),dtype=int),np.argmax(prec)])
   curves[name+'_'+f]={'recall':rec[ids].tolist(),'precision':prec[ids].tolist(),'population_rows':len(labels),'positives':int(labels.sum()),'prevalence':float(labels.mean()),'AP':float(c.average_precision_score(labels,z)),'display_sampling_only':True}
 save('plot_pr_data.json',curves);print('Prepared8 conditional validation PR curves')
if __name__=='__main__':main()
