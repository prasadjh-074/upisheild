package flags

import "sync"

// ResilientStore uses a primary store while it is healthy and switches to the
// memory store after the first primary operation failure. Successful writes
// are mirrored into memory so an operational Redis outage preserves the
// candidates already seen by the API.
type ResilientStore struct {
	mu       sync.RWMutex
	primary  CandidateStore
	fallback *Store
	active   bool
}

func NewResilientStore(primary CandidateStore, fallback *Store) *ResilientStore {
	if fallback == nil {
		fallback = NewStore(1000)
	}
	return &ResilientStore{primary: primary, fallback: fallback, active: primary != nil}
}

func (s *ResilientStore) Put(flag Candidate) (Candidate, error) {
	if primary := s.currentPrimary(); primary != nil {
		stored, err := primary.Put(flag)
		if err == nil {
			_, _ = s.fallback.Put(stored)
			return stored, nil
		}
		s.deactivate()
	}
	return s.fallback.Put(flag)
}

func (s *ResilientStore) RecentCandidates(limit int) ([]Candidate, error) {
	if primary := s.currentPrimary(); primary != nil {
		result, err := primary.RecentCandidates(limit)
		if err == nil {
			return result, nil
		}
		s.deactivate()
	}
	return s.fallback.RecentCandidates(limit)
}

func (s *ResilientStore) CandidateForAccount(account string) (Candidate, bool, error) {
	if primary := s.currentPrimary(); primary != nil {
		result, found, err := primary.CandidateForAccount(account)
		if err == nil {
			if found {
				_, _ = s.fallback.Put(result)
			}
			return result, found, nil
		}
		s.deactivate()
	}
	return s.fallback.CandidateForAccount(account)
}

func (s *ResilientStore) Length() (int, error) {
	if primary := s.currentPrimary(); primary != nil {
		result, err := primary.Length()
		if err == nil {
			return result, nil
		}
		s.deactivate()
	}
	return s.fallback.Length()
}

func (s *ResilientStore) DroppedCount() (uint64, error) {
	if primary := s.currentPrimary(); primary != nil {
		result, err := primary.DroppedCount()
		if err == nil {
			return result, nil
		}
		s.deactivate()
	}
	return s.fallback.DroppedCount()
}

func (s *ResilientStore) Backend() string {
	if s.currentPrimary() != nil {
		return "redis"
	}
	return "memory"
}

func (s *ResilientStore) currentPrimary() CandidateStore {
	s.mu.RLock()
	defer s.mu.RUnlock()
	if s.active {
		return s.primary
	}
	return nil
}

func (s *ResilientStore) deactivate() {
	s.mu.Lock()
	s.active = false
	s.mu.Unlock()
}
