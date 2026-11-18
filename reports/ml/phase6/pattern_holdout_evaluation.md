# Phase 6 — Pattern holdout feasibility

**Strict leave-one-pattern-type-out evaluation is not supported by the available provenance. No such fits or transfer claims were made.**

| Type | Attempts | Train listed positives | Validation listed positives | Historical listed positives | Accounts touched | Training rows touching these accounts |
|---|---|---|---|---|---|---|
| BIPARTITE | 49 | 139 | 50 | 74 | 491 | 10179 |
| CYCLE | 54 | 113 | 65 | 109 | 271 | 5635 |
| FAN-IN | 40 | 117 | 64 | 137 | 338 | 6842 |
| FAN-OUT | 48 | 137 | 65 | 140 | 359 | 6942 |
| GATHER-SCATTER | 51 | 215 | 100 | 401 | 685 | 11784 |
| RANDOM | 41 | 60 | 45 | 86 | 211 | 4471 |
| SCATTER-GATHER | 44 | 227 | 147 | 252 | 369 | 7043 |
| STACK | 43 | 169 | 157 | 140 | 663 | 15284 |


1968 positive rows lack exhaustive scenario/type provenance. Removing listed rows or accounts cannot certify that the held-out type or near-duplicate generator scenarios are absent from other training rows. Existing rolling-history features also include held-out scenario transactions; clean purged feature regeneration requires complete provenance. No LOPO model is fitted or claimed.

A row-only exclusion would leave scenario-related history and related accounts in training. An account purge audit is included above, but does not solve incomplete type assignments or prove the absence of near-duplicate generator sequences. A clean experiment also requires purged causal feature replay; unchanged full-context feature tables cannot be relabeled as clean scenario holdouts.

`model_comparison.json` reports conditional recall on supplied positive pattern rows, with all types already represented in original training; precision/AP by pattern are not defined without a type-assigned negative population. This is pattern coverage, not unseen-pattern transfer.

Required additional provenance:

- complete scenario and type membership for every positive and integration transaction
- generator seed/template and duplicate-sequence lineage, including negative lookalikes
- scenario-disjoint fresh train/validation/evaluation partitions with replayable causal context
- currency/format-diverse instances for each pattern, especially non-ACH
- untouched later or independent compatible labeled ledger


## Known-pattern row coverage (not unseen-pattern holdout)

| Type | Listed historical positives | A_frozen | B_no_format | C_behaviour_graph | D_format_weighted | E_format_router |
|---|---|---|---|---|---|---|
| BIPARTITE | 74 | 44.59% | 22.97% | 0.00% | 20.27% | 44.59% |
| CYCLE | 109 | 55.05% | 27.52% | 0.00% | 11.93% | 52.29% |
| FAN-IN | 137 | 67.15% | 48.91% | 35.77% | 42.34% | 69.34% |
| FAN-OUT | 140 | 77.86% | 58.57% | 26.43% | 27.86% | 76.43% |
| GATHER-SCATTER | 401 | 75.31% | 55.11% | 26.93% | 31.67% | 73.82% |
| RANDOM | 86 | 61.63% | 27.91% | 0.00% | 16.28% | 58.14% |
| SCATTER-GATHER | 252 | 76.98% | 57.94% | 41.67% | 42.86% | 76.59% |
| STACK | 140 | 44.29% | 23.57% | 0.00% | 19.29% | 43.57% |
