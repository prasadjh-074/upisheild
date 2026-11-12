package replayer

import (
	"context"
	"encoding/csv"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"

	"upishield/internal/flags"
)

type fakeClock struct {
	mu     sync.Mutex
	now    time.Time
	sleeps []time.Time
}

func (c *fakeClock) Now() time.Time {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.now
}
func (c *fakeClock) SleepUntil(_ context.Context, target time.Time) error {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.sleeps = append(c.sleeps, target)
	c.now = target
	return nil
}

type captureSink struct {
	mu    sync.Mutex
	flags []flags.IncomingFlag
}

func (s *captureSink) Send(_ context.Context, f flags.IncomingFlag) error {
	s.mu.Lock()
	s.flags = append(s.flags, f)
	s.mu.Unlock()
	return nil
}
func (s *captureSink) all() []flags.IncomingFlag {
	s.mu.Lock()
	defer s.mu.Unlock()
	return append([]flags.IncomingFlag(nil), s.flags...)
}

func writeMapping(t *testing.T, rows [][]string) string {
	t.Helper()
	p := filepath.Join(t.TempDir(), "ordered.csv")
	f, err := os.Create(p)
	if err != nil {
		t.Fatal(err)
	}
	w := csv.NewWriter(f)
	if err := w.Write(MappingHeader); err != nil {
		t.Fatal(err)
	}
	for _, row := range rows {
		if err := w.Write(row); err != nil {
			t.Fatal(err)
		}
	}
	w.Flush()
	if err := w.Error(); err != nil {
		t.Fatal(err)
	}
	if err := f.Close(); err != nil {
		t.Fatal(err)
	}
	return p
}

func row(pos, ts int, from, to uint32, amount float64) []string {
	return []string{fmt.Sprint(pos), fmt.Sprint(pos), fmt.Sprint(ts), fmt.Sprint(from), fmt.Sprint(to), fmt.Sprintf("%.2f", amount), "0"}
}

func TestReplayRejectsInvalidOrdering(t *testing.T) {
	for _, rows := range [][][]string{
		{row(0, 101, 1, 2, 1), row(1, 100, 2, 3, 1)},
		{row(2, 100, 1, 2, 1), row(1, 100, 2, 3, 1)},
	} {
		p := writeMapping(t, rows)
		_, err := Replay(context.Background(), Config{InputPath: p, Speed: 0, MaxAccounts: 10})
		if err == nil || !strings.Contains(err.Error(), "input ordering invalid") {
			t.Fatalf("expected ordering error, got %v", err)
		}
	}
}

func TestReplayUsesOnePacingPointPerTimestampGroup(t *testing.T) {
	p := writeMapping(t, [][]string{row(0, 100, 1, 2, 1), row(1, 100, 2, 3, 1), row(2, 110, 3, 4, 1)})
	clock := &fakeClock{now: time.Unix(1000, 0)}
	m, err := Replay(context.Background(), Config{InputPath: p, Speed: 10, MaxAccounts: 10, Clock: clock})
	if err != nil {
		t.Fatal(err)
	}
	if m.RowsProcessed != 3 || m.TimestampGroups != 2 {
		t.Fatalf("rows/groups = %d/%d, want 3/2", m.RowsProcessed, m.TimestampGroups)
	}
	if len(clock.sleeps) != 2 {
		t.Fatalf("sleep calls = %d, want one per timestamp group", len(clock.sleeps))
	}
	if got := clock.sleeps[1].Sub(clock.sleeps[0]); got != time.Second {
		t.Fatalf("group pacing delta = %s, want 1s", got)
	}
}

func TestRulesReplayDeliversManualReviewCandidates(t *testing.T) {
	// 2->3, 3->1, 1->2 is a causal three-hop cycle ending at row 2.
	p := writeMapping(t, [][]string{
		row(0, 100, 2, 3, 10), row(1, 101, 3, 1, 10), row(2, 102, 1, 2, 10),
	})
	sink := &captureSink{}
	if _, err := Replay(context.Background(), Config{InputPath: p, Speed: 0, MaxAccounts: 10, APIURL: "in-memory", Sink: sink}); err != nil {
		t.Fatal(err)
	}
	got := sink.all()
	if len(got) == 0 {
		t.Fatal("expected at least one detector candidate")
	}
	for _, f := range got {
		if f.ReleaseStatus != flags.ManualReviewOnly || f.Decision != "" {
			t.Fatalf("unsafe candidate fields: %+v", f)
		}
	}
}

func TestHTTPDelivery(t *testing.T) {
	var mu sync.Mutex
	var received int
	handler := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/api/flags" || r.Method != http.MethodPost {
			http.Error(w, "bad route", http.StatusNotFound)
			return
		}
		mu.Lock()
		received++
		mu.Unlock()
		w.WriteHeader(http.StatusAccepted)
	})
	// Some restricted CI sandboxes deny TCP listeners. Keep the real httptest
	// coverage for normal environments while making that environmental limit
	// explicit rather than reporting a false product failure.
	var srv *httptest.Server
	func() {
		defer func() {
			if r := recover(); r != nil {
				t.Skipf("TCP listeners unavailable in this sandbox: %v", r)
			}
		}()
		srv = httptest.NewServer(handler)
	}()
	if srv == nil {
		return
	}
	defer srv.Close()
	p := writeMapping(t, [][]string{
		row(0, 100, 2, 3, 10), row(1, 101, 3, 1, 10), row(2, 102, 1, 2, 10),
	})
	m, err := Replay(context.Background(), Config{InputPath: p, Speed: 0, MaxAccounts: 10, APIURL: srv.URL})
	if err != nil {
		t.Fatal(err)
	}
	mu.Lock()
	defer mu.Unlock()
	if received == 0 || m.APIAccepted == 0 {
		t.Fatalf("HTTP delivery received=%d accepted=%d", received, m.APIAccepted)
	}
}

type slowSink struct{}

func (slowSink) Send(context.Context, flags.IncomingFlag) error {
	time.Sleep(5 * time.Millisecond)
	return nil
}

func TestAsyncSinkIsBounded(t *testing.T) {
	a := NewAsyncSink(context.Background(), slowSink{}, 1)
	item := flags.IncomingFlag{AccountID: "1", DetectionTimestamp: 1, EventTimestamp: 1, ReasonCodes: []string{"x"}}
	for i := 0; i < 100; i++ {
		a.TrySend(item)
	}
	a.Close()
	queued, accepted, rejected, failed, dropped := a.Counts()
	if cap(a.queue) != 1 || queued != 100 || accepted != 100 || rejected != 0 || failed != 0 || dropped != 0 {
		t.Fatalf("bounded backpressure failed: %d %d %d %d %d", queued, accepted, rejected, failed, dropped)
	}
}

func TestInvalidReplaySpeed(t *testing.T) {
	for _, speed := range []float64{-1, .5, 1000.1} {
		if err := validateSpeed(speed); err == nil {
			t.Fatalf("speed %v should be rejected", speed)
		}
	}
	for _, speed := range []float64{0, 1, 1000} {
		if err := validateSpeed(speed); err != nil {
			t.Fatalf("speed %v should be accepted: %v", speed, err)
		}
	}
}

// Rules default to the synopsis window and expire before evaluating the next
// timestamp group. Precomputed model scores retain their historical contract.
func TestRulesExpireBeforeDetectionAndDefaultTo24Hours(t *testing.T) {
	p := writeMapping(t, [][]string{row(0, 100, 1, 10, 20000), row(1, 200, 2, 10, 15000), row(2, 300, 3, 10, 25000), row(3, 400, 10, 11, 19000), row(4, 500, 10, 12, 19000), row(5, 90000, 10, 13, 19500)})
	for _, window := range []int64{0, 86400} {
		sink := &captureSink{}
		m, err := Replay(context.Background(), Config{InputPath: p, Policy: "rules", Speed: 0, MaxAccounts: 32, GraphWindowSeconds: window, APIURL: "in-memory", Sink: sink})
		if err != nil {
			t.Fatal(err)
		}
		if m.BenchmarkConfiguration["graph_window_seconds"] != int64(86400) {
			t.Fatal(m.BenchmarkConfiguration)
		}
		if m.CandidateCount != 0 || len(sink.all()) != 0 {
			t.Fatalf("stale rules candidate: %+v", sink.all())
		}
	}
}
