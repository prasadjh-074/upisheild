"""Scientific figures drawn only from recorded measurements."""
from pathlib import Path
import json,numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
O=Path(__file__).resolve().parents[2]/'reports/ml/non_ach_recovery_20261116';D=O/'figures'
def read(p):return json.loads((O/p).read_text())
def save(fig,name):
 fig.tight_layout();D.mkdir(exist_ok=True)
 for ext in ['png','svg']:fig.savefig(D/(name+'.'+ext),dpi=170,bbox_inches='tight')
 plt.close(fig)
def main():
 plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False})
 methods=['frozen_Phase4','November16_ensemble','A_nonACH','B_nonACH_weight3'];data=read('score_histograms.json');fig,axs=plt.subplots(4,2,figsize=(12,12),sharex=True)
 for i,m in enumerate(methods):
  for j,f in enumerate(['Cheque','Credit Card']):
   a=axs[i,j];d=data['validation_'+m+'_'+f];edges=np.array(d['edges_log10']);xx=(edges[:-1]+edges[1:])/2
   for label,col,title in [('0','#286ba6','Legitimate'),('1','#cc6939','Positive label')]:
    n=np.array(d['by_label'][label]);a.step(xx,n/n.sum(),where='mid',color=col,label=title)
   a.set_title(f+' — '+m);a.set_ylabel('Fraction within class');a.grid(alpha=.15)
 axs[0,0].legend();axs[-1,0].set_xlabel('log10(original model score)');axs[-1,1].set_xlabel('log10(original model score)');fig.suptitle('Validation score overlap\nEmpirical class distributions; sparse positives limit certainty',y=1.015);save(fig,'score_overlap')
 data=read('plot_pr_data.json');fig,axs=plt.subplots(1,2,figsize=(12,5))
 for a,f in zip(axs,['Cheque','Credit Card']):
  for m in methods:
   d=data[m+'_'+f];a.plot(d['recall'],d['precision'],label=m,linewidth=1.2)
  a.axhline(d['prevalence'],color='gray',ls=':',label='Positive prevalence');a.set_yscale('log');a.set(xlim=(0,1),ylim=(1e-5,1),xlabel='Recall',ylabel='Precision (log scale)',title=f);a.legend(fontsize=8);a.grid(alpha=.15)
 fig.suptitle('Conditional validation precision–recall\nDisplay curves are subsampled; threshold selection used every tied-score boundary',fontsize=11,y=1.06);save(fig,'validation_pr')
 data=[r for r in read('behavior_shift.json')['groups'] if r['label']==1 and r['format'] in ['Cheque','Credit Card']];fig,a=plt.subplots(figsize=(10,4.5));left=np.zeros(len(data))
 for field,col,label in [('inbound_within24h','#2a8b75','Within 24 hours'),('inbound_older_than24h','#d69b32','Older than 24 hours'),('no_earlier_inbound','#8b929a','No earlier inbound')]:
  vals=np.array([r[field]/r['rows'] for r in data]);a.barh(np.arange(len(data)),vals,left=left,color=col,label=label);left+=vals
 a.set_yticks(np.arange(len(data)),[r['split']+' / '+r['format']+f" (n={r['rows']})" for r in data]);a.set(xlim=(0,1),xlabel='Fraction of positive transaction labels',title='Earlier inbound activity ages beyond the graph window');a.legend(loc='upper center',bbox_to_anchor=(.5,-.19),ncol=3);save(fig,'inbound_history_age')
 data=[r for r in read('metrics.json')['allocations'] if r['split']=='historical' and r['method']=='frozen_Phase4'];fig,a=plt.subplots(figsize=(8,5));left=np.zeros(3)
 for group,key,col,label in [('ACH','tp','#2a8b75','ACH TP'),('ACH','fp','#d69b32','ACH FP'),('nonACH','fp','#bd4e3e','Non-ACH FP')]:
  vals=np.array([r['groups'][group][key] for r in data]);a.bar(np.arange(3),vals,bottom=left,color=col,label=label);left+=vals
 a.set_xticks(np.arange(3),[f"{r['ACH_budget']}/{r['nonACH_budget']}" for r in data]);a.set(xlabel='Reserved daily individual-alert slots: ACH / non-ACH',ylabel='Admitted transactions across historical interval',title='No non-ACH true positives entered the tested queues\nAll four scoring methods gave these same aggregate counts');a.legend();save(fig,'allocation_tradeoff')
 print('Four figures saved asPNG andSVG')
if __name__=='__main__':main()
