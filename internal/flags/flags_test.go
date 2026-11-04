package flags

import (
	"errors"
	"testing"
	"time"
)

type failingCandidateStore struct {
	fail bool
	mem  *Store
}

func (s *failingCandidateStore) Put(candidate Candidate) (Candidate, error) {
	if s.fail {
		return Candidate{}, errors.New("Redis unavailable")
	}
	return s.mem.Put(candidate)
}
func (s *failingCandidateStore) RecentCandidates(limit int) ([]Candidate, error) {
	if s.fail {
		return nil, errors.New("Redis unavailable")
	}
	return s.mem.RecentCandidates(limit)
}
func (s *failingCandidateStore) CandidateForAccount(account string) (Candidate, bool, error) {
	if s.fail {
		return Candidate{}, false, errors.New("Redis unavailable")
	}
	return s.mem.CandidateForAccount(account)
}
func (s *failingCandidateStore) Length() (int, error) {
	if s.fail {
		return 0, errors.New("Redis unavailable")
	}
	return s.mem.Length()
}
func (s *failingCandidateStore) DroppedCount() (uint64, error) {
	if s.fail {
		return 0, errors.New("Redis unavailable")
	}
	return s.mem.DroppedCount()
}
func (s *failingCandidateStore) Backend() string { return "redis" }

func testCandidate(t *testing.T, account string) Candidate {
	t.Helper()
	input := IncomingFlag{AccountID: account, EventTimestamp: 1700000000, DetectionTimestamp: 1700000000, Amount: 1, ReasonCodes: []string{"RULE"}}
	candidate, err := input.Normalize(0, time.Unix(1700000000, 0))
	if err != nil {
		t.Fatal(err)
	}
	return candidate
}

func TestStoreEvictsOldestAndKeepsRecentOrder(t *testing.T) {
	store := NewStore(2)
	store.Add(testCandidate(t, "1"))
	store.Add(testCandidate(t, "2"))
	store.Add(testCandidate(t, "3"))
	recent := store.Recent(2)
	if len(recent) != 2 || recent[0].AccountID != "3" || recent[1].AccountID != "2" {
		t.Fatalf("recent=%v", recent)
	}
	if store.Dropped() != 1 {
		t.Fatalf("dropped=%d", store.Dropped())
	}
}

func TestHubReportsSlowSubscriberDrops(t *testing.T) {
	hub := NewHub(1)
	subscriber := hub.Subscribe()
	defer subscriber.Close()
	hub.Publish(testCandidate(t, "1"))
	hub.Publish(testCandidate(t, "2"))
	if hub.Dropped() != 1 || subscriber.Dropped() != 1 {
		t.Fatalf("hub dropped=%d subscriber dropped=%d", hub.Dropped(), subscriber.Dropped())
	}
	event := <-subscriber.Events
	if event.Type != "flag" || event.Flag.AccountID != "1" || event.DroppedEvents != 0 {
		t.Fatalf("event=%+v", event)
	}
}

func TestNormalizeRejectsClientDecision(t *testing.T) {
	input := IncomingFlag{AccountID: "1", EventTimestamp: 1700000000, DetectionTimestamp: 1700000000, Amount: 1, ReasonCodes: []string{"RULE"}, Decision: "automate"}
	if _, err := input.Normalize(0, time.Now()); err != ErrAutomatedDecision {
		t.Fatalf("err=%v", err)
	}
}

func TestStoreCannotPersistAutomatedAction(t *testing.T) {
	stored := NewStore(2).Add(Candidate{AccountID: "7", Decision: "block", ReleaseStatus: "approved"})
	if stored.Decision != "manual_review_candidate" || stored.ReleaseStatus != ManualReviewOnly {
		t.Fatalf("stored unsafe candidate=%+v", stored)
	}
}

func TestResilientStoreFallsBackAndKeepsMirroredCandidates(t *testing.T) {
	primary := &failingCandidateStore{mem: NewStore(8)}
	fallback := NewStore(8)
	store := NewResilientStore(primary, fallback)
	first := testCandidate(t, "1")
	if _, err := store.Put(first); err != nil {
		t.Fatal(err)
	}
	primary.fail = true
	second := testCandidate(t, "2")
	if _, err := store.Put(second); err != nil {
		t.Fatal(err)
	}
	if store.Backend() != "memory" {
		t.Fatalf("backend=%q, want memory fallback", store.Backend())
	}
	if _, ok, err := store.CandidateForAccount("1"); err != nil || !ok {
		t.Fatalf("mirrored candidate lookup ok=%v err=%v", ok, err)
	}
	if _, ok, err := store.CandidateForAccount("2"); err != nil || !ok {
		t.Fatalf("fallback candidate lookup ok=%v err=%v", ok, err)
	}
}
