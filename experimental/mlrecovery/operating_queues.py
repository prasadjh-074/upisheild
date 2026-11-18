"""Compare already-locked policies at causal budgets; never selects/tunes a policy."""
from common import *


def main():
    lock = read('selection_lock.json')
    pre, x, y, ts, src, sender, receiver = data()
    rows = []
    for method in dict.fromkeys(['frozen_Phase4', lock['selected']]):
        for split, a, b in [('validation', A, B), ('historical', B, N)]:
            if method == 'frozen_Phase4':
                path = OLD / ('predictions/lgb_original_' + ('validation' if split == 'validation' else 'historical_test') + '.npy')
            else:
                path = W / (method + '_' + ('validation' if split == 'validation' else 'historical') + '.npy')
            p = np.load(path, mmap_mode='r'); yy = np.asarray(y[a:b]); tt = ts[a:b]
            for policy, selection in lock['thresholds'][method].items():
                cut = selection['threshold']
                if cut is None:
                    continue
                budgets = []
                for cap in read('experiment_plan.json')['queue_budgets']:
                    m, chosen = queue(yy, p, tt, src[a:b], sender[a:b], receiver[a:b], cut, cap)
                    assert all(d['case_admissions'] <= cap for d in m['workload']['days_with_candidates'])
                    budgets.append({'new_connected_cases_per_UTC_day': cap, 'metrics': m})
                chosen = np.zeros(len(p), bool); used = {}
                for j in np.flatnonzero(p >= cut):
                    day = int(tt[j] // 86400)
                    if used.get(day, 0) < 100:
                        chosen[j] = True; used[day] = used.get(day, 0) + 1
                assert max(used.values(), default=0) <= 100
                individual = {'all': metric(yy, chosen.astype(float), .5, False),
                              'ordinary': metric(yy[tt < TAIL], chosen[tt < TAIL].astype(float), .5, False),
                              'admitted_by_UTC_day': used}
                rows.append({'method': method, 'policy': policy, 'split': split,
                             'original_model_score_threshold': cut, 'connected_case_queues': budgets,
                             '100_individual_alerts_per_UTC_day': individual})
    write('operating_policy_capacity.json', {
        'selection_lock_sha256': sha(O / 'selection_lock.json'),
        'scope': 'Post-lock descriptive evaluation of every supported predeclared policy for baseline and selected method',
        'no_policy_selected_on_historical_results': True,
        'queue_boundary': 'empty at each interval; first partial UTC day receives full nominal budget',
        'rows': rows,
    })
    print('Locked-policy queue comparisons complete', len(rows))


if __name__ == '__main__':
    main()
