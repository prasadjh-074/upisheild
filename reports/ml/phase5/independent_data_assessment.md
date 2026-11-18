# Independent-data availability assessment

**No qualifying untouched compatible dataset/window was identified or evaluated.** This is a limit of the supplied data and assessed compatibility/provenance, not a claim that no independent dataset exists anywhere. No random historical subset, different split of known patterns, or reused confirmation file was relabeled independent.

| Source | Rows | Positive labels | Prevalence | Account population | Disposition |
| --- | --- | --- | --- | --- | --- |
| HI-Small full known history | 5078345 | 5177 | 0.10194% | 515088 | already examined repeatedly; no independent confirmation |
| LI-Small local raw/clean | 6924049 | 3565 | 0.05149% | 705907 | labels used in Nov5 confirmation/development; not untouched |
| AMLSim bank_mixed v2.1 local benchmark | 885744 | 807 | 0.09111% | 20000 | already used in Nov6 cross-generator study; not untouched |

**HI-Small full known history** — schema: 11 raw fields; complete frozen 83-feature mapping. Currency: 15 native currencies. Time: 2022-09-01 through 2022-09-18; no supplied later extension. Scenarios: 8 supplied types; every test type occurs in train.

**LI-Small local raw/clean** — schema: same 11 raw fields exist in Downloads; cleaned table alone loses context. Currency: raw currency fields exist; new frozen-model input mapping not executed. Time: 2022-09-01 through 2022-09-17. Scenarios: same synthetic virtual-world family; overlap not independently cleared.

**AMLSim bank_mixed v2.1 local benchmark** — schema: local normalized table has 5 fields; currency/format/received-side contract not established. Currency: not present in normalized file; must not invent units/FX. Time: 2017-01-01 to 2018-12-21 in prior normalization; coarse step convention. Scenarios: cycle, gather_scatter, scatter_gather; 100 configured attempts.

Numeric account IDs are local encodings, so equal HI/LI numeric IDs do not establish shared identity and different values do not establish disjointness. Bank/account source keys and scenario membership must be checked before any external independence claim. The available LI account metadata is not a new transaction-label population. No supplied later HI period exists beyond the already examined final timestamp.

Primary-source review on 2026-11-11:

- [IBM AML-Data](https://github.com/IBM/AML-Data/blob/main/README.md) describes synthetic virtual-world transactions and transaction-level laundering tags. Other public sizes/scenarios may be useful candidates, but no new file was acquired and cleared for account/scenario duplication or prior exposure here. Same generator is not evidence of real-world independence.
- [AMLSim schema](https://github.com/IBM/AMLSim/blob/master/paramFiles/schema.json) is a separate simulator interface. Newly generated documented seeds might support an external synthetic transport study, but the previously used normalized local file is not fresh, and its frozen feature/target compatibility must not be assumed.
- [Elliptic2 official repository](https://github.com/MITIBMxGraph/Elliptic2) and [paper](https://arxiv.org/abs/2404.19109) concern labeled Bitcoin subgraphs. This differs from the frozen ledger-transaction prediction unit and input contract. Subgraph labels must not be broadcast to transaction rows or missing currency/format fields fabricated to produce a score.

No independent precision, recall, F1 or AP is reported. New compatible data must be genuinely unexamined, have documented sampling/labels and prediction-time field availability, and undergo a prospective locked evaluation.

Full currency and payment-format count/share comparisons for the already examined HI/LI sources are in [dataset_currency_comparison.md](dataset_currency_comparison.md) and [dataset_currency_profiles.json](dataset_currency_profiles.json). The LI raw file matches its November 5 recorded hash; profiling it does not make it untouched.
