from pathlib import Path
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'reports/ml/phase4';FIG=OUT/'figures';FIG.mkdir(exist_ok=True)
r=json.loads((OUT/'model_experiment_registry.json').read_text());rows=r['experiments'];winner=r['selection']['selected_model'];selected=next(x for x in rows if x['name']==winner)
plt.rcParams.update({'figure.dpi':150,'font.size':9})
for split,key in [('validation','validation'),('historical_test','historical_test_diagnostic')]:
 fig,ax=plt.subplots(figsize=(9,6))
 for x in rows:
  if 'ablation' in x['name'] or x['name']=='logistic_sgd_original':continue
  c=x[key]['pr_curve'];ax.step(c['recall'],c['precision'],where='post',label=f"{x['name']}: AP={x[key]['average_precision']:.3f}",linewidth=1.3 if x['name']!=winner else 2.2)
 ax.set(xlabel='Recall',ylabel='Precision',title=('Validation PR curves' if split=='validation' else 'Historical test PR curves — diagnostic only'),xlim=(0,1),ylim=(0,1));ax.legend(fontsize=7);fig.tight_layout();fig.savefig(FIG/(split+'_precision_recall.png'));plt.close(fig)
names=[x['name'] for x in rows];positions=np.arange(len(rows));fig,ax=plt.subplots(figsize=(11,7));ax.barh(positions-.18,[x['validation']['average_precision'] for x in rows],.36,label='Validation');ax.barh(positions+.18,[x['historical_test_diagnostic']['average_precision'] for x in rows],.36,label='Historical diagnostic test');ax.set_yticks(positions,names);ax.set_xlabel('Average precision');ax.set_title('Each model uses the same fixed validation/test splits');ax.legend();fig.tight_layout();fig.savefig(FIG/'average_precision_comparison.png');plt.close(fig)
full=next(x for x in rows if x['name']=='lgb_original');ab=[next(x for x in rows if x['name']=='lgb_ablation_'+g) for g in ['basic','basic_temporal','basic_graph','basic_currency']]+[full];positions=np.arange(5);fig,ax=plt.subplots(figsize=(9,4.5));ax.bar(positions-.18,[x['validation']['average_precision'] for x in ab],.36,label='Validation');ax.bar(positions+.18,[x['historical_test_diagnostic']['average_precision'] for x in ab],.36,label='Historical diagnostic test');ax.set_xticks(positions,[x['feature_group'] for x in ab],rotation=15);ax.set_ylabel('Average precision');ax.set_title('Fixed LightGBM feature ablations');ax.legend();fig.tight_layout();fig.savefig(FIG/'feature_ablation.png');plt.close(fig)
fig,axs=plt.subplots(1,2,figsize=(9,4));
for ax,label,metric in zip(axs,['Validation','Historical diagnostic'],['validation','historical_test_diagnostic']):
 m=selected[metric];cm=np.array([[m['tn'],m['fp']],[m['fn'],m['tp']]]);ax.imshow(np.log1p(cm),cmap='Blues');ax.set_xticks([0,1],['Predicted legit','Predicted positive']);ax.set_yticks([0,1],['Actual legit','Actual positive']);ax.set_title(label)
 for (i,j),v in np.ndenumerate(cm):ax.text(j,i,f'{v:,}',ha='center',va='center',color='black',bbox={'facecolor':'white','alpha':.7,'edgecolor':'none'})
fig.suptitle('Validation-selected '+winner+' — fixed threshold');fig.tight_layout();fig.savefig(FIG/'selected_confusion_matrices.png');plt.close(fig)
print('Saved',len(list(FIG.glob('*.png'))),'figures')
