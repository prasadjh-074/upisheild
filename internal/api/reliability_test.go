package api

import (
	"bufio"
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"upishield/internal/flags"
	"upishield/internal/testsupport"
)

func TestHTTPReconnectReplayStableIDsAndExplicitGap(t *testing.T) {
	h := flags.NewHubWithRetention(4, 2, time.Hour)
	s := NewServer(nil, h)
	srv := testsupport.StartHTTPServer(t, s.Handler())
	input := flags.IncomingFlag{AccountID: "42", EventTimestamp: 1700000000, DetectionTimestamp: 1700000000, Amount: 5, ReasonCodes: []string{"FANIN_3"}}
	s.Ingest(input)
	cursor := h.Cursor()
	s.Ingest(input)
	s.Ingest(input)
	ctx, cancel := context.WithTimeout(context.Background(), time.Second)
	defer cancel()
	req, _ := http.NewRequestWithContext(ctx, "GET", srv.URL+"/events", nil)
	req.Header.Set("Last-Event-ID", cursor)
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatal(err)
	}
	defer resp.Body.Close()
	scanner := bufio.NewScanner(resp.Body)
	var ids []string
	for scanner.Scan() {
		line := scanner.Text()
		if strings.HasPrefix(line, "id: ") {
			ids = append(ids, strings.TrimPrefix(line, "id: "))
		}
		if len(ids) == 2 && strings.HasPrefix(line, "data: ") {
			break
		}
	}
	if len(ids) != 2 || ids[0] == ids[1] || ids[0] == cursor {
		t.Fatalf("bad replay %v", ids)
	}
	s.Ingest(input)
	s.Ingest(input)
	req, _ = http.NewRequestWithContext(ctx, "GET", srv.URL+"/events", nil)
	req.Header.Set("Last-Event-ID", cursor)
	gap, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatal(err)
	}
	defer gap.Body.Close()
	g := bufio.NewScanner(gap.Body)
	reset := false
	for g.Scan() {
		if g.Text() == "event: reset" {
			reset = true
		}
	}
	if !reset {
		t.Fatal("expired replay cursor concealed")
	}
}
func TestSnapshotCursorAndExpiredFlags(t *testing.T) {
	m := flags.NewStoreWithTTL(8, 10*time.Millisecond)
	s := NewServer(m, nil)
	s.Ingest(flags.IncomingFlag{AccountID: "42", DetectionTimestamp: 1, ReasonCodes: []string{"RULE"}})
	time.Sleep(20 * time.Millisecond)
	rec := httptest.NewRecorder()
	s.Handler().ServeHTTP(rec, httptest.NewRequest("GET", "/api/flags", nil))
	var snapshot struct {
		Flags  []flags.Candidate `json:"flags"`
		Cursor string            `json:"cursor"`
	}
	if err := json.Unmarshal(rec.Body.Bytes(), &snapshot); err != nil {
		t.Fatal(err)
	}
	if len(snapshot.Flags) != 0 || snapshot.Cursor == "" {
		t.Fatal("bad expiry snapshot")
	}
}

func TestExpiredRetainedEventIsNotReplayedAsActive(t *testing.T) {
	h := flags.NewHub(4)
	s := NewServer(nil, h)
	cursor := h.Cursor()
	h.Publish(flags.Candidate{ID: 1, AccountID: "41", ExpiresAt: time.Now().Add(-time.Second)})
	s.Ingest(flags.IncomingFlag{AccountID: "42", DetectionTimestamp: 1, ReasonCodes: []string{"RULE"}})
	ctx, cancel := context.WithCancel(context.Background())
	cancel() // The handler writes retained events before waiting for live events.
	request := httptest.NewRequestWithContext(ctx, http.MethodGet, "/events", nil)
	request.Header.Set("Last-Event-ID", cursor)
	response := httptest.NewRecorder()
	s.Handler().ServeHTTP(response, request)
	if response.Code != http.StatusOK {
		t.Fatalf("status=%d body=%s", response.Code, response.Body.String())
	}
	scanner := bufio.NewScanner(response.Body)
	for scanner.Scan() {
		if strings.HasPrefix(scanner.Text(), "data: ") {
			var e flags.Event
			if err := json.Unmarshal([]byte(strings.TrimPrefix(scanner.Text(), "data: ")), &e); err != nil {
				t.Fatal(err)
			}
			if e.Flag.AccountID != "42" {
				t.Fatal("expired retained event shown active")
			}
			return
		}
	}
	t.Fatal("no active event")
}
