from pathlib import Path
import json
from collections import defaultdict
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'reports/ml/phase5';FIG=OUT/'figures';FIG.mkdir(exist_ok=True)
s=json.loads((OUT/'shortcut_diagnostics.json').read_text());q=json.loads((OUT/'causal_review_queue.json').read_text());groups=defaultdict(list)
for r in s['group_permutations']:
 if r['population']=='validation':groups[r['group']].append(r['ap_drop'])
fig,ax=plt.subplots(figsize=(9,4.5));labels=list(groups);ax.barh(labels,[np.mean(groups[k]) for k in labels]);ax.set_xlabel('Validation AP drop under offline grouped permutation');ax.set_title('Frozen model dependence — diagnostic, not causal attribution');fig.tight_layout();fig.savefig(FIG/'permutation_dependence.png');plt.close(fig)
fig,axs=plt.subplots(1,2,figsize=(10,4));labels=['Unlimited' if r['daily_capacity'] is None else str(r['daily_capacity']) for r in q['rows']];pos=np.arange(len(labels));axs[0].bar(pos-.18,[r['precision'] for r in q['rows']],.36,label='Transaction precision');axs[0].bar(pos+.18,[r['recall'] for r in q['rows']],.36,label='Transaction recall');axs[0].set_xticks(pos,labels);axs[0].set_ylim(0,1);axs[0].set_xlabel('Daily first-K above threshold');axs[0].legend(fontsize=8);axs[1].bar(labels,[r['delay']['detected_fraction'] for r in q['rows']]);axs[1].set_ylim(0,1);axs[1].set_ylabel('Incident sender-account detection coverage');axs[1].set_xlabel('Daily cap');fig.suptitle('Causal event-time review simulation — historical diagnostic only');fig.tight_layout();fig.savefig(FIG/'causal_queue_coverage.png');plt.close(fig)
print('Saved two diagnostic figures')
