"""Final descriptive analysis after frozen selection; no fitting or choice changes."""
from study import *
from sklearn.metrics import brier_score_loss,log_loss
import joblib

def main():
 pre,x,y,ts,src,u,v,fmt,names=inputs();th=read('threshold_lock.json')['thresholds'];th.update(read('targeted_threshold_lock.json')['thresholds']);rows=[];checks=[];histograms={}
 assert np.all(ts[1:]>=ts[:-1]) and np.all(src[1:][ts[1:]==ts[:-1]]>src[:-1][ts[1:]==ts[:-1]])
 patterns=json.loads((R/'reports/ml/phase6/work/pattern_rows.json').read_text());events=np.array([r['event'] for r in patterns]);assert len(events)==len(np.unique(events))==3209;assert np.array_equal(src[events],np.array([r['source'] for r in patterns]));assert np.all(y[events]==1);assert all(names[int(fmt[r['event']])]==r['format']==r['raw_payment_format'] for r in patterns)
 non_patterns=[r for r in patterns if fmt[r['event']]!=0]
 save('pattern_provenance_check.json',{'exact_source_mappings':len(events),'all_listed_rows_ACH':False,'listed_ACH':int(np.sum(fmt[events]==0)),'listed_nonACH':len(non_patterns),'nonACH_listed_records':non_patterns,'all_listed_labels_positive':True,'nonACH_positive_total':int(y[fmt!=0].sum()),'nonACH_without_listed_pattern':int(y[fmt!=0].sum())-len(non_patterns),'unassigned_positive_total':int(y.sum())-len(events),'nonACH_pattern_or_account_roles_exhaustive':False,'correction':'Prior reports claimed3209ACH and0nonACH assignments; actual mapping has3208ACH and1Bitcoin. Historical reports preserved; this evidence supersedes the inherited categorical claim.'})
 for split,a,b in [('validation',c.A,c.B),('historical',c.B,c.N)]:
  yy=np.asarray(y[a:b]);tt=ts[a:b];ff=fmt[a:b]
  for method,p in scores(split).items():
   frozen_p=np.load(c.OLD/f'predictions/lgb_original_{"validation" if split=="validation" else "historical_test"}.npy');eligible=(ff==0)&(frozen_p>=.09536953007773108);routed_p=np.array(p,copy=True);routed_p[ff==0]=frozen_p[ff==0]
   for j,n in enumerate(names):
    if j==0:continue
    cut=th[method].get(n,{}).get('threshold')
    if cut is not None:eligible|=(ff==j)&(p>=cut)
   groups={}
   masks={'all':np.ones(len(yy),bool),'ACH':ff==0,'nonACH':ff!=0,'ordinary':tt<c.TAIL,'late':tt>=c.TAIL,**{n:ff==j for j,n in enumerate(names) if j!=0}}
   for group,mask in masks.items():
    m=metric(yy[mask],eligible[mask].astype(float),.5,False)
    if len(yy[mask]):
     m['average_precision']=float(c.average_precision_score(yy[mask],routed_p[mask])) if yy[mask].sum() else None
     m['AP_scope']='component-conditioned where single format; raw uncalibrated composite score for pooled/all routed populations'
     m['score_quantiles']={str(label):np.quantile(routed_p[mask][yy[mask]==label],[0,.25,.5,.75,.9,.99,1]).tolist() if np.any(yy[mask]==label) else [] for label in [0,1]}
    groups[group]=m
   non=ff!=0;cal={'brier_nonACH':float(brier_score_loss(yy[non],p[non])),'log_loss_nonACH':float(log_loss(yy[non],p[non],labels=[0,1])),'probability_calibrated':False}
   days=[]
   for day in np.unique(tt//86400):
    mask=(tt//86400==day)&non;d=metric(yy[mask],eligible[mask].astype(float),.5,False)
    d['conditional_AP']=float(c.average_precision_score(yy[mask],p[mask])) if yy[mask].sum() else None;days.append({'UTC_day':int(day),**d})
   rows.append({'method':method,'split':split,'groups':groups,'original_score_cutoffs':{'ACH':.09536953007773108,**{n:t.get('threshold') for n,t in th[method].items()}},'calibration':cal,'daily_nonACH':days})
   for ac,nc in [[100,0],[90,10],[75,25]]:
    selected,used=allocate(eligible,tt,ff,ac,nc);independent=np.zeros(len(yy),bool)
    for day in np.unique(tt//86400):
     same=tt//86400==day
     independent[np.flatnonzero(same&eligible&(ff==0))[:ac]]=True
     independent[np.flatnonzero(same&eligible&(ff!=0))[:nc]]=True
    assert np.array_equal(selected,independent)
    days_alloc=[int(np.sum(selected[tt//86400==d])) for d in np.unique(tt//86400)];assert max(days_alloc,default=0)<=100
    trace=[{'source_row_position':int(src[a+i]),'timestamp':int(tt[i]),'format':names[int(ff[i])],'original_score':float(p[i])} for i in np.flatnonzero(selected)]
    save(f'work/admissions_{split}_{method}_{nc}.json',trace)
    checks.append({'method':method,'split':split,'ACH_budget':ac,'nonACH_budget':nc,'identical_to_independent_prefix_check':True,'admission_sha256':c.sha(W/f'admissions_{split}_{method}_{nc}.json'),'nonACH_TP':int(np.sum(selected&(ff!=0)&(yy==1))),'daily_limit_verified':True})
   for name in ['Cheque','Credit Card']:
    mask=ff==names.index(name);bins=np.linspace(-9,0,65);histograms[split+'_'+method+'_'+name]={'edges_log10':bins.tolist(),'by_label':{str(k):np.histogram(np.log10(np.clip(p[mask][yy[mask]==k],1e-9,1)),bins=bins)[0].tolist() for k in [0,1]}}
 save('model_comparison.json',{'rows':rows,'raw_score_mixtures_not_jointly_calibrated':True,'rankings_did_not_choose_allocation':True});save('admission_verification.json',checks);save('score_histograms.json',histograms)
 importance={}
 for name in ['A_nonACH','B_nonACH_weight3']:
  model=joblib.load(W/(name+'.joblib'));gain=model.booster_.feature_importance(importance_type='gain');order=np.argsort(-gain,kind='stable');importance[name]=[{'feature':pre['matrix_features'][i],'source':pre['matrix_source_features'][i],'gain':float(gain[i])} for i in order[:20]]
 save('feature_importance.json',{'methods':importance,'scope':'training split gain model-dependence diagnostic, not causal attribution; correlated predictors and synthetic hub artifacts limit interpretation','forbidden_predictors_present':list(set(pre['matrix_source_features'])&{'FromID','ToID','SourceRowPosition','Timestamp','Is_Laundering','EventTimePosition'})})
 print('Component comparisons and24 independent admission checks passed')

if __name__=='__main__':main()
