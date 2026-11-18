# Training/serving compatibility and frozen-model audit

No model was trained, exported, replaced, promoted or used with reviewer outcomes. All frozen/released model and threshold hashes remain unchanged.

| Path | Actual contract | Integration status |
|---|---|---|
| Existing Go source-order streamer |12 numeric features, trained historical edge-count meanings, float32 rounding beforeLeaves inference; root model/source-order threshold | Existing parity and release-guard tests pass; preserves ingestion-order semantics, not proof of strict causal event-time generalization |
| Existing event-time replayer ML policy |12 precomputed predictors from event_time features; saved threshold/release gate; checks row timestamp/label | Scores archived features; not current currency-aware online feature generation |
| Corrected recorded-ledger experiment |83 causal raw features, train-only numeric transforms/scaler/vocabulary→148 encoded inputs; frozenPython LightGBM artifact | Not wired to12-input Go scorer; dimensional mismatch must be rejected, not silently mapped |
| Phase1/1B rule engine |currency-local counts, amounts,6h/24h state and bounded temporal signals; no model score | Rule metrics are distinct from all LightGBM metrics |

Go's feature-count guard and fixed-row probability parity are necessary but do not prove matching semantic order, window duration, current-row timing, currency policy or schema version. Two12-input variants can still differ in these meanings. The corrected83/148 contract cannot be sent to the old scorer. No receiving-side feature availability before payment authorization is established. The source dataset is a synthetic bank-transfer stand-in, not liveUPI.

The root source-order model was evaluated in ingestion order; the raw file contains timestamp inversions, so its metrics must not be relabeled strict event-time performance. The historical event-time v1 model's saved threshold had6.54% precision and0.56% recall. The separate corrected Phase4 experiment had64.54%/43.03% validation precision/recall and66.89%/50.47% historical diagnostic precision/recall, AP0.55396 at frozen threshold0.09536953007773108. Those are not deployed API performance, independent generalization or Phase1 rule accuracy. Phase5/6 identified missing independent validation, ACH dependence and insufficient scenario provenance; these remain unresolved.

Read-only frozen-model reproduction checked200 fixed historical rows against cached predictions: maximum absolute difference0.0 within1e-12. No estimatorfit or feature regeneration occurred. The full Go suite also ran source-order/event-time Python-probability parity, linear-tree rejection, schema/count, file alignment and manual-release guards. Tests do not authorize promotion.

Model score:Not supplied on a rule card is expected. `/risk` risk_score0 without a model score and `latency_ms:0` on a missing account are API compatibility placeholders, not inference/latency evidence. API clients can provide model_score without model-hash provenance; acceptance as a manual candidate does not attest that a frozen model generated it. Phase3 needs an approved versioned schema/feature/order contract before any new live experimental-model integration.

Exact frozen artifact hashes, old model headers/threshold text and prediction reproduction are retained in `ml_audit_evidence.json`.
