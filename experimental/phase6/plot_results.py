"""Standalone figures from measured Phase6 JSON; no model access."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'reports/ml/phase6';D=json.loads((OUT/'model_comparison.json').read_text())['methods'];names=list(D);labels=['Frozen','No format','Behavior only','Format weights','Format router'];dest=OUT/'figures';dest.mkdir(exist_ok=True)
fig,axs=plt.subplots(1,2,figsize=(12,4.6),layout='constrained')
x=np.arange(len(names));w=.36
for ax,group in zip(axs,['overall','non-ACH']):
 vals=[D[n]['historical_test']['overall'] if group=='overall' else D[n]['historical_test']['by_format'][group] for n in names]
 ax.bar(x-w/2,[100*d['precision'] for d in vals],w,label='Precision');ax.bar(x+w/2,[100*d['recall'] for d in vals],w,label='Recall');ax.set_xticks(x,labels,rotation=20,ha='right');ax.set_ylabel('Percent');ax.set_title(group);ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True);ax.legend()
 if group=='non-ACH':ax.annotate('Frozen: zero alerts; precision undefined',xy=(0,0),xytext=(.1,28),fontsize=8)
fig.suptitle('Known historical data: cross-format trade-offs\nDevelopment diagnostics; no independent confirmation',fontsize=12);fig.savefig(dest/'historical_format_comparison.png',dpi=180);plt.close(fig)
fig,ax=plt.subplots(figsize=(9,4.7),layout='constrained')
for split,offset in [('validation',-.18),('historical_test',.18)]:ax.bar(x+offset,[D[n][split]['overall']['average_precision'] for n in names],.36,label=split)
ax.set_xticks(x,labels);ax.set_ylabel('Average precision');ax.set_title('Removing format did not improve aggregate ranking\nHistorical outcomes already examined; router scores not jointly calibrated');ax.legend();ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True);fig.savefig(dest/'average_precision_comparison.png',dpi=180);plt.close(fig)
