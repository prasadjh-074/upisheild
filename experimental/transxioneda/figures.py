"""Static scientific figures from measured aggregates. No models loaded."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
R=Path(__file__).resolve().parents[2];O=R/'reports/ml/transxion_eda_20261116';F=O/'eda_figures';F.mkdir(exist_ok=True)
s=json.loads((O/'summary.json').read_text());diag=json.loads((O/'shortcut_diagnostics.json').read_text())['rows'];colors=['#2B668C','#D26038'];plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'figure.dpi':130,'savefig.dpi':180})
manifest=[]
def finish(fig,name,caption):
 fig.savefig(F/(name+'.png'),bbox_inches='tight',facecolor='white');plt.close(fig);manifest.append({'file':name+'.png','caption':caption})
fig,ax=plt.subplots(figsize=(8.8,4.8),layout='constrained');vals=[s['negatives'],s['positives']];bars=ax.bar(['Publisher benign label','Publisher laundering label'],vals,color=colors,width=.55);ax.set_yscale('log');ax.set_ylim(100,1e7);ax.set_ylabel('Transactions (log scale)');ax.set_title(f"TransXion: {s['positive_percent']:.4f}% laundering labels\n{int(round(s['negative_to_positive_ratio']))}:1 benign-to-laundering imbalance")
for b,v in zip(bars,vals):ax.text(b.get_x()+b.get_width()/2,v*1.15,f'{v:,}',ha='center')
finish(fig,'01_class_distribution','Whole downloaded ledger; labels are synthetic benchmark annotations, not verified real-world guilt.')
fig,axs=plt.subplots(1,2,figsize=(11.8,4.8),layout='constrained');fm=s['format'];names=[r['Payment Format'] for r in fm];axs[0].bar(names,[r['transactions'] for r in fm],color=colors[0]);axs[0].set_ylabel('Transactions');axs[0].ticklabel_format(axis='y',style='plain');axs[1].bar(names,[r['prevalence']*100 for r in fm],color=colors[1]);axs[1].set_ylabel('Laundering label prevalence (%)');axs[1].set_ylim(0,.2)
for i,r in enumerate(fm):axs[1].text(i,r['prevalence']*100+.005,f"{r['positives']:,} positive",ha='center',fontsize=9)
fig.suptitle('All four payment formats contain labeled laundering transactions');finish(fig,'02_payment_formats','Payment taxonomy differs from the frozen IBM preprocessing vocabulary; equal-looking prevalence is not evidence of cross-format model performance.')
fig,ax=plt.subplots(figsize=(10,4.7),layout='constrained');cur=s['paid_currency'];ax.bar([r['Payment Currency'] for r in cur],[r['positives'] for r in cur],color=colors[1]);ax.set_ylabel('Laundering-labeled transactions');ax.set_title('All 4,641 laundering labels use CNY on the paid side');finish(fig,'03_currency_coverage','Other currencies are present in benign rows but have no positive labels. Cross-currency laundering generalization cannot be assessed here.')
# Native amount boxes, one currency per axis; whiskers explicitly 1st/99th percentile.
fig,axs=plt.subplots(2,2,figsize=(11.8,8),layout='constrained');largest=sorted(s['paid_currency'],key=lambda r:-r['transactions'])[:4]
for ax,c in zip(axs.flat,largest):
 stats=[]
 for label in [0,1]:
  r=next(z for z in s['amount_statistics'] if z['side']=='paid' and z['currency']==c['Payment Currency'] and z['label']==label)
  if r['n']:stats.append({'label':('Benign' if label==0 else 'Laundering')+f"\nn={r['n']:,}",'med':r['median'],'q1':r['q25'],'q3':r['q75'],'whislo':r['q01'],'whishi':r['q99'],'fliers':[]})
 ax.bxp(stats,showfliers=False);ax.set_yscale('log');ax.set_title(c['Payment Currency']);ax.set_ylabel('Paid amount, native units (log)')
 if len(stats)==1:ax.text(.98,.95,'No positive labels',transform=ax.transAxes,ha='right',va='top',color=colors[1])
fig.suptitle('Amount comparison within each currency\nBoxes: quartiles; whiskers: 1st–99th percentiles');finish(fig,'04_native_amount_boxplots','No cross-currency native amount pooling or FX conversion; tails outside displayed whiskers remain included in descriptive statistics.')
# Full CNY amount histograms, identical log bins, class-normalized.
d=pd.read_csv(O/'raw/tx.csv',usecols=['Amount Paid','Payment Currency','Is Laundering']);assert len(d)==s['rows'];cny=d['Payment Currency']=='CNY';hist=[];fig,ax=plt.subplots(figsize=(10,4.8),layout='constrained')
positive=d.loc[cny,'Amount Paid'].to_numpy();edges=np.linspace(np.log10(positive.min()),np.log10(positive.max()),85)
for lab,color in zip([0,1],colors):
 a=d.loc[cny&(d['Is Laundering']==lab),'Amount Paid'].to_numpy();counts,_=np.histogram(np.log10(a),bins=edges);ax.stairs(counts/len(a),edges,color=color,label=('Benign' if lab==0 else 'Laundering')+f' n={len(a):,}',linewidth=1.8);hist.append({'label':lab,'currency':'CNY','edges_log10':edges.tolist(),'counts':counts.tolist(),'n':len(a)})
ax.set_xlabel('log10(paid amount in CNY)');ax.set_ylabel('Fraction of class per bin');ax.set_title('CNY amount distributions: full class populations');ax.legend();finish(fig,'05_CNY_amount_distributions','Class-normalized frequency; no class resampling, model fitting or threshold optimization.');(O/'amount_histograms.json').write_text(json.dumps(hist,indent=2)+'\n');del d
fig,axs=plt.subplots(2,1,figsize=(12,7),layout='constrained');days=s['day'];dates=pd.to_datetime([r['day'] for r in days]);axs[0].plot(dates,[r['transactions'] for r in days],color=colors[0],linewidth=1);axs[0].set_ylabel('Transactions/day');axs[1].plot(dates,[r['positives'] for r in days],color=colors[1],linewidth=1);axs[1].set_ylabel('Positive labels/day');fig.suptitle('Recorded-calendar activity across 2025');finish(fig,'06_daily_activity','Source timestamp timezone is unspecified; calendar dates are used as recorded, not asserted as UTC. Counts are not detection performance.')
fig,axs=plt.subplots(1,2,figsize=(11.8,4.6),layout='constrained')
for ax,key,lab in zip(axs,['hour','month'],['Recorded hour','Recorded month']):
 rr=s[key];x=np.arange(len(rr));normal=np.array([r['transactions']-r['positives'] for r in rr]);pos=np.array([r['positives'] for r in rr]);ax.plot(x,normal/normal.sum()*100,label='Benign',color=colors[0]);ax.plot(x,pos/pos.sum()*100,label='Laundering',color=colors[1]);ax.set_xticks(x,[str(r[key])[-2:] for r in rr],rotation=45);ax.set_xlabel(lab);ax.set_ylabel('Percent of class');ax.legend()
fig.suptitle('Temporal profiles normalized within each class');finish(fig,'07_temporal_class_profiles','Whole-ledger descriptive patterns; no future-window feature selection or independent performance claim.')
fig,axs=plt.subplots(2,2,figsize=(11.8,8),layout='constrained');fs=['PairPriorCount24h','SenderPriorUniqueOut24h','SenderPriorIn1h','SenderSecondsSinceActivity']
for ax,f in zip(axs.flat,fs):
 for lab,color in zip([0,1],colors):
  rr=next(r for r in s['histograms'] if r['feature']==f and r['label']==lab);ax.stairs(np.array(rr['counts'])/max(rr['valid_rows'],1),rr['edges'],label=('Benign' if lab==0 else 'Laundering'),color=color,linewidth=1.6)
 ax.set_title({'PairPriorCount24h':'Prior transfers with the same receiver (24h)','SenderPriorUniqueOut24h':'Distinct prior receivers of sender (24h)','SenderPriorIn1h':'Prior incoming transfers to sender (1h)','SenderSecondsSinceActivity':'Time since sender previous activity'}[f]);ax.set_xlabel('log10(1 + seconds)' if f=='SenderSecondsSinceActivity' else 'log10(1 + prior count)');ax.set_ylabel('Fraction of nonmissing class');ax.legend(fontsize=8)
finish(fig,'08_causal_prior_state','Counts/recency use only prior event-time state. Missing recency (-1) is excluded from plots and reported separately. Charts can truncate extreme values; histogram metadata records their counts.')
cor=s['correlation'];names=cor['names'];wanted=['SenderPriorIn1h','SenderPriorOut1h','SenderPriorUniqueIn24h','SenderPriorUniqueOut24h','ReceiverPriorUniqueIn24h','PairPriorCount24h','SenderSecondsSinceActivity','SenderSecondsSinceCurrencyInbound24h','PaidVsPriorSenderCurrencyInboundClipped','Is Laundering'];inds=[names.index(w) for w in wanted];mat=np.array(cor['spearman'])[np.ix_(inds,inds)];fig,ax=plt.subplots(figsize=(11.8,9.3),layout='constrained');im=ax.imshow(mat,vmin=-1,vmax=1,cmap='RdBu_r');labels=['S in count 1h','S out count 1h','S unique in 24h','S unique out 24h','R unique in 24h','Pair count 24h','S recency seconds','S inbound lag 24h','Paid/prior in ratio','Is Laundering'];ax.set_xticks(range(len(labels)),labels,rotation=60,ha='right');ax.set_yticks(range(len(labels)),labels)
for i in range(len(labels)):
 for j in range(len(labels)):ax.text(j,i,f'{mat[i,j]:.2f}',ha='center',va='center',fontsize=8,color='white' if abs(mat[i,j])>.6 else 'black')
fig.colorbar(im,ax=ax,shrink=.75,label='Spearman correlation');ax.set_title(f"Descriptive prior-state relationships\nLabel-independent sample: {cor['rows']:,} rows, {cor['positive_rows']} positives");finish(fig,'09_correlation_heatmap','Correlations do not establish predictive or causal value. Native amounts from different currencies are excluded; recency retains -1 missing sentinel.')
extra=json.loads((O/'focused_artifact_diagnostics.json').read_text());diag += [{'condition':'paid_off_0_01_CNY_grid','label':r['label'],'class_fraction':r['fraction']} for r in extra['amount_precision_CNY'] if r['condition']=='paid_off_0_01_native_grid'];conds=['payment_currency_CNY','same_currency_paid_equals_received','paid_off_0_01_CNY_grid'];fig,ax=plt.subplots(figsize=(11.8,4.8),layout='constrained');x=np.arange(len(conds))
for lab,offset,color in [(0,-.18,colors[0]),(1,.18,colors[1])]:ax.bar(x+offset,[100*next(r['class_fraction'] for r in diag if r['condition']==c and r['label']==lab) for c in conds],.36,label='Benign' if lab==0 else 'Laundering',color=color)
ax.set_xticks(x,['Payment currency CNY','Same currency and equal\npaid/received amounts','Paid amount beyond 2 decimals\n(CNY rows only)']);ax.set_ylabel('Percent of class');ax.set_ylim(0,112);ax.set_title('Potential generator signatures require explicit safeguards');ax.legend();finish(fig,'10_generation_signatures','The first two groups use all class rows; the precision group uses CNY class rows only. All positive rows are CNY with equal paid/received amounts and off-grid precision. These associations may reflect synthesis mechanics; EDA does not establish their cause or validate them as genuine laundering signals.')
(O/'figure_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print('Rendered',len(manifest),'figures')
