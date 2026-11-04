package main

import (
	"context"
	"flag"
	"fmt"
	"os"
	"os/signal"
	"syscall"

	"upishield/internal/flagreplay"
)

func main() {
	input := flag.String("input", "event_time/m6/streaming_flags.csv", "existing candidate CSV")
	apiURL := flag.String("api", "http://localhost:8080", "local UPIShield API base URL")
	rate := flag.Float64("rate", 5, "events per second; 0 sends as fast as possible")
	limit := flag.Int("limit", 0, "maximum rows to post; 0 posts until EOF")
	flag.Parse()
	if *limit < 0 {
		fail(fmt.Errorf("limit cannot be negative"))
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	stats, err := flagreplay.Run(ctx, flagreplay.Config{InputPath: *input, APIBaseURL: *apiURL, Rate: *rate, Limit: *limit})
	if err != nil && ctx.Err() == nil {
		fail(err)
	}
	fmt.Printf("Replay stopped. posted=%d accepted=%d rejected=%d failed=%d\n", stats.Posted, stats.Accepted, stats.Rejected, stats.Failed)
	if stats.Failed > 0 && ctx.Err() == nil {
		os.Exit(1)
	}
}

func fail(err error) { fmt.Fprintln(os.Stderr, "flagreplay:", err); os.Exit(1) }
