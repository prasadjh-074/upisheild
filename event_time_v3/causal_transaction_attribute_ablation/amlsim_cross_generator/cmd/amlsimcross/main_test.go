package main

import (
	"testing"

	"upishield/internal/graph"
)

func TestSameTimestampRowsDoNotSeeEachOther(t *testing.T) {
	g := graph.NewSlidingGraph(16, 86400)
	group := []row{
		{event: 0, source: 0, tx: graph.CompactTx{Timestamp: 1000, FromID: 1, ToID: 9, Amount: 100}},
		{event: 1, source: 1, tx: graph.CompactTx{Timestamp: 1000, FromID: 2, ToID: 9, Amount: 100}},
		{event: 2, source: 2, tx: graph.CompactTx{Timestamp: 1000, FromID: 3, ToID: 9, Amount: 100}},
	}
	signals := scoreGroup(group, g)
	for _, s := range signals {
		for _, code := range s.oneSignal {
			if code == "FANIN_3" || code == "FANIN_4" {
				t.Fatalf("same-timestamp rows leaked into a feature: %q", code)
			}
		}
	}
	for _, r := range group {
		g.Ingest(r.tx)
	}
	next := row{event: 3, source: 3, tx: graph.CompactTx{Timestamp: 1001, FromID: 4, ToID: 9, Amount: 100}}
	after := scoreGroup([]row{next}, g)
	if len(after) != 1 {
		t.Fatalf("got %d output rows, want 1", len(after))
	}
	found := false
	for _, code := range after[0].oneSignal {
		if code == "FANIN_4" {
			found = true
		}
	}
	if !found {
		t.Fatalf("expected prior timestamp group to be visible, got %v", after[0].oneSignal)
	}
}

func TestSignalScoringHasNoLabelInput(t *testing.T) {
	// The event-time mapping's last column is intentionally absent from row and
	// signals structs; identical graph transactions therefore score identically.
	g1 := graph.NewSlidingGraph(8, 86400)
	g2 := graph.NewSlidingGraph(8, 86400)
	x := row{event: 0, source: 0, tx: graph.CompactTx{Timestamp: 5, FromID: 1, ToID: 2, Amount: 10}}
	a := scoreGroup([]row{x}, g1)
	b := scoreGroup([]row{x}, g2)
	if len(a) != 1 || len(b) != 1 || len(a[0].oneSignal) != len(b[0].oneSignal) || len(a[0].twoSignal) != len(b[0].twoSignal) || len(a[0].temporal) != len(b[0].temporal) {
		t.Fatalf("label-independent signal mismatch: %#v versus %#v", a, b)
	}
}
