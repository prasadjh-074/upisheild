package eventtimev2

import (
	"testing"

	"upishield/internal/graph"
)

func TestNoPriorInboundUsesSentinel(t *testing.T) {
	s := NewState(8)
	lag, fraction, err := s.Features(100, 1, 20)
	if err != nil || lag != NoPriorInboundLag || fraction != 0 {
		t.Fatalf("got lag=%d fraction=%v err=%v", lag, fraction, err)
	}
}

func TestInboundThenOutgoing(t *testing.T) {
	s := NewState(8)
	if err := s.ApplyGroup(100, []graph.CompactTx{{Timestamp: 100, FromID: 2, ToID: 1, Amount: 100}}); err != nil {
		t.Fatal(err)
	}
	lag, fraction, err := s.Features(160, 1, 25)
	if err != nil || lag != 60 || fraction != .25 {
		t.Fatalf("got lag=%d fraction=%v err=%v", lag, fraction, err)
	}
}

func TestMultipleInboundAndLookbackEviction(t *testing.T) {
	s := NewState(8)
	if err := s.ApplyGroup(0, []graph.CompactTx{{Timestamp: 0, ToID: 1, Amount: 40}}); err != nil {
		t.Fatal(err)
	}
	if err := s.ApplyGroup(100, []graph.CompactTx{{Timestamp: 100, ToID: 1, Amount: 60}}); err != nil {
		t.Fatal(err)
	}
	lag, fraction, err := s.Features(3600, 1, 50)
	if err != nil || lag != 3500 || fraction != .5 {
		t.Fatalf("boundary record got lag=%d fraction=%v err=%v", lag, fraction, err)
	}
	lag, fraction, err = s.Features(3701, 1, 50)
	if err != nil || lag != NoPriorInboundLag || fraction != 0 || s.ActiveRecordCount() != 0 {
		t.Fatalf("expired records got lag=%d fraction=%v active=%d err=%v", lag, fraction, s.ActiveRecordCount(), err)
	}
}

func TestSameTimestampIsolationAndClipping(t *testing.T) {
	s := NewState(8)
	if err := s.ApplyGroup(100, []graph.CompactTx{{Timestamp: 100, ToID: 2, Amount: 10}}); err != nil {
		t.Fatal(err)
	}
	lag, fraction, err := s.Features(200, 2, 20)
	if err != nil || lag != 100 || fraction != 1 {
		t.Fatalf("clipped fraction got lag=%d fraction=%v err=%v", lag, fraction, err)
	}
	if _, _, err := s.Features(300, 99, 1); err == nil {
		t.Fatal("expected capacity error")
	}
	// Two rows at timestamp 400 both see the state before the group.
	firstLag, firstFrac, _ := s.Features(400, 3, 10)
	secondLag, secondFrac, _ := s.Features(400, 3, 10)
	if err := s.ApplyGroup(400, []graph.CompactTx{{Timestamp: 400, ToID: 3, Amount: 10}}); err != nil {
		t.Fatal(err)
	}
	if firstLag != NoPriorInboundLag || firstFrac != 0 || secondLag != NoPriorInboundLag || secondFrac != 0 {
		t.Fatalf("same timestamp leaked state: first=(%d,%v) second=(%d,%v)", firstLag, firstFrac, secondLag, secondFrac)
	}
}
