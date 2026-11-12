package main

import (
	"context"
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"os/signal"
	"path/filepath"
	"syscall"

	"upishield/internal/replayer"
)

func main() {
	input := flag.String("input", replayer.DefaultInput, "timestamp-ordered transaction mapping")
	features := flag.String("features", "event_time/ml_features.csv", "event-time feature CSV used by ml policy")
	speed := flag.Float64("speed", 1, "real-time multiplier: 0 for no pacing, or 1 through 1000")
	maxEvents := flag.Int64("max-events", 0, "maximum events to process; 0 means all")
	startRow := flag.Int64("start-row", 0, "zero-based source-row offset")
	policy := flag.String("policy", "rules", "candidate policy: rules or ml")
	apiURL := flag.String("api-url", "", "optional local API base URL for asynchronous candidate delivery")
	metricsOut := flag.String("metrics-out", "event_time/benchmarks/replayer_latest.json", "new JSON metrics path")
	queueCapacity := flag.Int("queue-capacity", replayer.DefaultQueueCapacity, "bounded API delivery queue capacity")
	window := flag.Int64("graph-window-seconds", 0, "0 uses 24h for rules or historical 7d for precomputed ML; positive overrides")
	flag.Parse()
	if *maxEvents < 0 || *startRow < 0 {
		fatal("-max-events and -start-row must be non-negative")
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	m, err := replayer.Replay(ctx, replayer.Config{
		InputPath: *input, FeaturePath: *features, Speed: *speed, MaxEvents: *maxEvents,
		GraphWindowSeconds: *window, StartRow: *startRow, Policy: *policy, APIURL: *apiURL, QueueCapacity: *queueCapacity,
	})
	if err != nil {
		fatal("replay failed: %v", err)
	}
	if err := writeNewJSON(*metricsOut, m); err != nil {
		fatal("write metrics: %v", err)
	}
	b, _ := json.MarshalIndent(m, "", "  ")
	fmt.Println(string(b))
	fmt.Printf("metrics written to %s\n", *metricsOut)
}

func writeNewJSON(path string, value any) error {
	if path == "" {
		return fmt.Errorf("metrics path is empty")
	}
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return err
	}
	f, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0o644)
	if err != nil {
		return fmt.Errorf("refusing to overwrite %s: %w", path, err)
	}
	defer f.Close()
	enc := json.NewEncoder(f)
	enc.SetIndent("", "  ")
	return enc.Encode(value)
}

func fatal(format string, args ...any) {
	fmt.Fprintf(os.Stderr, format+"\n", args...)
	os.Exit(1)
}
