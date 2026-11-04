// Package flags contains the shared candidate, bounded-store, and SSE hub
// types used by the local API and replay tools.
package flags

import (
	"errors"
	"math"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"
)

const ManualReviewOnly = "manual_review_only"

var (
	ErrInvalidFlag       = errors.New("invalid candidate flag")
	ErrAutomatedDecision = errors.New("client-supplied decisions are not accepted")
)

// IncomingFlag is the client-controlled portion of a candidate. Decision and
// release status are intentionally excluded: the server owns those fields.
type IncomingFlag struct {
	SourceRowPosition         *int64   `json:"source_row_position,omitempty"`
	EventTimestamp            int64    `json:"event_timestamp"`
	DetectionTimestamp        int64    `json:"detection_timestamp"`
	FlagAvailabilityTimestamp *int64   `json:"flag_availability_timestamp,omitempty"`
	AccountID                 string   `json:"account_id"`
	FromID                    string   `json:"from_id,omitempty"`
	ToID                      string   `json:"to_id,omitempty"`
	Amount                    float64  `json:"amount"`
	ModelScore                *float64 `json:"model_score,omitempty"`
	ReasonCodes               []string `json:"reason_codes"`
	Decision                  string   `json:"decision,omitempty"`
	ReleaseStatus             string   `json:"release_status,omitempty"`
}

// Candidate is normalized server output. Decision is always the safe manual
// review decision, regardless of client input.
type Candidate struct {
	ID                        uint64    `json:"id"`
	SourceRowPosition         *int64    `json:"source_row_position,omitempty"`
	EventTimestamp            int64     `json:"event_timestamp"`
	DetectionTimestamp        int64     `json:"detection_timestamp"`
	FlagAvailabilityTimestamp int64     `json:"flag_availability_timestamp"`
	AccountID                 string    `json:"account_id"`
	FromID                    string    `json:"from_id,omitempty"`
	ToID                      string    `json:"to_id,omitempty"`
	Amount                    float64   `json:"amount"`
	ModelScore                *float64  `json:"model_score,omitempty"`
	ReasonCodes               []string  `json:"reason_codes"`
	DetectionTime             time.Time `json:"detection_time"`
	Decision                  string    `json:"decision"`
	ReleaseStatus             string    `json:"release_status"`
}

// CandidateStore is the persistence contract used by the review API. A store
// may be backed by memory or Redis, but every implementation must preserve the
// manual-review-only candidate contract.
type CandidateStore interface {
	Put(Candidate) (Candidate, error)
	RecentCandidates(int) ([]Candidate, error)
	CandidateForAccount(string) (Candidate, bool, error)
	Length() (int, error)
	DroppedCount() (uint64, error)
	Backend() string
}

type Event struct {
	Type          string    `json:"type"`
	Flag          Candidate `json:"flag"`
	DroppedEvents uint64    `json:"dropped_events,omitempty"`
}

func (f IncomingFlag) Normalize(nextID uint64, now time.Time) (Candidate, error) {
	if f.Decision != "" {
		return Candidate{}, ErrAutomatedDecision
	}
	if f.ReleaseStatus != "" && f.ReleaseStatus != ManualReviewOnly {
		return Candidate{}, errors.New("release_status must be manual_review_only")
	}
	if strings.TrimSpace(f.AccountID) == "" || len(f.AccountID) > 128 {
		return Candidate{}, errors.New("account_id is required and must be at most 128 characters")
	}
	if _, err := strconv.ParseUint(f.AccountID, 10, 64); err != nil {
		return Candidate{}, errors.New("account_id must be a numeric identifier")
	}
	for field, value := range map[string]string{"from_id": f.FromID, "to_id": f.ToID} {
		if value != "" {
			if _, err := strconv.ParseUint(value, 10, 64); err != nil {
				return Candidate{}, errors.New(field + " must be a numeric identifier")
			}
		}
	}
	if f.DetectionTimestamp <= 0 {
		return Candidate{}, errors.New("detection_timestamp must be positive")
	}
	if f.EventTimestamp == 0 {
		f.EventTimestamp = f.DetectionTimestamp
	}
	if f.EventTimestamp <= 0 {
		return Candidate{}, errors.New("event_timestamp must be positive")
	}
	if math.IsNaN(f.Amount) || math.IsInf(f.Amount, 0) || f.Amount < 0 {
		return Candidate{}, errors.New("amount must be a finite non-negative number")
	}
	if f.ModelScore != nil && (math.IsNaN(*f.ModelScore) || math.IsInf(*f.ModelScore, 0) || *f.ModelScore < 0 || *f.ModelScore > 1) {
		return Candidate{}, errors.New("model_score must be between 0 and 1")
	}
	if len(f.ReasonCodes) == 0 || len(f.ReasonCodes) > 32 {
		return Candidate{}, errors.New("reason_codes must contain between 1 and 32 entries")
	}
	reasons := make([]string, 0, len(f.ReasonCodes))
	seen := make(map[string]struct{}, len(f.ReasonCodes))
	for _, reason := range f.ReasonCodes {
		reason = strings.TrimSpace(reason)
		if reason == "" || len(reason) > 128 {
			return Candidate{}, errors.New("reason_codes cannot contain empty or oversized entries")
		}
		if _, exists := seen[reason]; !exists {
			seen[reason] = struct{}{}
			reasons = append(reasons, reason)
		}
	}
	availability := f.DetectionTimestamp
	if f.FlagAvailabilityTimestamp != nil {
		if *f.FlagAvailabilityTimestamp < f.DetectionTimestamp {
			return Candidate{}, errors.New("flag_availability_timestamp cannot precede detection_timestamp")
		}
		availability = *f.FlagAvailabilityTimestamp
	}
	return Candidate{
		ID: nextID, SourceRowPosition: f.SourceRowPosition,
		EventTimestamp: f.EventTimestamp, DetectionTimestamp: f.DetectionTimestamp,
		FlagAvailabilityTimestamp: availability, AccountID: f.AccountID,
		FromID: f.FromID, ToID: f.ToID, Amount: f.Amount, ModelScore: f.ModelScore,
		ReasonCodes: reasons, DetectionTime: now.UTC(),
		Decision: "manual_review_candidate", ReleaseStatus: ManualReviewOnly,
	}, nil
}

type Store struct {
	mu       sync.RWMutex
	capacity int
	nextID   uint64
	flags    []Candidate
	dropped  uint64
}

func NewStore(capacity int) *Store {
	if capacity <= 0 {
		capacity = 1000
	}
	return &Store{capacity: capacity, flags: make([]Candidate, 0, capacity)}
}

func (s *Store) Add(flag Candidate) Candidate {
	s.mu.Lock()
	defer s.mu.Unlock()
	flag = sanitizeCandidate(flag)
	s.nextID++
	flag.ID = s.nextID
	if len(s.flags) == s.capacity {
		copy(s.flags, s.flags[1:])
		s.flags = s.flags[:len(s.flags)-1]
		s.dropped++
	}
	s.flags = append(s.flags, flag)
	return flag
}

func (s *Store) Put(flag Candidate) (Candidate, error) { return s.Add(flag), nil }

func (s *Store) RecentCandidates(limit int) ([]Candidate, error) { return s.Recent(limit), nil }

func (s *Store) CandidateForAccount(account string) (Candidate, bool, error) {
	flag, ok := s.ForAccount(account)
	return flag, ok, nil
}

func (s *Store) Length() (int, error) { return s.Len(), nil }

func (s *Store) DroppedCount() (uint64, error) { return s.Dropped(), nil }

func (s *Store) Backend() string { return "memory" }

func (s *Store) Recent(limit int) []Candidate {
	s.mu.RLock()
	defer s.mu.RUnlock()
	if limit <= 0 || limit > s.capacity {
		limit = s.capacity
	}
	if limit > len(s.flags) {
		limit = len(s.flags)
	}
	result := make([]Candidate, limit)
	for i := 0; i < limit; i++ {
		result[i] = s.flags[len(s.flags)-1-i]
	}
	return result
}

func (s *Store) ForAccount(account string) (Candidate, bool) {
	s.mu.RLock()
	defer s.mu.RUnlock()
	for i := len(s.flags) - 1; i >= 0; i-- {
		if s.flags[i].AccountID == account {
			return s.flags[i], true
		}
	}
	return Candidate{}, false
}

func (s *Store) Len() int        { s.mu.RLock(); defer s.mu.RUnlock(); return len(s.flags) }
func (s *Store) Dropped() uint64 { s.mu.RLock(); defer s.mu.RUnlock(); return s.dropped }

func sanitizeCandidate(flag Candidate) Candidate {
	flag.Decision = "manual_review_candidate"
	flag.ReleaseStatus = ManualReviewOnly
	return flag
}

type Subscriber struct {
	Events  <-chan Event
	dropped *uint64
	close   func()
	once    sync.Once
}

func (s *Subscriber) Dropped() uint64 {
	if s == nil || s.dropped == nil {
		return 0
	}
	return atomic.LoadUint64(s.dropped)
}
func (s *Subscriber) Close() {
	if s != nil && s.close != nil {
		s.once.Do(s.close)
	}
}

type Hub struct {
	mu          sync.Mutex
	capacity    int
	nextID      uint64
	subscribers map[uint64]*hubSubscriber
	dropped     uint64
}

type hubSubscriber struct {
	ch      chan Event
	dropped uint64
}

func NewHub(capacity int) *Hub {
	if capacity <= 0 {
		capacity = 128
	}
	return &Hub{capacity: capacity, subscribers: make(map[uint64]*hubSubscriber)}
}

func (h *Hub) Subscribe() *Subscriber {
	h.mu.Lock()
	defer h.mu.Unlock()
	h.nextID++
	id := h.nextID
	sub := &hubSubscriber{ch: make(chan Event, h.capacity)}
	h.subscribers[id] = sub
	return &Subscriber{Events: sub.ch, dropped: &sub.dropped, close: func() { h.remove(id) }}
}

func (h *Hub) remove(id uint64) {
	h.mu.Lock()
	defer h.mu.Unlock()
	if sub, ok := h.subscribers[id]; ok {
		delete(h.subscribers, id)
		close(sub.ch)
	}
}

func (h *Hub) Publish(flag Candidate) {
	h.mu.Lock()
	defer h.mu.Unlock()
	for _, sub := range h.subscribers {
		event := Event{Type: "flag", Flag: flag, DroppedEvents: atomic.LoadUint64(&sub.dropped)}
		select {
		case sub.ch <- event:
			atomic.StoreUint64(&sub.dropped, 0)
		default:
			atomic.AddUint64(&sub.dropped, 1)
			atomic.AddUint64(&h.dropped, 1)
		}
	}
}

func (h *Hub) Subscribers() int { h.mu.Lock(); defer h.mu.Unlock(); return len(h.subscribers) }
func (h *Hub) Dropped() uint64  { h.mu.Lock(); defer h.mu.Unlock(); return h.dropped }
