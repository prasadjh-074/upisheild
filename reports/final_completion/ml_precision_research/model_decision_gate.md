# Model decision gate

**Final decision: REJECT new model replacement/shadow advancement.** Research results are retained; frozen releases stay unchanged.

The predeclared gate requires positive ordinary validation100-case TP and at least0.01 validation AP or100-case F1 improvement over the frozen ML and rule baselines without losing queue precision. Selected A equals frozen: deltaAP=0, deltaF1=0. C improves B but loses to frozen. Therefore no new candidate passes the improvement gate. A's ordinary historical TP at100case budget must not be used to override validation selection, or misrepresented as fixing the prior100-alert/day failure.

Shadow eligibility also needs verified shared raw live preprocessing, causal state, bounded memory/latency, timeout/failure isolation and no effect on decisions. Encoded-vector parity is verified, but raw live serving parity, bounded lifetime ID state and integrated timeout isolation are not established. Independent generalization remains unverified. No hidden promotion or relaxed thresholds.

Continue using the existing manual-review-only system. Minimum next evidence: compatible authorized independent ledger with enough non-ACH positives and new laundering scenarios; frozen protocol, original ground truth and operational review-unit agreement before reading outcomes. No reviewer or AI review output becomes a label.
