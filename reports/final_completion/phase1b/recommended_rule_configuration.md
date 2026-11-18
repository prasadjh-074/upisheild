# Recommendation: retain production rules; finalists remain experimental

All comparisons use the immutable 5,078,345-row synthetic ledger and original timestamp-group-preserving train/validation/historical boundaries. Configurations were chosen using train/validation only. The historical test was already examined in earlier phases and remains diagnostic, not independent confirmation. No production replacement or financial action is authorized.

| Profile | Historical records | Tx TP | Tx FP | Precision | Recall | Precision Wilson95% |
|---|---|---|---|---|---|---|
| baseline | 72167 | 118 | 71819 | 0.1640% | 6.5665% | 0.137%–0.196% |
| coverage | 52674 | 201 | 51424 | 0.3893% | 11.1853% | 0.339%–0.447% |
| workload | 960 | 7 | 952 | 0.7299% | 0.3895% | 0.354%–1.499% |

**Do not replace the production configuration.** No tested rule reduced validation absolute false positives while preserving both validation precision and recall. At100 alerts/day, all three tested pipelines admitted zero ordinary-period historical true positives. The coverage profile's70 admitted true positives came from the sparse high-prevalence tail. This does not demonstrate ordinary-traffic usefulness.

The apparent Pareto winner improves per-alert precision/coverage by spending a much larger review workload on validation; the workload finalist suppresses most alerts but discards substantial labeled activity. Small true-positive support and known synthetic scenario shift prevent a robust release claim.

Two validation-selected options are preserved for research, not deployment:

- **Coverage:** any one of fan-in≥3 in6h, fan-out≥3 in24h, native-unit pass-through[0.8,1.2] with incoming≥5000, or the existing bounded2–5-hop cycle/3–5-hop chain; emit at most once per account+currency per24h. This loosens confirmation and can greatly increase false-positive workload. Configuration:`selected_rule.json`.
- **Workload:** fan-in≥3 in6h **and** fan-out≥3 in24h;1h account+currency cooldown. No pass-through, holding or monetary minimum is required by this predicate. It prioritizes workload reduction with explicit recall loss. Configuration:`workload_rule.json`.

The workload finalist's train/validation positives are scarce; historical weakness is recorded, not used to choose a new winner. Coverage's retrospective gains do not establish fresh generalization, and review-capacity gains must survive ordinary-period evaluation rather than rely on sparse high-prevalence tail days.

Before any approved production proposal, obtain a genuinely untouched labeled arrival window with ordinary traffic, complete scenario provenance, reliable investigator case labels, sufficient currency/format support, a declared review budget and false-alert costs. Re-evaluate the locked option at its intended queue capacity and compare paired timing/coverage. Keep four releases manual_review_only and financial actions disabled. No ML retraining, AI-derived labels or review pilot was used.
