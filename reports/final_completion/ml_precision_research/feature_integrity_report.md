# Causal graph feature integrity

Reuse: unchanged experimental/phase3 corrected 83-raw-feature engine; training-only preprocessing expands to 148 encoded columns. B removes PaymentFormat plus PaymentCurrency/ReceivingCurrency identities (108 numeric/missing columns); C adds 15 fields (123 total). Currency-aware monetary aggregates remain separate even when currency identities are omitted. B versus A therefore is not a pure format-only ablation; frozen Phase6 no-format is an additional archived reference.

Current transfer attributes are observable at decision time. All histories are strictly earlier timestamp groups. A group is derived before any group member is applied. Expiration removes times < t−window (the exact boundary is retained). Native amounts never sum currencies; FX sides update their own currency and cannot bridge conserved temporal paths. No labels, account IDs, timestamp codes or reviewer outcomes enter new predictors.

Extensions: inbound/outbound counterparty HHI for both endpoints; reciprocal pair count and sender pair share; four 1h-versus-24h velocity lifts; maximum bounded cycle/chain length; current paid amount / prior same-currency inbound (clipped); sender/receiver prior flow balances. Existing base fields cover recency, count, unique peers and holding/forwarding.

Two independently run full replays produced byte-identical float32 extensions: SHA-256 `3ddda6181c402072ca6fce4a7b8d254159b0130a6cb31a658570cd9ac2f92a64`. All 5,078,345 source-row/timestamp mappings independently checked against sorted raw input. All values finite and bounded; train-only descriptive statistics are in feature_integrity_evidence.json. No historical artifact rewritten. A's validation probabilities reproduce frozen to maximum absolute difference 1.79e-14; metrics match exactly.

Tests cover expired windows, inclusive boundary, same-time isolation, future noninterference, multi-currency separation, label/format independence, repeatability, and schema/hash/nonfinite guards.

Limits: bounded temporal search allows up to five hops, branch cap16/work4096, can miss paths. Two-edge cycles supported by the existing detector may occur. Full input and lifetime account/currency ID maps remain in memory: online state memory is not established as bounded. Offline replay is not a live-server feature adapter. Frozen inference parity uses preencoded vectors and cannot prove raw-feature serving parity.
