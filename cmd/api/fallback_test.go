package main

import (
	"context"
	"errors"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"upishield/internal/api"
	"upishield/internal/flags"
)

type alwaysFailStore struct{}

func (alwaysFailStore) Put(flags.Candidate) (flags.Candidate, error) {
	return flags.Candidate{}, errors.New("Redis unavailable")
}
func (alwaysFailStore) RecentCandidates(int) ([]flags.Candidate, error) {
	return nil, errors.New("Redis unavailable")
}
func (alwaysFailStore) CandidateForAccount(string) (flags.Candidate, bool, error) {
	return flags.Candidate{}, false, errors.New("Redis unavailable")
}
func (alwaysFailStore) Length() (int, error) { return 0, errors.New("Redis unavailable") }
func (alwaysFailStore) DroppedCount() (uint64, error) {
	return 0, errors.New("Redis unavailable")
}
func (alwaysFailStore) Backend() string { return "redis" }

func TestRedisOperationFailureFallsBackWithoutLosingSSE(t *testing.T) {
	server := api.NewServer(flags.NewResilientStore(alwaysFailStore{}, flags.NewStore(8)), flags.NewHub(8))
	writer := newCaptureSSEWriter()
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	req := httptest.NewRequest(http.MethodGet, "/events", nil).WithContext(ctx)
	done := make(chan struct{})
	go func() { server.Handler().ServeHTTP(writer, req); close(done) }()
	select {
	case <-writer.writes:
	case <-time.After(time.Second):
		t.Fatal("SSE headers were not flushed")
	}
	if recorder := request(t, server, http.MethodPost, "/api/flags", validPayload()); recorder.Code != http.StatusAccepted {
		t.Fatalf("post status=%d body=%s", recorder.Code, recorder.Body.String())
	}
	for i := 0; i < 20 && !strings.Contains(writer.String(), "event: flag"); i++ {
		select {
		case <-writer.writes:
		case <-time.After(10 * time.Millisecond):
		}
	}
	if !strings.Contains(writer.String(), "event: flag") || !strings.Contains(writer.String(), "42") {
		t.Fatalf("SSE body=%q", writer.String())
	}
	health := request(t, server, http.MethodGet, "/health", "")
	if health.Code != http.StatusOK || !strings.Contains(health.Body.String(), `"store":"memory"`) {
		t.Fatalf("fallback health status=%d body=%s", health.Code, health.Body.String())
	}
	if risk := request(t, server, http.MethodGet, "/risk/42", ""); risk.Code != http.StatusOK {
		t.Fatalf("fallback risk status=%d", risk.Code)
	}
	cancel()
	select {
	case <-done:
	case <-time.After(time.Second):
		t.Fatal("SSE handler did not close")
	}
}
