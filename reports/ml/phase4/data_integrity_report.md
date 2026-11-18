# Full data and preprocessing integrity

{
  "rows": 5078345,
  "unique_events": 5078345,
  "unique_sources": 5078345,
  "first": 0,
  "last": 5078344,
  "positives": 5177,
  "timestamp_inversions": 0,
  "tie_inversions": 0
}

The complete table has 5,078,345 rows and 5,177 raw benchmark labels; it is not the 526-row sample. Full generation emitted every row. The original phase3 sample was cross-checked against all its 83 features/metadata, including exact decimal monetary values, after Parquet conversion. Parquet preserves fixed-point money as Decimal(25,6); model inputs deliberately convert to float32. Empty history fields remain null in the source Parquet. Both model metadata and schema/hash are recorded.

| Population | Segment | Rows | Positive labels | Prevalence |
| --- | --- | --- | --- | --- |
| historical_test | ordinary | 1014456 | 1142 | 0.11257% |
| historical_test | sparse_tail | 1108 | 655 | 59.11552% |
| train | ordinary | 3046861 | 2297 | 0.07539% |
| validation | ordinary | 1015920 | 1083 | 0.10660% |

Preprocessing was fitted on train positions [0,3046861). It uses deterministic log transforms for non-logged numeric fields, constant-zero imputation plus train-observed missing indicators, train-only means/scales and train-only categorical vocabularies with unknown buckets. The resulting matrix has 148 inputs from 83 raw features. No target, timestamp, account ID, source position, split or scenario segment is a predictor.

| Evaluation population | Unique accounts | Accounts seen in train | Both endpoints seen, transaction fraction |
| --- | --- | --- | --- |
| validation | 236109 | 234926 | 99.80% |
| historical_test | 356393 | 355057 | 99.79% |

Payment format and native currency context may be generator artifacts, despite being legitimately available on the recorded transaction. Same-day identity/label-derived scenario fields are excluded. Received-side amounts require completed observed-ledger scoring; payment initiation is outside this contract. No reviewer data was loaded. Raw source hashing and 29 protected artifact/code hashes are verified in `verification_evidence.json`.
