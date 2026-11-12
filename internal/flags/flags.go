// Package flags contains the shared candidate, bounded-store, and SSE hub
// types used by the local API and replay tools.
package flags

import (
	"crypto/rand"
	"encoding/hex"
	"errors"
	"fmt"
	"math"
	"sort"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"
)

const ManualReviewOnly = "manual_review_only"

var (
	ErrStoreUnavailable  = errors.New("candidate store unavailable")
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
	ExpiresAt                 time.Time `json:"expires_at"`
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
	ID            string    `json:"event_id,omitempty"`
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
	mu         sync.RWMutex
	capacity   int
	ttl        time.Duration
	nextExpiry time.Time
	nextID     uint64
	flags      []Candidate
	dropped    uint64
}

func NewStore(capacity int) *Store {
	if capacity <= 0 {
		capacity = 1000
	}
	return &Store{capacity: capacity, ttl: DefaultCandidateTTL, flags: make([]Candidate, 0, capacity)}
}

// NewStoreWithTTL gives memory fallback the same lifetime as Redis.
func NewStoreWithTTL(capacity int, ttl time.Duration) *Store {
	s := NewStore(capacity)
	if ttl > 0 {
		s.ttl = ttl
	}
	return s
}
func (c Candidate) Active(now time.Time) bool {
	return !c.ExpiresAt.IsZero() && now.Before(c.ExpiresAt)
}
func (s *Store) prune(now time.Time) {
	if !s.nextExpiry.IsZero() && now.Before(s.nextExpiry) {
		return
	}
	kept := s.flags[:0]
	s.nextExpiry = time.Time{}
	for _, f := range s.flags {
		if f.Active(now) {
			kept = append(kept, f)
			if s.nextExpiry.IsZero() || f.ExpiresAt.Before(s.nextExpiry) {
				s.nextExpiry = f.ExpiresAt
			}
		}
	}
	s.flags = kept
}
func (s *Store) addLocked(flag Candidate) Candidate {
	flag = sanitizeCandidate(flag)
	s.prune(time.Now())
	if flag.ID == 0 {
		s.nextID++
		flag.ID = s.nextID
	} else if flag.ID > s.nextID {
		s.nextID = flag.ID
	}
	if !flag.Active(time.Now()) {
		return flag
	}
	index := sort.Search(len(s.flags), func(i int) bool { return s.flags[i].ID >= flag.ID })
	if index < len(s.flags) && s.flags[index].ID == flag.ID {
		return s.flags[index]
	}
	if s.nextExpiry.IsZero() || flag.ExpiresAt.Before(s.nextExpiry) {
		s.nextExpiry = flag.ExpiresAt
	}

	if len(s.flags) == s.capacity {
		copy(s.flags, s.flags[1:])
		s.flags = s.flags[:len(s.flags)-1]
		s.dropped++
	}
	s.flags = append(s.flags, flag)
	if len(s.flags) > 1 && s.flags[len(s.flags)-2].ID > flag.ID {
		sort.Slice(s.flags, func(i, j int) bool { return s.flags[i].ID < s.flags[j].ID })
	}
	return flag
}
func (s *Store) Add(flag Candidate) Candidate {
	s.mu.Lock()
	defer s.mu.Unlock()
	flag.ID = 0
	flag.ExpiresAt = time.Now().Add(s.ttl)
	return s.addLocked(flag)
}

// Mirror preserves identity AND absolute expiry. Reads and recovery never
// refresh TTL. Expired candidates are not resurrected.
func (s *Store) Mirror(flag Candidate) (Candidate, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.addLocked(flag), nil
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
	s.mu.Lock()
	defer s.mu.Unlock()
	s.prune(time.Now())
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
	s.mu.Lock()
	defer s.mu.Unlock()
	s.prune(time.Now())
	for i := len(s.flags) - 1; i >= 0; i-- {
		if s.flags[i].AccountID == account {
			return s.flags[i], true
		}
	}
	return Candidate{}, false
}

func (s *Store) Len() int        { s.mu.Lock(); defer s.mu.Unlock(); s.prune(time.Now()); return len(s.flags) }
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
	epoch       string
	sequence    uint64
	history     []Event
	published   []time.Time
	retention   int
	ttl         time.Duration
}

type hubSubscriber struct {
	ch      chan Event
	dropped uint64
}

func NewHub(capacity int) *Hub {
	if capacity <= 0 {
		capacity = 128
	}
	return NewHubWithRetention(capacity, 1000, 24*time.Hour)
}

// NewHubWithRetention bounds recovery by count AND wall-clock age. An epoch
// identifies one process lifetime; a restart causes an explicit reset.
func NewHubWithRetention(capacity, retention int, ttl time.Duration) *Hub {
	if capacity <= 0 {
		capacity = 128
	}
	if retention <= 0 {
		retention = 1000
	}
	if ttl <= 0 {
		ttl = 24 * time.Hour
	}
	var nonce [12]byte
	if _, err := rand.Read(nonce[:]); err != nil {
		panic(err)
	}
	return &Hub{capacity: capacity, retention: retention, ttl: ttl, epoch: hex.EncodeToString(nonce[:]), subscribers: make(map[uint64]*hubSubscriber)}
}
func (h *Hub) cursor() string { return fmt.Sprintf("%s:%d", h.epoch, h.sequence) }
func (h *Hub) Cursor() string { h.mu.Lock(); defer h.mu.Unlock(); return h.cursor() }
func (h *Hub) prune() {
	n := 0
	now := time.Now()
	for n < len(h.history) && (len(h.history)-n > h.retention || now.Sub(h.published[n]) >= h.ttl) {
		n++
	}
	if n > 0 {
		h.history = append([]Event(nil), h.history[n:]...)
		h.published = append([]time.Time(nil), h.published[n:]...)
	}
}
func (h *Hub) Subscribe() *Subscriber { s, _, _ := h.SubscribeAfter(""); return s }

// SubscribeAfter registers live delivery and takes replay under one lock.
// A nonempty reason requires a client snapshot reset, never silent continuation.
func (h *Hub) SubscribeAfter(after string) (*Subscriber, []Event, string) {
	h.mu.Lock()
	defer h.mu.Unlock()
	h.prune()
	var replay []Event
	if after != "" {
		parts := strings.Split(after, ":")
		var seq uint64
		var err error
		if len(parts) != 2 || parts[0] != h.epoch {
			return nil, nil, "unknown_server_epoch"
		}
		seq, err = strconv.ParseUint(parts[1], 10, 64)
		if err != nil || seq > h.sequence {
			return nil, nil, "invalid_cursor"
		}
		first := h.sequence + 1
		if len(h.history) > 0 {
			first = h.sequence - uint64(len(h.history)) + 1
		}
		if seq < first-1 {
			return nil, nil, "replay_window_expired"
		}
		for _, e := range h.history {
			v, _ := strconv.ParseUint(strings.Split(e.ID, ":")[1], 10, 64)
			if v > seq {
				replay = append(replay, e)
			}
		}
	}
	h.nextID++
	id := h.nextID
	sub := &hubSubscriber{ch: make(chan Event, h.capacity)}
	h.subscribers[id] = sub
	return &Subscriber{Events: sub.ch, dropped: &sub.dropped, close: func() { h.remove(id) }}, replay, ""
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
	h.sequence++
	event := Event{ID: h.cursor(), Type: "flag", Flag: flag}
	h.history = append(h.history, event)
	h.published = append(h.published, time.Now())
	h.prune()
	for id, sub := range h.subscribers {
		select {
		case sub.ch <- event:
		default:
			// Disconnect slow readers. Their last acknowledged SSE cursor enables
			// replay; continuing after a dropped event would conceal a gap.
			atomic.AddUint64(&sub.dropped, 1)
			h.dropped++
			delete(h.subscribers, id)
			close(sub.ch)
		}
	}
}

func (h *Hub) Subscribers() int { h.mu.Lock(); defer h.mu.Unlock(); return len(h.subscribers) }
func (h *Hub) Dropped() uint64  { h.mu.Lock(); defer h.mu.Unlock(); return h.dropped }
