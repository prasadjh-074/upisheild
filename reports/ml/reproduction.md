# Offline ML reproduction

This branch publishes source code, tests, and dependency pins. Full replays
also require the original ledgers, graph bundles, experiment evidence, frozen
models, cutoffs, and score seals. Keep those files in private storage.

## Set up a fresh checkout

From the repository root, use Python 3.14 and the Go version in
[`go.mod`](../../go.mod). LightGBM requires your platform's OpenMP runtime.

```sh
umask 077
work_root="$HOME/upishield-ml-runs"
mkdir -p -m 700 "$work_root"
python3.14 -m venv "$work_root/test-venv"
test_python="$work_root/test-venv/bin/python"
"$test_python" -m pip install -r ml/requirements-lgbm-v4.txt
UPISHIELD_PYTHON="$test_python" bash scripts/check.sh python
go test -count=1 ./cmd/streamer ./cmd/eventtime ./experimental/samldtransfer/...
```

The two Python checks that require original published hashes or card-study
staging run when the private evidence is present. The other tests run from
the checkout alone.

## Restore private evidence in a disposable copy

Create a private scratch copy outside the checkout and restore the original
evidence, protocols, and archived card study at their original paths relative
to the repository root. Preserve the original bytes. Keep model weights,
row-level scores and ledgers in separate private input directories. Run the
following commands from the scratch copy and set each input variable to the
corresponding original artifact.

```sh
python3.14 -m venv "$work_root/replay-venv"
replay_python="$work_root/replay-venv/bin/python"
"$replay_python" -m pip install -r reports/ml/requirements-reproduction.txt
"$replay_python" scripts/verify_ml_artifacts.py \
  --samld-archive "$UPISHIELD_SAMLD_ARCHIVE" \
  --samld-bundle "$UPISHIELD_SAMLD_BUNDLE" \
  --ibm-model "$UPISHIELD_IBM_MODEL" \
  --approach-run "$UPISHIELD_APPROACH_RUN"
```

The verifier checks the code, releases, locks, and supplied data against the
original recorded digests. It exits with an error when required evidence is
missing or a digest differs. Run `scripts/verify_ml_artifacts.py --help` with
the replay interpreter for the other inputs.

To reproduce the retrospective comparison from sealed scores without
retraining, write the aggregate output to a new private path.

```sh
out=$(mktemp -d "$work_root/replay.XXXXXX")
study=reports/ml/approach_comparison_20261212
"$replay_python" "$study/compare.py" evaluate \
  --archive "$UPISHIELD_SAMLD_ARCHIVE" --bundle "$UPISHIELD_SAMLD_BUNDLE" \
  --ibm-model "$UPISHIELD_IBM_MODEL" --run "$UPISHIELD_APPROACH_RUN" \
  --out "$out/evaluation.json"
cmp "$out/evaluation.json" "$study/evaluation.json"
```

All released configurations stay manual-review-only with automated actions
disabled.
