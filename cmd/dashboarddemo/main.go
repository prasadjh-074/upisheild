package main

import (
	"context"
	"errors"
	"flag"
	"fmt"
	"net"
	"net/http"
	"os"
	"os/signal"
	"strings"
	"syscall"
	"time"

	"upishield/internal/api"
	"upishield/internal/flagreplay"
	"upishield/internal/flags"
)

func main() {
	addr := flag.String("addr", "127.0.0.1:8080", "loopback listen address")
	input := flag.String("input", "", "existing M6 candidate CSV; omit when using -seed")
	rate := flag.Float64("rate", 5, "candidates per second; 0 sends as fast as possible")
	seed := flag.Bool("seed", false, "publish one built-in demo candidate when no CSV is supplied")
	flag.Parse()
	if *rate < 0 {
		fail(fmt.Errorf("rate cannot be negative"))
	}
	if *input == "" && !*seed {
		fail(fmt.Errorf("provide -input or -seed"))
	}

	listener, err := net.Listen("tcp", *addr)
	if err != nil {
		fail(fmt.Errorf("cannot listen on %s; the port may be in use or local listeners may be blocked: %w", *addr, err))
	}
	app := api.NewServer(nil, nil)
	httpServer := &http.Server{Handler: app.Handler()}
	serveReady := make(chan struct{})
	serveDone := make(chan error, 1)
	go func() { close(serveReady); serveDone <- httpServer.Serve(listener) }()
	<-serveReady
	url := "http://" + listener.Addr().String() + "/"
	startupContext, cancelStartup := context.WithTimeout(context.Background(), 5*time.Second)
	if err := waitForReady(startupContext, strings.TrimRight(url, "/")+"/health"); err != nil {
		cancelStartup()
		shutdown(httpServer, serveDone)
		fail(err)
	}
	cancelStartup()
	fmt.Printf("Dashboard: %s\n", url)
	fmt.Println("Release state: manual_review_only; automated actions disabled")

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	var stats flagreplay.Stats
	if *input != "" {
		stats, err = flagreplay.Replay(ctx, *input, *rate, 0, func(_ context.Context, input flags.IncomingFlag) error {
			_, err := app.Ingest(input)
			return err
		})
	} else {
		_, err = app.Ingest(seedCandidate(time.Now()))
		stats.Posted, stats.Accepted = 1, 1
	}
	if err != nil && !errors.Is(err, context.Canceled) {
		fmt.Fprintf(os.Stderr, "dashboarddemo: replay stopped: %v\n", err)
		shutdown(httpServer, serveDone)
		os.Exit(1)
	}
	if *input != "" {
		fmt.Printf("Replay complete: posted=%d accepted=%d rejected=%d failed=%d\n", stats.Posted, stats.Accepted, stats.Rejected, stats.Failed)
	}
	fmt.Println("Dashboard remains available. Press Ctrl+C to stop.")
	<-ctx.Done()
	shutdown(httpServer, serveDone)
}

func seedCandidate(now time.Time) flags.IncomingFlag {
	timestamp := now.Unix()
	return flags.IncomingFlag{SourceRowPosition: nil, EventTimestamp: timestamp, DetectionTimestamp: timestamp, AccountID: "424242", FromID: "1001", ToID: "2002", Amount: 2500, ModelScore: floatPtr(.84), ReasonCodes: []string{"DEMO_STREAM", "ML_RULE_HIT"}}
}

func floatPtr(value float64) *float64 { return &value }

func waitForReady(ctx context.Context, healthURL string) error {
	return waitForReadyWithClient(ctx, healthURL, &http.Client{Timeout: 500 * time.Millisecond})
}

func waitForReadyWithClient(ctx context.Context, healthURL string, client *http.Client) error {
	for {
		request, err := http.NewRequestWithContext(ctx, http.MethodGet, healthURL, nil)
		if err == nil {
			response, requestErr := client.Do(request)
			if requestErr == nil {
				_ = response.Body.Close()
				if response.StatusCode == http.StatusOK {
					return nil
				}
			}
		}
		select {
		case <-ctx.Done():
			return fmt.Errorf("API did not become ready: %w", ctx.Err())
		case <-time.After(20 * time.Millisecond):
		}
	}
}

func shutdown(server *http.Server, done <-chan error) {
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	_ = server.Shutdown(ctx)
	select {
	case err := <-done:
		if err != nil && !errors.Is(err, http.ErrServerClosed) {
			fmt.Fprintf(os.Stderr, "dashboarddemo: server stopped: %v\n", err)
		}
	case <-ctx.Done():
	}
}

func fail(err error) {
	fmt.Fprintln(os.Stderr, "dashboarddemo:", strings.TrimSpace(err.Error()))
	os.Exit(1)
}
