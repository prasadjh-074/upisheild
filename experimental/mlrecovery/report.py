"""Render completed, locked measurements. This script cannot fit or select models."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'reports/ml/ml_recovery_20261116'


def load(name):
    return json.loads((OUT / name).read_text())


def pct(value):
    return 'undefined' if value is None else f'{value * 100:.2f}%'


def num(value):
    return 'undefined' if value is None else f'{value:.6f}'


def row(method, split, result):
    return (f'| {method} | {split} | {result["alerts"]:,} | '
            f'{result["tp"]:,} / {result["fp"]:,} | {pct(result["precision"])} | '
            f'{pct(result["recall"])} | {pct(result["f1"])} | '
            f'{num(result.get("average_precision"))} |')


def main():
    lock = load('selection_lock.json')
    results = load('all_results.json')
    decision = load('decision.json')
    stages = load('execution_stages.json')
    checks = load('verification.json')
    winner = lock['selected']
    selected = results[winner]
    base = results['frozen_Phase4']
    points = load('operating_points.json')
    queues = load('causal_case_capacity.json')
    names = [r['name'] for r in lock['validation_ranking']]
    high_precision = next((p for p in points if p['method'] == winner and p['split'] == 'historical'
                           and p['policy'] == 'wilson90' and 'metrics' in p), None)
    lines = [
        '# UPIShield: controlled ML recovery study — 16 November 2026', '',
        '## Outcome', '',
        f'Validation-only selection chose **{winner}**. Its historical results are retrospective development diagnostics, '
        'not independent validation. The original live scorer, frozen Phase 4 model, saved thresholds and application are unchanged.', '',
        f'At its locked max-F1 cutoff, historical precision was '
        f'**{pct(selected["populations"]["historical_all"]["precision"])}** and recall '
        f'**{pct(selected["populations"]["historical_all"]["recall"])}**, compared with '
        f'{pct(base["populations"]["historical_all"]["precision"])} / '
        f'{pct(base["populations"]["historical_all"]["recall"])} for corrected Phase 4. '
        'This is a precision/coverage trade-off on known data, not a dramatic generalization breakthrough.', '',
        f'Against the corrected frozen model, validation average precision changed by '
        f'**{decision["delta_validation_AP"]:+.6f}** and F1 by '
        f'**{decision["delta_validation_F1"] * 100:+.2f} percentage points**. '
        f'The predeclared development-gain criterion (AP +0.02 and no F1 reduction) '
        f'**{"passed" if decision["development_gain_gate"] else "did not pass"}**. '
        'That criterion does not authorize deployment or establish statistical significance.', '',
        '## What was investigated', '',
        'The literature review considered tree capacity, longer training, contextual motif features, '
        'CatBoost, stronger XGBoost controls, class weighting, averaging, threshold selection, calibration, '
        'sampling, hard-negative mining, focal loss and graph/deep alternatives. Seven fits were predeclared; '
        'six possible cross-family blends required no additional fitting. This is a bounded study, not a claim '
        'to have exhausted every algorithm. See [research review](research_review.md) and '
        '[frozen protocol](experiment_plan.json).', '',
        'The frozen baseline selected 594 iterations against a 600-tree maximum. A longer-budget control '
        'tested that ceiling without assuming underfitting. The motif experiment added the existing verified '
        '15 causal fields to the full contextual matrix rather than repeating the earlier numeric-only experiment. '
        'CatBoost used the same numeric/missing inputs and three original low-cardinality categories with '
        'one-hot processing, without account IDs or target-statistic encoding.', '',
        '## Populations and leakage controls', '',
        '- Train: ordered rows `[0, 3,046,861)`; validation: `[3,046,861, 4,062,781)`; '
        'historical diagnostic: `[4,062,781, 5,078,345)`.',
        '- Reused the unchanged corrected currency-aware, prior-state feature cache and train-fitted preprocessing. '
        'Equal-timestamp groups remain intact. No original CSV or feature replay was rewritten.',
        '- Existing validation/history have been examined in previous research. Validation was used for early stopping, '
        'model selection, blends and thresholds; this repeated selection can overfit validation. All new historical '
        'predictions were produced after the selection lock. Neither partition becomes independent through this procedure.',
        '- Evaluation retained natural prevalence and every difficult ordinary/tail-period example. '
        'No reviewer or AI outcomes were used as labels. Deleted TransXion CSVs remain deleted.',
        '- A transaction label is not proof that an account is a mule. Case admission and first-labelled-sender '
        'timing are separate operational proxies.', '',
        '## Controlled comparison', '',
        'All rows below use each method\'s validation-selected max-F1 threshold with at least 50 validation candidates. '
        'AP means average precision, not accuracy or trapezoidal PR area. Threshold improvements and ranking '
        'improvements are distinct.', '',
        '| Method | Population | Alerts | TP / FP | Precision | Recall | F1 | AP |',
        '|---|---|---:|---:|---:|---:|---:|---:|',
    ]
    if high_precision:
        m = high_precision['metrics']; ordinary = high_precision['ordinary']
        lines[8:8] = [
            f'The separately predeclared precision-first policy selected cutoff '
            f'`{m["threshold"]!r}` on validation. On known history it gave '
            f'**{pct(m["precision"])} precision / {pct(m["recall"])} recall** '
            f'({m["tp"]} TP, {m["fp"]} FP). In the ordinary period it gave '
            f'**{pct(ordinary["precision"])} / {pct(ordinary["recall"])}**. '
            'This is a useful high-precision operating option with low coverage, not independent proof '
            'or a new deployed threshold.', '',
        ]
    for name in names:
        for split in ['validation', 'historical']:
            lines.append(row(name, split, results[name]['populations'][split + '_all']))
    lines += ['', '![Model comparison](figures/model_comparison.png)', '',
              'The legacy live model\'s 6.54% precision / 0.56% recall is a different 12-feature model. '
              'The fair new-model baseline is corrected Phase 4, not that legacy figure. '
              'A higher historical score alone never changes the validation-selected winner.', '',
              '## Ordinary periods and cross-format weakness', '',
              '| Method | Historical segment | Rows | Positives | Alerts | TP / FP | Precision | Recall | AP |',
              '|---|---|---:|---:|---:|---:|---:|---:|---:|']
    for name in dict.fromkeys(['frozen_Phase4', winner]):
        for segment in ['ordinary', 'tail', 'ACH', 'nonACH']:
            m = results[name]['populations']['historical_' + segment]
            lines.append(f'| {name} | {segment} | {m["rows"]:,} | {m["positives"]:,} | '
                         f'{m["alerts"]:,} | {m["tp"]} / {m["fp"]} | '
                         f'{pct(m["precision"])} | {pct(m["recall"])} | {num(m["average_precision"])} |')
    lines += ['',
        'Ordinary means timestamp before 2022-09-11 00:00 UTC; the sparse late benchmark cluster is '
        'reported separately, never deleted. All 3,209 supplied exactly mapped structured-pattern transactions '
        'are ACH. Non-ACH training has 392 positive labels and validation has 158; the historical diagnostic '
        'has 144. Non-ACH labels are retained, although supplied structured-pattern membership is unavailable for '
        'those positives. Format dependence can reflect the synthetic generation mechanism; it is not automatically '
        'a leakage bug, and it does not demonstrate transfer to real UPI.', '',
        '## Additional train/validation EDA', '',
        'The table measures activation of existing prior-state conditions, by transaction label. '
        'These are all transactions in each group, not first-labelled-account events. '
        'The historical interval is excluded. This descriptive audit does not add training features '
        'or change the frozen experiment choices.', '',
        '| Period | Format | Label | Rows | Prior sender inbound 24h | Fan-in 3 | Fan-out 3 | Repeated pair | Existing rapid forwarding 24h |',
        '|---|---|---|---:|---:|---:|---:|---:|---:|',
    ]
    for r in load('behaviour_observability.json')['groups']:
        lines.append(f'| {r["split"]} | {r["format_group"]} | {r["Is_Laundering"]} | {r["rows"]:,} | '
                     f'{pct(r["prior_sender_inbound_24h"])} | {pct(r["sender_fanin3_24h"])} | '
                     f'{pct(r["sender_fanout3_24h"])} | {pct(r["prior_repeated_pair_24h"])} | '
                     f'{pct(r["existing_rapid_forwarding_24h"])} |')
    lines += ['',
        'Signal availability and marginal class differences do not establish conditional predictive value. '
        'High legitimate activation can explain weak standalone rules, while an absence of these signals '
        'does not prove laundering is unobservable through every possible feature. '
        'Full condition definitions and fractions are in `behaviour_observability.json`.', '',
        'A concrete conditional shift appears in non-ACH positives: prior sender inbound activity within '
        '24 hours occurs in 239/392 training positives (60.97%) but only 3/158 validation positives (1.90%). '
        'The existing rapid-forwarding proxy occurs in 19.90% versus 0.63%. These differences support investigating '
        'changes in scenario composition or observability; they do not establish a causal explanation or an '
        'irreducible error bound. ACH positives also differ from legitimate ACH rows in repeated-pair frequency. '
        'The new models were not retuned after observing these tables.', '',
        '## Precision–recall operating choices', '',
        'These are different validation-selected operating points on the same ranking. A high-precision cutoff '
        'can substantially reduce coverage. They are measured alternatives, not replacements for saved thresholds. '
        'A validation point estimate of 90% does not establish 90% precision later; Wilson intervals are also reported. '
        'Table cutoffs are rounded for display; use the full-precision values in `selection_lock.json` for scoring.', '',
        '| Method | Policy | Locked cutoff | Population | Alerts | TP / FP | Precision | Recall | Precision Wilson 95% |',
        '|---|---|---:|---|---:|---:|---:|---:|---|',
    ]
    for p in points:
        selection = p['selection']
        if 'metrics' not in p:
            lines.append(f'| {p["method"]} | {p["policy"]} | unsupported | {p["split"]} | — | — | — | — | — |')
            continue
        m = p['metrics']
        interval = m['precision_wilson95']
        lines.append(f'| {p["method"]} | {p["policy"]} | {selection["threshold"]:.10g} | '
                     f'{p["split"]} | {m["alerts"]} | {m["tp"]} / {m["fp"]} | '
                     f'{pct(m["precision"])} | {pct(m["recall"])} | '
                     f'{pct(interval[0])}–{pct(interval[1])} |')
    lines += ['', '![Operating choices](figures/operating_points.png)', '',
              'High-precision policies must also be checked outside the late benchmark cluster:', '',
              '| Method | Validation-selected policy | Historical ordinary alerts | TP / FP | Ordinary precision | Ordinary recall |',
              '|---|---|---:|---:|---:|---:|']
    for p in points:
        if p['split'] != 'historical' or p['policy'] not in ['precision0.9', 'wilson90'] or 'metrics' not in p:
            continue
        m = p['ordinary']
        lines.append(f'| {p["method"]} | {p["policy"]} | {m["alerts"]} | {m["tp"]} / {m["fp"]} | '
                     f'{pct(m["precision"])} | {pct(m["recall"])} |')
    lines += ['',
        '## Causal review workload', '',
        'Cases are formed causally from same-UTC-day candidate edges sharing either endpoint, transitively. '
        'The first eligible new connected cases consume admission slots. Subsequent connected candidates can '
        'join admitted cases. Merges do not refund slots; previously declined rows are never admitted retroactively. '
        'Labels and future scores cannot affect admission. This is not a retrospective top-K ranking.', '',
        'Each evaluation interval starts with an empty simulated queue. Its first partial UTC day receives '
        'the full nominal budget; the preceding interval\'s admissions are not carried over. Sparse late-cluster '
        'days do not represent normal operational workload. Counts by observed day are retained rather than '
        'dividing by a long gap and presenting an artificially low daily average.', '',
        '**A case budget is not a transaction workload cap.** Large connected components can contain many '
        'transactions. The machine-readable daily workload includes maximum case size, repeat-account admissions '
        'and cases over 100 observed rows. The table reports transaction precision among admitted evidence; '
        'it is not independently adjudicated case-level precision.', '',
        '| Method | Population | New-case cap/day | Admitted slots | Transactions | TP / FP | Precision | Recall | Oversize cases present |',
        '|---|---|---:|---:|---:|---:|---:|---:|---|',
    ]
    for q in queues:
        if q['method'] not in ['frozen_Phase4', winner]:
            continue
        m = q['metrics']; w = m['workload']
        lines.append(f'| {q["method"]} | {q["split"]} | {q["case_budget"]} | '
                     f'{w["new_case_admission_slots"]} | {m["alerts"]} | '
                     f'{m["tp"]} / {m["fp"]} | {pct(m["precision"])} | {pct(m["recall"])} | '
                     f'{w["unreviewable_case_warning"]} |')
    lines += ['', 'A separate 100-individual-alert/day queue gives:', '',
              '| Population | Transactions | TP / FP | Precision | Recall | Ordinary TP / FP |',
              '|---|---:|---:|---:|---:|---:|']
    for r in load('individual_alert_capacity.json'):
        m = r['overall']; o = r['ordinary']
        lines.append(f'| {r["split"]} | {m["alerts"]} | {m["tp"]} / {m["fp"]} | '
                     f'{pct(m["precision"])} | {pct(m["recall"])} | {o["tp"]} / {o["fp"]} |')
    lines += ['', 'The same 100-individual-alert/day queue, applied to baseline and selected locked policies:', '',
              '| Method | Policy | Historical alerts | TP / FP | Precision | Recall | Ordinary TP / FP | Ordinary precision / recall |',
              '|---|---|---:|---:|---:|---:|---:|---|']
    for r in load('operating_policy_capacity.json')['rows']:
        if r['split'] != 'historical' or r['policy'] not in ['f1', 'wilson90']:
            continue
        q = r['100_individual_alerts_per_UTC_day']; m = q['all']; o = q['ordinary']
        lines.append(f'| {r["method"]} | {r["policy"]} | {m["alerts"]} | {m["tp"]} / {m["fp"]} | '
                     f'{pct(m["precision"])} | {pct(m["recall"])} | {o["tp"]} / {o["fp"]} | '
                     f'{pct(o["precision"])} / {pct(o["recall"])} |')
    lines += ['',
        'First-labelled-sender timing is measured only for incident positive senders whose first label occurs '
        'inside the evaluated interval. Pre-onset flags receive no credit. Undetected accounts remain censored; '
        'a median over detected accounts alone must not be presented as population detection speed. '
        'This experiment is offline and does not measure API/SSE or processing latency.', '',
        '## Calibration and stability', '',
        '| Method | Population | Brier | Log loss | Fixed-bin ECE |',
        '|---|---|---:|---:|---:|',
    ]
    for name in dict.fromkeys(['frozen_Phase4', winner]):
        for split in ['validation', 'historical']:
            c = results[name][split + '_calibration']
            lines.append(f'| {name} | {split} | {c["brier"]:.7f} | '
                         f'{c["log_loss"]:.7f} | {c["fixed_bin_ECE"]:.7f} |')
    lines += ['',
        'Low prevalence makes aggregate calibration errors look small. Per-format counts, confidence intervals '
        'and four chronological validation blocks are retained in each fit result; those blocks are descriptive '
        'checks on a reused validation period, not four fresh holdouts. No calibrator was fit, and no causal '
        'feature attribution is inferred from correlation.', '',
        'Two early raw fit records retain a Wilson lower endpoint of approximately `-1.7e-18` for zero '
        'non-ACH recall, a floating-point roundoff artifact. Final evaluations clamp interval endpoints '
        'to `[0,1]`. Scores, confusion counts, thresholds and the immutable selection lock are unchanged; '
        'see `numerical_notes.json`.', '',
        '## Execution, failures and preservation', '',
        '| Stage | Method | Exit status |', '|---|---|---|']
    for s in stages:
        lines.append(f'| {s["stage"]} | {s.get("name", "selection lock")} | {s["exit_code"]} |')
    lines += ['',
        'The first coordinator import failed because a newly added helper called `select.py` shadowed the Python '
        'standard-library module. It was renamed before remaining fits ran; the independent first fit continued. '
        'No model fit was lost to that setup issue. See `setup_issue.json`. A LightGBM deprecated-argument warning '
        'is retained in the private logs; it did not change fit results. A separate categorical preflight caught '
        'dictionary order differing from encoded-column order. Explicit column ordering was repaired before '
        'CatBoost fitting; 128 original training rows matched every decoded format/currency value. '
        'The repair and regression tests are recorded rather than hidden.', '',
        'The initial preservation checker also flagged retained aggregate EDA summary CSVs as if they were '
        'the three deleted raw TransXion files. The check was corrected to use the original deletion record. '
        'The initial failed evidence is preserved in `verification_initial_aggregate_misclassification.json`; '
        'no deleted raw file was downloaded again and no retained report table was removed.', '',
        f'- Protected artifacts checked: **{checks["protected_files_checked"]}**; '
        f'changed/missing: **{len(checks["protected_mismatches"])}**.',
        f'- Four manual-only release files: **{checks["manual_only_all_four"]}**; '
        f'deleted TransXion CSVs still absent: **{checks["deleted_dataset_absent"]}**.',
        f'- {checks["new_recovery_tests"]["count"]} new focused tests and '
        f'{checks["existing_regression_tests"]["count"]} existing Python regression tests passed. No Go application code changed; '
        'this study does not claim a new live-stack test.',
        '- New weights, predictions and the isolated CatBoost runtime are under ignored `work/`. '
        'No weights, raw datasets, review workflow files or credentials were staged. No push, merge or deployment occurred.', '',
        '## Practical next move', '',
        '1. Use the measured precision–recall choices to decide whether the existing manual-review prototype needs '
        'a precision-first or coverage-first demonstration. Keep every new option experimental until its feature '
        'adapter, probability semantics and independent evaluation are verified.',
        '2. If the development-gain criterion failed, keep the frozen corrected baseline as the reference. '
        'Do not add more algorithms merely to search for a fortunate historical score. If it passed, replicate '
        'the locked configuration before treating the gain as reproducible.',
        '3. The unresolved target is cross-format, ordinary-period detection, not an aggregate headline. '
        'Collect prediction-time-compatible non-ACH laundering examples with explicit scenario membership '
        'and legitimate merchant/payroll/treasury controls; retain currency identity and event-time history.',
        '4. For confirmation, obtain a genuinely untouched later period or independent compatible generator/source. '
        'Freeze the schema, weights, threshold, queue policy and evaluation definitions beforehand. Report uncertainty '
        'and abstain from strong subgroup claims when support is small. Retain at least 24 hours of preceding '
        'label-free context, stable within-source account identifiers, raw timestamps, payment format and currency '
        'fields, and an auditable label/scenario source. Do not reset history at the evaluation boundary.',
        '5. Keep `manual_review_only`, no financial enforcement, and human verification. '
        'Dataset labels alone do not establish real-world UPI performance.', '',
        '## Reproduction and artifacts', '',
        'See [reproduction instructions](README.md), [all measurements](all_results.json), '
        '[selection lock](selection_lock.json), [operating points](operating_points.json), '
        '[causal case workloads](causal_case_capacity.json), [preservation checks](verification.json) '
        'and [research sources](research_review.md).', '',
    ]
    (OUT / 'ML_Recovery_Report.md').write_text('\n'.join(lines))
    print('Report saved', OUT / 'ML_Recovery_Report.md')


if __name__ == '__main__':
    main()
