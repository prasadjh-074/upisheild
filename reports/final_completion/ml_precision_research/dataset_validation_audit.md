# Dataset and validation audit

No compatible, genuinely untouched labeled dataset was acquired or evaluated. All HI-Small partitions and the available LI-Small/AMLSim histories have already been examined. A new split or model does not make them independent.

## Official documentation reviewed

IBM describes AMLworld as synthetic virtual-world transfers with transaction-level laundering tags. Its owner distinguishes the repository's Apache-2.0 code license from CDLA-Sharing-1.0 data terms. The local HI-Small ledger has bank/account endpoints, timestamps, paid/received amounts and currencies, payment format and transaction labels. Its 5,078,345 rows and 5,177 positives are development evidence. Other IBM variants would require access authorization, provenance, prior-exposure and account/scenario overlap checks before validation. No new transaction file was downloaded. [IBM AML-Data](https://github.com/IBM/AML-Data)

SynthAML contains alert outcomes (reported/dismissed) and histories linked by alert ID, rather than a labeled sender–receiver laundering graph. Its standardized log-DKK amounts cannot be treated as native paid/received values; its shifted dates are only informative quarterly. Missing endpoints, currency-side semantics and target equivalence prevent validating this frozen feature contract. Alert outcomes must not be broadcast onto transaction rows or missing graph IDs invented. [Authors' data descriptor](https://pmc.ncbi.nlm.nih.gov/articles/PMC10539331/)

Official Figshare metadata advertises CC0 for the two records: [transactions metadata](https://api.figshare.com/v2/articles/22396057), [alerts metadata](https://api.figshare.com/v2/articles/22396054). Only metadata was retrieved, not the transaction/alert CSVs. DOI/browser access initially failed; HTTPS metadata retrieval succeeded using curl without disabling certificate verification. The article license and dataset license were checked separately. See `official_dataset_metadata.json`.

## Local compatibility and exposure

| Population | Label/feature compatibility | Independence disposition |
|---|---|---|
| HI-Small | Original transaction target; corrected 83 raw /148 encoded features and15 new causal extensions | Known history; same chronological60/20/20 populations; development only |
| LI-Small | Original11-field raw source exists; previous confirmation used its labels | Previously examined; no new untouched evaluation claim |
| Local AMLSim | Separate generator but existing normalized schema lacks verified original currency/format/credit-side mapping | Already used; not compatible independent frozen-model validation |
| SynthAML | Alert classification; no reconstructible sender–receiver/currency graph for this contract | Separate scientific task; not a drop-in test |

No claim is made that independent compatible data does not exist anywhere. The minimum required evidence is a new authorized ledger with original endpoints, known prediction-time timestamp/amount/currency availability, transaction-label provenance and timing, sampling/prevalence, scenario membership or explicit missingness, and cleared prior exposure/overlap. A prospective protocol is recorded in `external_validation_protocol.json`; outcome evaluation remains unperformed.

Historical diagnostic results are computed only after the current validation selection lock. Validation itself has also been used repeatedly in prior research; this study is not an unbiased new confirmation. No reviewer or AI-review outcomes are used as targets.
