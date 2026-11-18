# Reproduction (no training or deployment)

1. Open Terminal and enter the project directory:

```bash
cd /Users/prasadhemadri99/Desktop/upisheild
```

2. Run regressions and compile the existing simulator with the raw-ledger adapter:

```bash
GOCACHE=/tmp/upisheild-go-cache go test -count=1 ./...
GOCACHE=/tmp/upisheild-go-cache go test -race -count=1 ./internal/graph ./internal/detectors ./internal/batchsim
go build -o /tmp/upishield-core-phase1-batchsim-20261111 ./cmd/batchsim
```

3. Choose a **new output directory**, then replay. Existing flag/metrics paths are refused:

```bash
mkdir -p reports/final_completion/phase1/reproduction_new
/usr/bin/time -l -o reports/final_completion/phase1/reproduction_new/native_resources.txt   /tmp/upishield-core-phase1-batchsim-20261111   -mapping event_time/ordered_transactions.csv   -raw-input HI-Small_Trans.csv   -out-dir reports/final_completion/phase1/reproduction_new   -graph-window-seconds 86400
```

The original raw CSV and existing ordered mapping must be supplied locally; neither is regenerated. Currency mode rejects row misalignment, duplicate source positions, unsorted input, invalid labels/money and unsupported graph windows. Flags preserve original10 columns plus PaymentCurrency,AmountReceived,ReceivingCurrency,AccountStateCurrency. Amount is the recorded paid amount; account-state currency identifies the local graph, not an FX-converted amount. These are manual-review candidates only.

4. Read `currency_metrics.json` in that new directory. Compare per-currency maps; never add all currencies into a rupee total. Do not confuse process runtime, availability delay and laundering-onset time-to-flag.

5. To regenerate these reports after the two official runs and test logs exist:

```bash
venv/bin/python reports/final_completion/phase1/build_reports.py
```

The script verifies the preserved artifact hashes, two complete runs, exact pattern joins, test logs and release policy before writing reports. It trains nothing. Large CSV evidence directories are ignored locally; the JSON summaries, source and report evidence can be reviewed without raw datasets or weights. No Git commit/push was performed.
