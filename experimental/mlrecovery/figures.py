"""Scientific figures from final measured JSON; no fitting or threshold selection."""
from pathlib import Path
import json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

OUT = Path(__file__).resolve().parents[2] / 'reports/ml/ml_recovery_20261116'


def main():
    results = json.loads((OUT / 'all_results.json').read_text())
    lock = json.loads((OUT / 'selection_lock.json').read_text())
    points = json.loads((OUT / 'operating_points.json').read_text())
    dest = OUT / 'figures'; dest.mkdir(exist_ok=True)
    plt.rcParams.update({'font.size': 10, 'axes.spines.top': False, 'axes.spines.right': False})
    names = [r['name'] for r in lock['validation_ranking']]
    yy = np.arange(len(names))
    fig, ax = plt.subplots(figsize=(11, max(5, len(names) * .43)))
    ax.barh(yy - .18, [results[n]['populations']['validation_all']['average_precision'] for n in names],
            height=.34, label='Validation (selection)', color='#286ba6')
    ax.barh(yy + .18, [results[n]['populations']['historical_all']['average_precision'] for n in names],
            height=.34, label='Known historical (diagnostic)', color='#e4a641')
    ax.set_yticks(yy, names); ax.invert_yaxis(); ax.set_xlim(0, 1)
    ax.set_xlabel('Average precision (not accuracy)')
    ax.set_title('UPIShield controlled model comparisons\nWinner chosen on validation only; no independent confirmation')
    ax.legend(loc='lower right'); ax.grid(axis='x', alpha=.18); fig.tight_layout()
    for suffix in ['png', 'svg']: fig.savefig(dest / ('model_comparison.' + suffix), dpi=180)
    plt.close(fig)
    methods = list(dict.fromkeys(['frozen_Phase4', lock['selected']]))
    fig, axes = plt.subplots(1, len(methods), figsize=(max(7, len(methods) * 6), 5), squeeze=False)
    for ax, method in zip(axes[0], methods):
        for split, color, marker in [('validation', '#286ba6', 'o'), ('historical', '#b95d24', 's')]:
            pp = [p for p in points if p['method'] == method and p['split'] == split and 'metrics' in p]
            ax.scatter([p['metrics']['recall'] * 100 for p in pp],
                       [p['metrics']['precision'] * 100 for p in pp], label=split, color=color, marker=marker)
            for p in pp:
                label = {'precision0.5': 'P50', 'precision0.75': 'P75', 'precision0.9': 'P90',
                         'wilson90': 'Wilson90', 'f1': 'F1'}[p['policy']]
                left = split == 'validation'
                above = p['policy'] in ['wilson90', 'precision0.75'] or (not left and p['policy'] == 'precision0.5')
                ax.annotate(label, (p['metrics']['recall'] * 100, p['metrics']['precision'] * 100),
                            xytext=(-8 if left else 8, 8 if above else -14),
                            ha='right' if left else 'left', textcoords='offset points', fontsize=8)
        ax.set(xlim=(0, 100), ylim=(0, 103), xlabel='Recall (%)', ylabel='Precision (%)', title=method)
        ax.axhline(90, ls=':', color='gray', lw=1); ax.grid(alpha=.18); ax.legend()
    fig.suptitle('Locked validation-selected operating points\nHigher precision can cost substantial coverage; historical results are diagnostics', fontsize=11)
    fig.tight_layout()
    for suffix in ['png', 'svg']: fig.savefig(dest / ('operating_points.' + suffix), dpi=180)
    plt.close(fig)
    print('Figures saved', dest)


if __name__ == '__main__':
    main()
