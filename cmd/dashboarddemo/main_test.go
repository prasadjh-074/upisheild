package main

import (
	"context"
	"encoding/csv"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"upishield/internal/api"
	"upishield/internal/flagreplay"
	"upishield/internal/flags"
)

type localHandlerTransport struct{ handler http.Handler }

func (t localHandlerTransport) RoundTrip(request *http.Request) (*http.Response, error) {
	recorder := httptest.NewRecorder()
	t.handler.ServeHTTP(recorder, request)
	return recorder.Result(), nil
}

func TestReadinessCompletesBeforeReplay(t *testing.T) {
	server := api.NewServer(nil, nil)
	client := &http.Client{Transport: localHandlerTransport{handler: server.Handler()}}
	ctx, cancel := context.WithTimeout(context.Background(), time.Second)
	defer cancel()
	if err := waitForReadyWithClient(ctx, "http://in-process/health", client); err != nil {
		t.Fatal(err)
	}
	if serverResult := server.Handler(); serverResult == nil {
		t.Fatal("nil handler after readiness")
	}
}

func TestSeededDemoCandidateReachesSSEHub(t *testing.T) {
	hub := flags.NewHub(4)
	server := api.NewServer(flags.NewStore(4), hub)
	subscriber := hub.Subscribe()
	defer subscriber.Close()
	if _, err := server.Ingest(seedCandidate(time.Unix(1700000000, 0))); err != nil {
		t.Fatal(err)
	}
	select {
	case event := <-subscriber.Events:
		if event.Type != "flag" || event.Flag.AccountID != "424242" || event.Flag.ReleaseStatus != flags.ManualReviewOnly {
			t.Fatalf("event=%+v", event)
		}
	case <-time.After(time.Second):
		t.Fatal("seed candidate did not reach SSE hub")
	}
}

func TestCSVReplayReachesInMemoryStore(t *testing.T) {
	store := flags.NewStore(4)
	server := api.NewServer(store, flags.NewHub(4))
	path := filepath.Join(t.TempDir(), "flags.csv")
	file, err := os.Create(path)
	if err != nil {
		t.Fatal(err)
	}
	writer := csv.NewWriter(file)
	_ = writer.Write(flagreplay.Header)
	_ = writer.Write([]string{"9", "1700000000", "1700000000", "1700000000", "99", "1", "2", "40.25", "CHAIN_3", "0"})
	writer.Flush()
	_ = file.Close()
	stats, err := flagreplay.Replay(context.Background(), path, 0, 0, func(_ context.Context, input flags.IncomingFlag) error { _, err := server.Ingest(input); return err })
	if err != nil {
		t.Fatal(err)
	}
	if stats.Posted != 1 || stats.Accepted != 1 || store.Len() != 1 {
		t.Fatalf("stats=%+v store=%d", stats, store.Len())
	}
}

func TestInvalidCSVFailsClearly(t *testing.T) {
	path := filepath.Join(t.TempDir(), "invalid.csv")
	file, err := os.Create(path)
	if err != nil {
		t.Fatal(err)
	}
	writer := csv.NewWriter(file)
	_ = writer.Write(flagreplay.Header)
	_ = writer.Write([]string{"9", "1700000000", "1700000000", "1700000000", "99", "1", "2", "not-a-number", "CHAIN_3", "0"})
	writer.Flush()
	_ = file.Close()
	_, err = flagreplay.Replay(context.Background(), path, 0, 0, func(context.Context, flags.IncomingFlag) error { return nil })
	if err == nil || !strings.Contains(err.Error(), "invalid candidate row") {
		t.Fatalf("err=%v", err)
	}
}

func TestGracefulShutdownReturns(t *testing.T) {
	done := make(chan error, 1)
	done <- http.ErrServerClosed
	shutdown(&http.Server{}, done)
}
