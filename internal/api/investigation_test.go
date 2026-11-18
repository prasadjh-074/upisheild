package api

import (
	"context"
	"encoding/json"
	"errors"
	"net/http/httptest"
	"testing"
	"time"

	"upishield/internal/flags"
)

type networkResult struct {
	Nodes     []networkNode `json:"nodes"`
	Edges     []networkEdge `json:"edges"`
	Missing   int           `json:"missing_endpoint_candidates"`
	Omitted   int           `json:"omitted_edges"`
	Truncated bool          `json:"truncated"`
	Manual    bool          `json:"manual_review_only"`
}

func queryNetwork(t *testing.T, s *Server, path string) networkResult {
	t.Helper()
	w := httptest.NewRecorder()
	s.Handler().ServeHTTP(w, httptest.NewRequest("GET", path, nil))
	if w.Code != 200 {
		t.Fatalf("network status=%d body=%s", w.Code, w.Body.String())
	}
	var result networkResult
	if e := json.Unmarshal(w.Body.Bytes(), &result); e != nil {
		t.Fatal(e)
	}
	if !result.Manual {
		t.Fatal("manual-review safeguard absent")
	}
	return result
}
func addNetworkCandidate(t *testing.T, s *Server, from, to string, timestamp int64) {
	t.Helper()
	_, e := s.Ingest(flags.IncomingFlag{AccountID: from, FromID: from, ToID: to, EventTimestamp: timestamp, DetectionTimestamp: timestamp, Amount: 12.5, ReasonCodes: []string{"CYCLE_3"}})
	if e != nil {
		t.Fatal(e)
	}
}
func TestNetworkExplicitEvidenceAndNeighborhood(t *testing.T) {
	s := NewServer(nil, nil)
	addNetworkCandidate(t, s, "1", "2", 100)
	addNetworkCandidate(t, s, "2", "3", 200)
	addNetworkCandidate(t, s, "3", "4", 300)
	addNetworkCandidate(t, s, "8", "", 300)
	all := queryNetwork(t, s, "/api/network?basis=event&until=300&window_seconds=300")
	if len(all.Edges) != 3 || len(all.Nodes) != 4 || all.Missing != 1 {
		t.Fatalf("wrong evidence: %+v", all)
	}
	if all.Edges[0].CandidateID != 3 || all.Edges[0].Currency != nil {
		t.Fatal("ordering/currency evidence changed")
	}
	one := queryNetwork(t, s, "/api/network?account=1&hops=1&basis=event&until=300&window_seconds=300")
	two := queryNetwork(t, s, "/api/network?account=1&hops=2&basis=event&until=300&window_seconds=300")
	if len(one.Edges) != 1 || len(two.Edges) != 2 {
		t.Fatal("bounded hop membership failed")
	}
	// A cycle reason never creates missing path edges.
	if len(one.Nodes) != 2 {
		t.Fatal("inferred supporting motif path")
	}
	limited := queryNetwork(t, s, "/api/network?limit=1")
	if len(limited.Edges) != 1 || !limited.Truncated || limited.Omitted != 2 {
		t.Fatal("edge limit not explicit")
	}
}
func TestNetworkWindowDeterminismAndBounds(t *testing.T) {
	s := NewServer(nil, nil)
	for i := 0; i < 120; i++ {
		addNetworkCandidate(t, s, jsonNumber(i+1), jsonNumber(i+1001), 100+int64(i))
	}
	a := queryNetwork(t, s, "/api/network?limit=200&basis=event&until=219&window_seconds=200")
	b := queryNetwork(t, s, "/api/network?limit=200&basis=event&until=219&window_seconds=200")
	ja, _ := json.Marshal(a)
	jb, _ := json.Marshal(b)
	if string(ja) != string(jb) || len(a.Nodes) > 80 || !a.Truncated {
		t.Fatal("nondeterministic or unbounded network")
	}
	boundary := queryNetwork(t, s, "/api/network?basis=event&until=160&window_seconds=60")
	// Exact lower/upper boundaries included; node bound still applies.
	if boundary.Edges[0].EventTimestamp != 160 {
		t.Fatal("upper boundary wrong")
	}
	empty := queryNetwork(t, s, "/api/network?basis=event&until=1000&window_seconds=60")
	if len(empty.Nodes) != 0 || len(empty.Edges) != 0 {
		t.Fatal("stale event window contamination")
	}
}
func jsonNumber(n int) string { b, _ := json.Marshal(n); return string(b) }
func TestNetworkValidationExpiryAndMethods(t *testing.T) {
	s := NewServer(flags.NewStoreWithTTL(10, 10*time.Millisecond), nil)
	addNetworkCandidate(t, s, "1", "2", 100)
	time.Sleep(25 * time.Millisecond)
	if g := queryNetwork(t, s, "/api/network"); len(g.Edges) != 0 {
		t.Fatal("expired candidate shown in graph")
	}
	for _, q := range []string{"limit=201", "limit=0", "hops=3", "window_seconds=59", "window_seconds=86401", "account=abc", "until=-1", "basis=unknown", "random=1"} {
		w := httptest.NewRecorder()
		s.Handler().ServeHTTP(w, httptest.NewRequest("GET", "/api/network?"+q, nil))
		if w.Code != 400 {
			t.Fatalf("%s status=%d", q, w.Code)
		}
	}
	w := httptest.NewRecorder()
	s.Handler().ServeHTTP(w, httptest.NewRequest("POST", "/api/network", nil))
	if w.Code != 405 || w.Header().Get("Allow") != "GET" {
		t.Fatal("network not read-only")
	}
}

type unavailableNetworkStore struct{ flags.CandidateStore }

func (unavailableNetworkStore) RecentCandidates(int) ([]flags.Candidate, error) {
	return nil, errors.New("unavailable")
}
func TestNetworkStoreFailureIsExplicit(t *testing.T) {
	s := NewServer(unavailableNetworkStore{}, nil)
	w := httptest.NewRecorder()
	s.Handler().ServeHTTP(w, httptest.NewRequest("GET", "/api/network", nil))
	if w.Code != 503 {
		t.Fatalf("status=%d", w.Code)
	}
	w = httptest.NewRecorder()
	s.Handler().ServeHTTP(w, httptest.NewRequest("GET", "/api/network?until=-1", nil))
	if w.Code != 400 {
		t.Fatal("invalid query must be rejected before store access")
	}
}

type waitingNetworkStore struct {
	flags.CandidateStore
	done chan struct{}
}

func (s waitingNetworkStore) RecentCandidates(int) ([]flags.Candidate, error) {
	<-s.done
	return nil, nil
}
func TestNetworkResponseDeadlineIsBounded(t *testing.T) {
	store := waitingNetworkStore{done: make(chan struct{})}
	defer close(store.done)
	s := NewServer(store, nil)
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Millisecond)
	defer cancel()
	w := httptest.NewRecorder()
	s.Handler().ServeHTTP(w, httptest.NewRequest("GET", "/api/network", nil).WithContext(ctx))
	if w.Code != 503 {
		t.Fatalf("deadline not surfaced: %d", w.Code)
	}
}
