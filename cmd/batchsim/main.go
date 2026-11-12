package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"path/filepath"

	"upishield/internal/batchsim"
)

const readme = `# M6 batch simulator

This replay compares streaming, daily batch, and weekly batch availability over
the same event-time ordered mapping and the same rolling graph rules (fan-in,
fan-out, pass-through, cycle, and chain). It does not load or tune either
LightGBM model.

The mapping is processed in timestamp/source-row order. Every equal-timestamp
group is detected from the graph state before that group and is then applied as
a whole, so same-timestamp rows cannot affect one another. The rolling graph is
continuous across batch boundaries and uses a 24-hour window.

Streaming flags are available at their detection timestamp. Daily batch flags
are available at the exclusive close of their fixed UTC 24-hour interval:
` + "`[floor(timestamp/86400)*86400, next boundary)`" + `.

Weekly batch flags are available at the exclusive close of their fixed UTC
calendar week, Monday 00:00 UTC through the next Monday 00:00 UTC. The rolling
24-hour graph is continuous across week boundaries. If the dataset ends during
a week, the final partial week's candidates are still emitted with availability
at the following Monday boundary.

` + "`weekly_batch_metrics.json`" + ` reports comparable candidate and transaction metrics for all three modes, escaped labelled
amount, account time-to-flag, reason counts, runtime, and availability delay.
M6 candidates are deterministic binary rule flags, so AUPRC is not applicable;
ML scores are supplemental to other pipelines and are intentionally excluded.
All outputs are new artifacts under ` + "`event_time/m6/`" + ` and are created
without overwriting existing files.
`

func main() {
	mapping := flag.String("mapping", "event_time/ordered_transactions.csv", "timestamp/source-row ordered transaction mapping")
	rawInput := flag.String("raw-input", "", "original 11-column ledger; enables verified currency-separated 24h mode")
	outDir := flag.String("out-dir", "event_time/m6", "new M6 output directory")
	window := flag.Int64("graph-window-seconds", batchsim.DefaultGraphWindowSeconds, "rolling graph window")
	maxAccounts := flag.Int("max-accounts", batchsim.DefaultMaxAccounts, "graph account capacity")
	flag.Parse()
	if err := os.MkdirAll(*outDir, 0o755); err != nil {
		fail(err)
	}
	config := batchsim.Config{
		MappingPath:          *mapping,
		RawInputPath:         *rawInput,
		StreamingFlagsPath:   filepath.Join(*outDir, "streaming_flags.csv"),
		DailyBatchFlagsPath:  filepath.Join(*outDir, "daily_batch_flags.csv"),
		WeeklyBatchFlagsPath: filepath.Join(*outDir, "weekly_batch_flags.csv"),
		GraphWindowSeconds:   *window,
		MaxAccounts:          *maxAccounts,
	}
	if *rawInput != "" {
		measured, err := batchsim.RunCurrency(config)
		if err != nil {
			fail(err)
		}
		if err = batchsim.WriteCurrencyMetrics(filepath.Join(*outDir, "currency_metrics.json"), measured); err != nil {
			fail(err)
		}
		encoded, _ := json.MarshalIndent(measured, "", "  ")
		fmt.Printf("Currency-aware M6 complete:\n%s\n", encoded)
		return
	}
	_, streamErr := os.Stat(config.StreamingFlagsPath)
	_, dailyErr := os.Stat(config.DailyBatchFlagsPath)
	var metrics batchsim.Metrics
	var err error
	if streamErr == nil && dailyErr == nil {
		metrics, err = batchsim.RunWeekly(config)
	} else {
		metrics, err = batchsim.Run(config)
	}
	if err != nil {
		fail(err)
	}
	if err := batchsim.WriteMetrics(filepath.Join(*outDir, "weekly_batch_metrics.json"), metrics); err != nil {
		fail(err)
	}
	readmePath := filepath.Join(*outDir, "README.md")
	if _, statErr := os.Stat(readmePath); os.IsNotExist(statErr) {
		file, err := os.OpenFile(readmePath, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o644)
		if err != nil {
			fail(err)
		}
		if _, err := file.WriteString(readme); err != nil {
			_ = file.Close()
			fail(err)
		}
		if err := file.Close(); err != nil {
			fail(err)
		}
	} else if statErr != nil {
		fail(statErr)
	}
	encoded, _ := json.MarshalIndent(metrics, "", "  ")
	fmt.Printf("M6 replay complete: rows=%d groups=%d\n%s\n", metrics.RowsProcessed, metrics.TimestampGroups, encoded)
}

func fail(err error) { fmt.Fprintln(os.Stderr, "batchsim:", err); os.Exit(1) }
