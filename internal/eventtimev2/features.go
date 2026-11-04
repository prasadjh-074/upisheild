// Package eventtimev2 contains the isolated causal feature state used by the
// event-time v2 experiment. It deliberately does not change event-time v1.
package eventtimev2

import (
	"container/list"
	"fmt"
	"math"

	"upishield/internal/graph"
)

const (
	// InboundLookbackSeconds is the causal lookback for forwarded-fraction.
	InboundLookbackSeconds int64 = 60 * 60
	// NoPriorInboundLag is the safe sentinel when no earlier inbound exists.
	NoPriorInboundLag int64 = -1
	// ForwardedFractionMax bounds a ratio whose numerator can exceed recorded
	// inbound value because of partial history or unrelated funds.
	ForwardedFractionMax = 1.0
)

type inboundRecord struct {
	timestamp int64
	amount    float64
}

type inboundEntry struct {
	record inboundRecord
	owner  uint32
	elem   *list.Element
}

type accountInbound struct {
	records *list.List
	total   float64
}

// State keeps only inbound records that can still contribute to the one-hour
// feature. It is bounded by the number of inbound transactions in the active
// lookback and evicts from each account's queue in amortized O(1) work.
type State struct {
	accounts []accountInbound
	queue    *list.List
}

func NewState(maxAccounts int) *State {
	if maxAccounts < 1 {
		maxAccounts = 1
	}
	return &State{accounts: make([]accountInbound, maxAccounts), queue: list.New()}
}

func (s *State) ensureAccount(id uint32) (*accountInbound, error) {
	if int(id) >= len(s.accounts) {
		return nil, fmt.Errorf("account %d exceeds v2 state capacity %d", id, len(s.accounts))
	}
	a := &s.accounts[id]
	if a.records == nil {
		a.records = list.New()
	}
	return a, nil
}

func (s *State) evictBefore(timestamp int64) {
	cutoff := timestamp - InboundLookbackSeconds
	for front := s.queue.Front(); front != nil; {
		next := front.Next()
		entry := front.Value.(*inboundEntry)
		if entry.record.timestamp >= cutoff {
			break
		}
		a := &s.accounts[entry.owner]
		a.total -= entry.record.amount
		if a.total < 1e-9 || math.IsNaN(a.total) {
			a.total = 0
		}
		if a.records != nil {
			a.records.Remove(entry.elem)
			if a.records.Len() == 0 {
				a.records = nil
			}
		}
		s.queue.Remove(front)
		front = next
	}
}

// Features returns sender_inbound_lag_seconds and the clipped one-hour
// forwarded fraction using only records strictly earlier than timestamp. Call
// ApplyGroup only after all equal-timestamp rows have been derived.
func (s *State) Features(timestamp int64, sender uint32, amount float64) (int64, float64, error) {
	s.evictBefore(timestamp)
	a, err := s.ensureAccount(sender)
	if err != nil {
		return 0, 0, err
	}
	lag := NoPriorInboundLag
	if back := a.records.Back(); back != nil {
		last := back.Value.(*inboundEntry).record.timestamp
		if last < timestamp {
			lag = timestamp - last
		}
	}
	fraction := 0.0
	if a.total > 0 {
		fraction = amount / a.total
		if fraction < 0 || math.IsNaN(fraction) {
			fraction = 0
		}
		if fraction > ForwardedFractionMax {
			fraction = ForwardedFractionMax
		}
	}
	return lag, fraction, nil
}

// ApplyGroup adds inbound legs only after every row in the timestamp group has
// called Features, preserving same-timestamp isolation.
func (s *State) ApplyGroup(timestamp int64, transactions []graph.CompactTx) error {
	s.evictBefore(timestamp)
	for _, tx := range transactions {
		if int(tx.ToID) >= len(s.accounts) {
			return fmt.Errorf("account %d exceeds v2 state capacity %d", tx.ToID, len(s.accounts))
		}
		a, err := s.ensureAccount(tx.ToID)
		if err != nil {
			return err
		}
		entry := &inboundEntry{record: inboundRecord{timestamp: timestamp, amount: tx.Amount}, owner: tx.ToID}
		entry.elem = a.records.PushBack(entry)
		s.queue.PushBack(entry)
		a.total += tx.Amount
	}
	return nil
}

// ActiveRecordCount is exposed for bounded-state tests and run summaries.
func (s *State) ActiveRecordCount() int {
	count := 0
	for i := range s.accounts {
		if s.accounts[i].records != nil {
			count += s.accounts[i].records.Len()
		}
	}
	return count
}
