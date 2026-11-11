package main

import (
	"bufio"
	"bytes"
	"context"
	"encoding/csv"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"

	"upishield/internal/flagreplay"
	"upishield/internal/flags"
)

func validPayload() string {
	return `{"account_id":"42","event_timestamp":1700000000,"detection_timestamp":1700000000,"amount":125.5,"model_score":0.82,"reason_codes":["FANIN_3","ML_RULE_HIT"]}`
}

func request(t *testing.T, server *Server, method, path, body string) *httptest.ResponseRecorder {
	t.Helper()
	recorder := httptest.NewRecorder()
	req := httptest.NewRequest(method, path, strings.NewReader(body))
	if body != "" {
		req.Header.Set("Content-Type", "application/json")
	}
	server.Handler().ServeHTTP(recorder, req)
	return recorder
}

func TestInMemoryFallbackAndHealth(t *testing.T) {
	server := NewServer(nil, nil)
	recorder := request(t, server, http.MethodGet, "/health", "")
	var payload map[string]any
	if err := json.NewDecoder(recorder.Body).Decode(&payload); err != nil {
		t.Fatal(err)
	}
	if payload["store"] != "memory" || payload["status"] != "ok" || payload["automated_actions_allowed"] != false {
		t.Fatalf("health=%v", payload)
	}
}

func TestDashboardAndStaticAssets(t *testing.T) {
	server := NewServer(nil, nil)
	page := request(t, server, http.MethodGet, "/", "")
	if page.Code != http.StatusOK || !strings.Contains(page.Body.String(), "Manual review only") || !strings.Contains(page.Body.String(), `id="backend-status"`) {
		t.Fatalf("dashboard status/body=%d/%q", page.Code, page.Body.String())
	}
	app := request(t, server, http.MethodGet, "/static/app.js", "")
	if app.Code != http.StatusOK || !strings.Contains(app.Body.String(), `health.automated_actions_allowed === false`) || !strings.Contains(app.Body.String(), `Redis-backed candidate store`) {
		t.Fatalf("dashboard script status/body=%d/%q", app.Code, app.Body.String())
	}
	style := request(t, server, http.MethodGet, "/static/style.css", "")
	if style.Code != http.StatusOK || !strings.Contains(style.Body.String(), "prefers-reduced-motion") {
		t.Fatalf("style status/body=%d", style.Code)
	}
}

func TestPostValidationAndSafeDecision(t *testing.T) {
	server := NewServer(nil, nil)
	recorder := request(t, server, http.MethodPost, "/api/flags", validPayload())
	if recorder.Code != http.StatusAccepted {
		t.Fatalf("valid status=%d", recorder.Code)
	}
	var accepted map[string]any
	if err := json.NewDecoder(recorder.Body).Decode(&accepted); err != nil {
		t.Fatal(err)
	}
	flagPayload := accepted["flag"].(map[string]any)
	if flagPayload["decision"] != "manual_review_candidate" || flagPayload["release_status"] != flags.ManualReviewOnly {
		t.Fatalf("safe output=%v", flagPayload)
	}
	recorder = request(t, server, http.MethodPost, "/api/flags", `{"account_id":"43","event_timestamp":1700000000,"detection_timestamp":1700000000,"amount":10,"reason_codes":["RULE"],"decision":"high_precision_candidate"}`)
	if recorder.Code != http.StatusForbidden {
		t.Fatalf("decision status=%d", recorder.Code)
	}
	recorder = request(t, server, http.MethodPost, "/api/flags", `{"account_id":"44","event_timestamp":1700000000,"detection_timestamp":1700000000,"amount":10,"reason_codes":[]}`)
	if recorder.Code != http.StatusBadRequest {
		t.Fatalf("invalid status=%d", recorder.Code)
	}
}

type captureSSEWriter struct {
	mu     sync.Mutex
	header http.Header
	body   bytes.Buffer
	writes chan struct{}
	status int
}

func newCaptureSSEWriter() *captureSSEWriter {
	return &captureSSEWriter{header: make(http.Header), writes: make(chan struct{}, 32)}
}
func (w *captureSSEWriter) Header() http.Header    { return w.header }
func (w *captureSSEWriter) WriteHeader(status int) { w.status = status }
func (w *captureSSEWriter) Write(data []byte) (int, error) {
	w.mu.Lock()
	defer w.mu.Unlock()
	n, err := w.body.Write(data)
	select {
	case w.writes <- struct{}{}:
	default:
	}
	return n, err
}
func (w *captureSSEWriter) Flush() {
	select {
	case w.writes <- struct{}{}:
	default:
	}
}
func (w *captureSSEWriter) String() string { w.mu.Lock(); defer w.mu.Unlock(); return w.body.String() }

func TestSSEHeadersAndFlagDelivery(t *testing.T) {
	server := NewServer(nil, nil)
	writer := newCaptureSSEWriter()
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	request := httptest.NewRequest(http.MethodGet, "/events", nil).WithContext(ctx)
	done := make(chan struct{})
	go func() { server.Handler().ServeHTTP(writer, request); close(done) }()
	select {
	case <-writer.writes:
	case <-time.After(time.Second):
		t.Fatal("SSE headers were not flushed")
	}
	if writer.Header().Get("Content-Type") != "text/event-stream" {
		t.Fatalf("content-type=%q", writer.Header().Get("Content-Type"))
	}
	for i := 0; i < 20 && !strings.Contains(writer.String(), "retry:"); i++ {
		select {
		case <-writer.writes:
		case <-time.After(10 * time.Millisecond):
		}
	}
	if !strings.Contains(writer.String(), "retry:") {
		t.Fatal("SSE retry instruction missing")
	}
	input := flags.IncomingFlag{AccountID: "42", EventTimestamp: 1700000000, DetectionTimestamp: 1700000000, Amount: 1, ReasonCodes: []string{"RULE"}}
	if _, err := server.Ingest(input); err != nil {
		t.Fatal(err)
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
	cancel()
	select {
	case <-done:
	case <-time.After(time.Second):
		t.Fatal("SSE handler did not close")
	}
}

func TestRecentFlagsAndBoundedHistory(t *testing.T) {
	store := flags.NewStore(2)
	server := NewServer(store, flags.NewHub(4))
	for _, account := range []string{"1", "2", "3"} {
		body := strings.Replace(validPayload(), "\"42\"", "\""+account+"\"", 1)
		recorder := request(t, server, http.MethodPost, "/api/flags", body)
		if recorder.Code != http.StatusAccepted {
			t.Fatalf("post=%d", recorder.Code)
		}
	}
	recorder := request(t, server, http.MethodGet, "/api/flags?limit=2", "")
	var payload struct {
		Flags []flags.Candidate `json:"flags"`
	}
	if err := json.NewDecoder(recorder.Body).Decode(&payload); err != nil {
		t.Fatal(err)
	}
	if len(payload.Flags) != 2 || payload.Flags[0].AccountID != "3" || payload.Flags[1].AccountID != "2" {
		t.Fatalf("recent=%v", payload.Flags)
	}
	if store.Dropped() != 1 {
		t.Fatalf("dropped=%d", store.Dropped())
	}
}

type handlerTransport struct{ handler http.Handler }

func (t handlerTransport) RoundTrip(request *http.Request) (*http.Response, error) {
	recorder := httptest.NewRecorder()
	t.handler.ServeHTTP(recorder, request)
	return recorder.Result(), nil
}

func TestReplayPostsToHTTPServer(t *testing.T) {
	server := NewServer(nil, nil)
	path := filepath.Join(t.TempDir(), "flags.csv")
	file, err := os.Create(path)
	if err != nil {
		t.Fatal(err)
	}
	writer := csv.NewWriter(file)
	_ = writer.Write(flagreplay.Header)
	_ = writer.Write([]string{"7", "1700000000", "1700000000", "1700000000", "77", "1", "2", "12.5", "FANIN_3", "0"})
	writer.Flush()
	_ = file.Close()
	client := &http.Client{Transport: handlerTransport{handler: server.Handler()}}
	stats, err := flagreplay.Run(context.Background(), flagreplay.Config{InputPath: path, APIBaseURL: "http://in-process", Rate: 0, HTTPClient: client})
	if err != nil {
		t.Fatal(err)
	}
	if stats.Posted != 1 || stats.Accepted != 1 || stats.Rejected != 0 || stats.Failed != 0 {
		t.Fatalf("stats=%+v", stats)
	}
}

func TestRiskCompatibilityAndNoAutomaticActionPath(t *testing.T) {
	server := NewServer(nil, nil)
	if recorder := request(t, server, http.MethodPost, "/api/flags", validPayload()); recorder.Code != http.StatusAccepted {
		t.Fatalf("post=%d", recorder.Code)
	}
	recorder := request(t, server, http.MethodGet, "/risk/42", "")
	var payload map[string]any
	if err := json.NewDecoder(recorder.Body).Decode(&payload); err != nil {
		t.Fatal(err)
	}
	if payload["flagged"] != true || payload["decision"] != "manual_review_candidate" || payload["release_status"] != flags.ManualReviewOnly {
		t.Fatalf("risk=%v", payload)
	}
	recorder = request(t, server, http.MethodPost, "/api/flags", `{"account_id":"45","event_timestamp":1700000000,"detection_timestamp":1700000000,"amount":10,"reason_codes":["RULE"],"release_status":"high_precision"}`)
	if recorder.Code != http.StatusBadRequest {
		t.Fatalf("release status=%d", recorder.Code)
	}
}

func TestSSEReaderFormat(t *testing.T) {
	reader := bufio.NewReader(strings.NewReader("event: flag\ndata: {}\n\n"))
	line, err := reader.ReadString('\n')
	if err != nil || line != "event: flag\n" {
		t.Fatalf("line=%q err=%v", line, err)
	}
}

func TestUnavailableRedisAtStartupSelectsMemory(t *testing.T) {
	store, redisStore, err := configuredStore(context.Background(), "127.0.0.1:1", time.Second, 8)
	if err == nil {
		t.Fatal("expected unavailable Redis startup error")
	}
	if redisStore != nil || store.Backend() != "memory" {
		t.Fatalf("store=%q redis=%v, want memory without Redis client", store.Backend(), redisStore)
	}
}
