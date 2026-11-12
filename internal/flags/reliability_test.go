package flags

import (
	"errors"
	"fmt"
	"sync"
	"testing"
	"time"
)

func TestAbsoluteExpiryMirrorDoesNotRefreshOrResurrect(t *testing.T) {
	m := NewStoreWithTTL(8, 40*time.Millisecond)
	f, _ := m.Put(testCandidate(t, "1"))
	fallback := NewStore(8)
	time.Sleep(25 * time.Millisecond)
	v, _ := fallback.Mirror(f)
	if !v.ExpiresAt.Equal(f.ExpiresAt) || v.ID != f.ID {
		t.Fatal("mirror changed identity or expiry")
	}
	time.Sleep(30 * time.Millisecond)
	fallback.Mirror(f)
	if fallback.Len() != 0 {
		t.Fatal("expired mirrored flag resurrected")
	}
}
func TestExpiryRefreshRecentAndAccountAgree(t *testing.T) {
	m := NewStoreWithTTL(8, 60*time.Millisecond)
	old, _ := m.Put(testCandidate(t, "1"))
	time.Sleep(35 * time.Millisecond)
	fresh, _ := m.Put(testCandidate(t, "2"))
	time.Sleep(35 * time.Millisecond)
	if _, ok := m.ForAccount("1"); ok {
		t.Fatal("expired account active")
	}
	if v := m.Recent(8); len(v) != 1 || v[0].ID != fresh.ID {
		t.Fatal("recent contains expired flag")
	}
	if !fresh.ExpiresAt.After(old.ExpiresAt) {
		t.Fatal("new candidate expiry did not advance")
	}
}
func TestFallbackRecoveryPreservesIDsAndExpiry(t *testing.T) {
	primary := &failingCandidateStore{mem: NewStoreWithTTL(8, 100*time.Millisecond)}
	r := NewResilientStore(primary, NewStoreWithTTL(8, 100*time.Millisecond))
	first, _ := r.Put(testCandidate(t, "1"))
	primary.fail = true
	second, _ := r.Put(testCandidate(t, "2"))
	if first.ID == second.ID {
		t.Fatal("fallback ID collision")
	}
	primary.fail = false
	if err := r.Recover(); err != nil {
		t.Fatal(err)
	}
	got, ok, err := r.CandidateForAccount("2")
	if err != nil || !ok || got.ID != second.ID || !got.ExpiresAt.Equal(second.ExpiresAt) {
		t.Fatalf("recovery changed record %+v", got)
	}
	time.Sleep(120 * time.Millisecond)
	if n, _ := r.Length(); n != 0 {
		t.Fatal("recovery extended lifetime")
	}
}
func (s *failingCandidateStore) Mirror(f Candidate) (Candidate, error) {
	if s.fail {
		return Candidate{}, fmt.Errorf("down")
	}
	return s.mem.Mirror(f)
}
func TestConcurrentExpiryReadsWrites(t *testing.T) {
	m := NewStoreWithTTL(20, time.Millisecond)
	var wg sync.WaitGroup
	for i := 0; i < 8; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for j := 0; j < 100; j++ {
				m.Put(Candidate{AccountID: "1"})
				m.Recent(20)
				m.ForAccount("1")
				m.Len()
			}
		}()
	}
	wg.Wait()
}
func activeCandidate(t *testing.T, a string) Candidate {
	f := testCandidate(t, a)
	f.ExpiresAt = time.Now().Add(time.Hour)
	return f
}
func TestReplayOrderingNoDuplicateAndOverflowRecovery(t *testing.T) {
	h := NewHubWithRetention(1, 8, time.Hour)
	cursor := h.Cursor()
	sub, _, reason := h.SubscribeAfter(cursor)
	if reason != "" {
		t.Fatal(reason)
	}
	h.Publish(activeCandidate(t, "1"))
	h.Publish(activeCandidate(t, "2"))
	first := <-sub.Events
	if _, open := <-sub.Events; open {
		t.Fatal("slow subscriber should disconnect")
	}
	next, replay, gap := h.SubscribeAfter(first.ID)
	defer next.Close()
	if gap != "" || len(replay) != 1 || replay[0].Flag.AccountID != "2" {
		t.Fatal("lost reconnect event")
	}
	end := replay[0].ID
	again, events, gap := h.SubscribeAfter(end)
	defer again.Close()
	if gap != "" || len(events) != 0 {
		t.Fatal("duplicate cursor replay")
	}
}
func TestReplayWindowExpiredAndRestart(t *testing.T) {
	h := NewHubWithRetention(2, 2, time.Hour)
	start := h.Cursor()
	for i := 0; i < 3; i++ {
		h.Publish(activeCandidate(t, "1"))
	}
	if _, _, why := h.SubscribeAfter(start); why != "replay_window_expired" {
		t.Fatal(why)
	}
	if _, _, why := NewHub(2).SubscribeAfter(h.Cursor()); why != "unknown_server_epoch" {
		t.Fatal(why)
	}
}
func TestReplayAgeExpiry(t *testing.T) {
	h := NewHubWithRetention(2, 8, 10*time.Millisecond)
	c := h.Cursor()
	h.Publish(activeCandidate(t, "1"))
	time.Sleep(20 * time.Millisecond)
	if _, _, why := h.SubscribeAfter(c); why != "replay_window_expired" {
		t.Fatal(why)
	}
}

func TestConcurrentReplaySubscribeHasNoGapOrDuplicate(t *testing.T) {
	h := NewHubWithRetention(2048, 2048, time.Hour)
	cursor := h.Cursor()
	started := make(chan struct{})
	done := make(chan struct{})
	go func() {
		close(started)
		for i := 0; i < 1000; i++ {
			h.Publish(Candidate{ID: uint64(i + 1), AccountID: "42", ExpiresAt: time.Now().Add(time.Hour)})
		}
		close(done)
	}()
	<-started
	sub, replay, why := h.SubscribeAfter(cursor)
	if why != "" {
		t.Fatal(why)
	}
	defer sub.Close()
	<-done
	seen := map[string]bool{}
	last := uint64(0)
	consume := func(e Event) {
		if seen[e.ID] || e.Flag.ID <= last {
			t.Fatalf("duplicate/out of order: %+v", e)
		}
		seen[e.ID] = true
		last = e.Flag.ID
	}
	for _, e := range replay {
		consume(e)
	}
	for len(seen) < 1000 {
		select {
		case e := <-sub.Events:
			consume(e)
		case <-time.After(time.Second):
			t.Fatal("subscription/replay gap")
		}
	}
}

type unavailableSequenceStore struct{ *Store }

func (s unavailableSequenceStore) LastID() (uint64, error) {
	return 0, fmt.Errorf("sequence unavailable")
}
func TestUnverifiedInitialIdentitySequenceRejectsAdmission(t *testing.T) {
	r := NewResilientStore(unavailableSequenceStore{NewStore(8)}, NewStore(8))
	if _, err := r.Put(Candidate{AccountID: "42"}); !errors.Is(err, ErrStoreUnavailable) {
		t.Fatalf("unknown identity sequence accepted: %v", err)
	}
	if r.fallback.Len() != 0 {
		t.Fatal("unacknowledged record persisted")
	}
}
