# Phase 2 — Shared event-time graph features

The same graph replay produced 33 predictors per transaction on IBM HI-Small and SAML-D v2. Full replays from each pinned source reproduced the feature matrix, row index, schema and manifest byte for byte.

| Source | Feature rows | Accounts | Timestamp groups | Max rows in one group |
| --- | ---: | ---: | ---: | ---: |
| IBM HI-Small | 5,078,345 | 515,088 | 15,018 | 11,193 |
| SAML-D v2 | 9,504,852 | 855,460 | 7,753,911 | 8 |

## Feature contract

The 1-hour, 6-hour and 24-hour windows each produce inbound and outbound transfer counts, inbound and outbound distinct-counterparty counts, and seconds since prior activity for the sender and receiver. Each window also counts earlier transfers in the same directed sender–receiver pair. With no prior activity in a window, the recency value is `-1`. A self-transfer contributes inbound, outbound and directed-pair activity. It contributes zero distinct counterparties.

For a transaction at time `t`, the graph covers `[t - window, t)`. The replay expires old edges, emits every row at `t` from the same pre-group state, then inserts the timestamp group. Original source-row position breaks ties deterministically. IBM uses the exact bank and account pair as its graph identity. SAML-D uses the exact account ID. Both synthetic clocks are interpreted as UTC.

The predictor matrix uses prior graph counts and lags. It excludes account IDs, raw timestamps, amounts, currency, payment method, labels and typology. The separate row index records time, original source-row position and payment method for alignment and subgroup reporting. Card methods stay distinct.

The writers create a fresh private directory and publish the manifest after closing both binary data files. The [schema](phase2_feature_schema.json) specifies the byte layout and exact predictor order. The [verification record](phase2_verification.json) includes hashes, split lineage and the bundle manifests.

## Verification

- The repository Go suite and all five focused tests passed. Coverage includes timestamp-group isolation, future-event noninterference, exact expiry, repeated counterparties, a direct history-scan reference, source adapter and label isolation, deterministic output and overwrite refusal.
- The bundle verifier checked all 14,583,197 index rows and all feature values for valid ranges, within-window and cross-window consistency, record order, and empty prehistory for the first timestamp group. It also checks dimensions and SHA-256 hashes.
- All 5,078,345 IBM event-time positions map to the same timestamps and original data rows as the existing ordered mapping. Train is `[0, 3046861)`, validation is `[3046861, 4062781)`, and previously examined history is `[4062781, 5078345)`. All three splits respect timestamp groups.
- The SAML-D row order and payment-method counts reconcile with the [Phase 1 audit](phase1_data_audit.json). Its 49,915 warmup rows remain history. The fixed evaluation interval contains 9,454,937 rows, from October 9, 2022 00:00:00 through August 23, 2023 10:57:12 UTC.
- The frozen model artifacts and thresholds match the protocol lock. All four releases remain `manual_review_only` with automated actions disabled.

The dataset clocks produce different pre-group histories. IBM has minute-resolution timestamps and groups of up to 11,193 transfers. SAML-D has second-resolution timestamps and groups of up to eight transfers. This phase establishes a common feature contract and reproducible extraction. Detection accuracy and portability are evaluated in Phase 4.

## Reproduce locally

Run from the repository root with Go and Python 3.11 or later with NumPy. The working directory from `mktemp` keeps the reproduction separate from existing bundles.

```sh
phase2_run="$(mktemp -d "${TMPDIR:-/tmp}/upishield-shared.XXXXXX")"
samld_zip="$HOME/Library/Caches/UPIShield/SAML-D/v2/SAML-D-v2.zip"

go test -buildvcs=false -count=1 -v ./experimental/samldtransfer/...
go build -buildvcs=false -o "$phase2_run/sharedgraph" ./experimental/samldtransfer/cmd/sharedgraph

"$phase2_run/sharedgraph" \
  -dataset ibm-hi-small -input HI-Small_Trans.csv \
  -csv-sha256 b19d39f515523373f991b689c07e11e7b0b95c17a2c27a87d91584ae16c5b040 \
  -rows 5078345 -out-dir "$phase2_run/ibm-hi-small"

"$phase2_run/sharedgraph" \
  -dataset saml-d-v2 -input "$samld_zip" \
  -archive-sha256 7fff01cf6f8ed5f079489f4eb83e4cd6cbf0c12f4015363c1a978ccc7319406c \
  -csv-sha256 5b71ce2ea7b47fe6f19da1aa151776b04ec74560a852c2c077df91d20b8b4ef9 \
  -rows 9504852 -out-dir "$phase2_run/saml-d-v2"

python3 experimental/samldtransfer/verify_bundle.py \
  "$phase2_run/ibm-hi-small" "$phase2_run/saml-d-v2" \
  --out "$phase2_run/verified.json"
```

The verified feature bundles are under `~/Library/Caches/UPIShield/SAML-D/shared-graph-v1/`. Phase 3 can use the IBM train and validation rows to fit and lock the experimental baseline and model. SAML-D transaction labels are reserved for the cross-generator evaluation.
