package flags

import (
	"errors"
	"fmt"
	"sync"
	"time"
)

// ResilientStore serializes failover/recovery with reads and writes. Memory is
// bounded and process-local, not durable. Recovery preserves absolute expiry.
// Supported topology: one API writer per prefix (no split-brain writers).
type ResilientStore struct {
	mu            sync.Mutex
	primary       CandidateStore
	fallback      *Store
	active        bool
	retryAt       time.Time
	identityError error
}

func NewResilientStore(primary CandidateStore, fallback *Store) *ResilientStore {
	if fallback == nil {
		fallback = NewStore(1000)
	}
	if r, ok := primary.(*RedisStore); ok {
		fallback.ttl = r.ttl
	}
	s := &ResilientStore{primary: primary, fallback: fallback, active: primary != nil}
	if source, ok := primary.(interface{ LastID() (uint64, error) }); ok {
		floor, err := source.LastID()
		if err != nil {
			s.identityError = err
			s.deactivate()
		} else {
			s.setFloor(floor)
		}
	}
	return s
}
func (s *ResilientStore) deactivate() { s.active = false; s.retryAt = time.Now().Add(time.Second) }
func (s *ResilientStore) setFloor(n uint64) {
	s.fallback.mu.Lock()
	defer s.fallback.mu.Unlock()
	if n > s.fallback.nextID {
		s.fallback.nextID = n
	}
}
func (s *ResilientStore) recoverLocked() error {
	if s.primary == nil {
		return errors.New("no primary configured")
	}
	if _, err := s.primary.Length(); err != nil {
		s.deactivate()
		return err
	}
	mirror, ok := s.primary.(interface {
		Mirror(Candidate) (Candidate, error)
	})
	if !ok {
		return errors.New("primary cannot preserve expiry on recovery")
	}
	items := s.fallback.Recent(0)
	for i := len(items) - 1; i >= 0; i-- {
		if _, err := mirror.Mirror(items[i]); err != nil {
			s.deactivate()
			return err
		}
	}
	if source, ok := s.primary.(interface{ LastID() (uint64, error) }); ok {
		floor, err := source.LastID()
		if err != nil {
			s.deactivate()
			return err
		}
		s.setFloor(floor)
	}
	s.identityError = nil
	s.active = true
	return nil
}

// Recover is also available to explicit operational/test callers.
func (s *ResilientStore) Recover() error { s.mu.Lock(); defer s.mu.Unlock(); return s.recoverLocked() }
func (s *ResilientStore) check() {
	if !s.active && time.Now().After(s.retryAt) {
		_ = s.recoverLocked()
	}
}
func (s *ResilientStore) Put(f Candidate) (Candidate, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.check()
	if s.identityError != nil {
		return Candidate{}, fmt.Errorf("%w: initial identity sequence could not be verified", ErrStoreUnavailable)
	}
	if s.active {
		v, e := s.primary.Put(f)
		if e == nil {
			_, _ = s.fallback.Mirror(v)
			return v, nil
		}
		s.deactivate()
	}
	return s.fallback.Put(f)
}
func (s *ResilientStore) RecentCandidates(n int) ([]Candidate, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.check()
	if s.active {
		v, e := s.primary.RecentCandidates(n)
		if e == nil {
			for _, f := range v {
				_, _ = s.fallback.Mirror(f)
			}
			return v, nil
		}
		s.deactivate()
	}
	return s.fallback.RecentCandidates(n)
}
func (s *ResilientStore) CandidateForAccount(a string) (Candidate, bool, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.check()
	if s.active {
		v, ok, e := s.primary.CandidateForAccount(a)
		if e == nil {
			if ok {
				_, _ = s.fallback.Mirror(v)
			}
			return v, ok, nil
		}
		s.deactivate()
	}
	return s.fallback.CandidateForAccount(a)
}
func (s *ResilientStore) Length() (int, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.check()
	if s.active {
		v, e := s.primary.Length()
		if e == nil {
			return v, nil
		}
		s.deactivate()
	}
	return s.fallback.Length()
}
func (s *ResilientStore) DroppedCount() (uint64, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.active {
		v, e := s.primary.DroppedCount()
		if e == nil {
			return v, nil
		}
		s.deactivate()
	}
	return s.fallback.DroppedCount()
}
func (s *ResilientStore) Backend() string {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.active {
		return "redis"
	}
	return "memory"
}
