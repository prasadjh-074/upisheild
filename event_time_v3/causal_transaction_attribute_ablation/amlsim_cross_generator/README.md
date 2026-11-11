# AMLSim cross-generator benchmark

This isolated experiment applies the frozen UPIShield event-time v1 and v3
models to IBM AMLSim's synthetic `bank_mixed` transaction generator. It also
compares the current two-signal account rule, its one-signal counterfactual,
and label-free motif signals at connected-case review budgets. It does not
train a model, select a threshold, or modify any saved release artifact.

## Why this AMLSim file

The small `20K_fanin200cycle200.tgz` example is not used for model evaluation:
it has account fraud flags but no transaction-level SAR/alert membership. The
`bank_mixed` v2.1 archive does have a transaction CSV and an `alert_transactions`
file keyed by `tran_id`, plus alert IDs and typology names. The study verifies
every alert row against the transaction's ID, endpoints, amount, type, and
timestamp, and verifies that all transaction `is_sar` values match that exact
membership join. The archive is pinned by SHA-256 in the dataset manifest.

The account-level `features/bank_mixed/features.csv.gz` is deliberately not
used. It is not a transaction-time feature stream and contains `u_sar`, which
is target-derived account context.

## Frozen comparison

- **event-time v1:** saved model and threshold, legacy 7-day graph window.
- **event-time v3:** saved model and fallback threshold, corrected 24-hour
  pre-timestamp-group features with distinct active-peer degrees.
- **two-signal rules:** existing per-account gate; a transaction enters the
  queue only when either endpoint has at least two rule signals.
- **one-signal counterfactual:** a transaction enters with any existing
  pre-group fan-in, fan-out, or pass-through signal.
- **motif-focused signals:** one-signal candidates, with bounded temporal
  cycle/chain reason codes ranked ahead of pass-through and fan-degree codes.

All feature generation uses the project's Go event-time implementation, with
same-timestamp isolation. ML inputs are exactly the 12 saved feature columns;
timestamp, source row, transaction/account/alert identifiers, typology, and SAR
label are excluded. Model weights and saved thresholds are read-only.

For daily capacity analysis, candidates are grouped into connected review
cases within each UTC day by transitive sharing of a sender with sender or a
receiver with receiver. Each case is ranked by its highest label-free score;
ties go to the earliest detection time, then source row, then stable event
position. Budgets are 50, 100, 250, 500, 1,000, and 5,000 cases per UTC day.
The model capacity views rank all transactions; these are retrospective
workload comparisons and do not create an alert threshold.

After case selection is frozen, metrics include transaction precision/recall,
average precision, alert/ring any-transaction coverage, full ring coverage,
per-pattern-type recall, Wilson precision intervals, case size, and the number
of alert IDs that span multiple review days. Pattern labels never affect case
selection or ranking.

## Current result

The completed report is in
[`results/run_20261106/report.md`](results/run_20261106/report.md), with the
machine-readable report, daily workload, pattern coverage, threshold metrics,
SVG charts, and hash ledger beside it. The external result is
research-only: both frozen thresholds emitted zero AMLSim candidates; the
two-signal rule emitted no candidates; and the bounded temporal detector found
no cycle/chain reason codes on this archive. The v1/v3 score rankings did
recover injected pattern transactions under capacity ranking, but selected
case precision is low and well below UPIShield's release gate. Keep every
release `manual_review_only`.

At the 50-case/day budget, v3 recovered 67.16% of labeled pattern transactions
at 1.35% transaction precision. At 100 cases/day it recovered 90.21% at 0.92%
precision; at 250 cases/day it reached all injected pattern transactions but
precision fell to 0.41%. These are post-hoc capacity rankings, not threshold
metrics or a deployment recommendation. Both saved thresholds generated zero
candidates on this dataset. The full report includes all methods and budgets.

The 100 injected patterns span 9–29 days between their first and last labeled
transactions (20 days median). UPIShield's temporal cycle/chain search is
bounded to 24 hours and five hops, so it cannot reconstruct these full AMLSim
structures as single paths. This mismatch helps explain the zero cycle/chain
signals; it is not evidence that the benchmark contains no cycles.

The primary and independent reproduction runs matched byte-for-byte on 16
artifacts, including both feature and mapping CSVs, candidate signals, all
coverage/workload tables, the row-level score file, and the final report. See
[`results/run_20261106/determinism_check.json`](results/run_20261106/determinism_check.json).

AMLSim is synthetic and this archive contains only cycles, scatter-gather, and
gather-scatter labels. These results test transfer across synthetic generators;
they do not establish real-world AML performance or provide fresh independent
confirmation. The benchmark's alert recipes and generator-specific amounts may
also make it easier or harder than naturally observed fraud.

## Reproduce

Download the pinned archive from the official AMLSim bank-data share:

```sh
mkdir -p event_time_v3/causal_transaction_attribute_ablation/amlsim_cross_generator/input
curl -fL 'https://www.dropbox.com/sh/l3grpumqfgbxqak/AAAj0fIjtJI6n9fdIBy2V7Lia/banks/v2.1?dl=1' \
  -o event_time_v3/causal_transaction_attribute_ablation/amlsim_cross_generator/input/amlsim_banks_v2.1.zip
shasum -a 256 event_time_v3/causal_transaction_attribute_ablation/amlsim_cross_generator/input/amlsim_banks_v2.1.zip
```

Run in a new output folder; existing runs are never overwritten:

```sh
venv/bin/python event_time_v3/causal_transaction_attribute_ablation/amlsim_cross_generator/run_study.py \
  --archive event_time_v3/causal_transaction_attribute_ablation/amlsim_cross_generator/input/amlsim_banks_v2.1.zip \
  --out-dir event_time_v3/causal_transaction_attribute_ablation/amlsim_cross_generator/results/reproduction_01
```

Focused checks:

```sh
go test ./event_time_v3/causal_transaction_attribute_ablation/amlsim_cross_generator/cmd/amlsimcross
PYTHONDONTWRITEBYTECODE=1 venv/bin/python -m unittest discover \
  -s event_time_v3/causal_transaction_attribute_ablation/amlsim_cross_generator \
  -p 'test_*.py' -v
```

The zip/tar inputs and per-row output table are ignored by Git. The compact
reports, summary CSVs, source, charts, and hash ledger are the reviewable
deliverables. See the report's ledger for hashes of the frozen models,
thresholds, and protected project artifacts.

## Source

- [IBM AMLSim repository](https://github.com/IBM/AMLSim)
- [IBM AML data project](https://github.com/IBM/AML-Data)
- [AMLSim data schema](https://github.com/IBM/AMLSim/wiki/Data-Schema-for-Input-Parameters-and-Generated-Data-Set)
- [AMLSim paper](https://arxiv.org/abs/1812.00076)

Use the dataset attribution guidance in the upstream AMLSim repository for
research or publication.
