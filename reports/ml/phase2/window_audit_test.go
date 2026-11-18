package phase2_test

import (
	"reflect"
	"testing"
	"upishield/internal/eventtime"
	"upishield/internal/graph"
)

func rows(t *testing.T, txs []eventtime.Transaction, corrected bool) [][]string {
	t.Helper()
	g := graph.NewSlidingGraph(8, 86400)
	var out [][]string
	emit := func(_ int64, _ eventtime.Transaction, f []string) error {
		out = append(out, append([]string(nil), f...))
		return nil
	}
	var err error
	if corrected {
		err = eventtime.WalkEventTimeV3Features(txs, g, emit)
	} else {
		err = eventtime.WalkFeatures(txs, g, emit)
	}
	if err != nil {
		t.Fatal(err)
	}
	return out
}
func TestLegacyStaleStateAndCorrectedExpiry(t *testing.T) {
	txs := []eventtime.Transaction{{Timestamp: 100, FromID: 1, ToID: 2, Amount: 10}, {Timestamp: 86501, FromID: 2, ToID: 3, Amount: 5, SourceRowPosition: 1}}
	legacy := rows(t, txs, false)
	corrected := rows(t, txs, true)
	if legacy[1][2] != "10.00" || corrected[1][2] != "0.00" {
		t.Fatalf("legacy=%v corrected=%v", legacy[1], corrected[1])
	}
	t.Log("verified legacy retains expired inbound amount 10; corrected path emits 0")
}
func TestCorrectedWindowBoundaryAndSameTimeIsolation(t *testing.T) {
	for _, tc := range []struct {
		time int64
		want string
	}{{86500, "10.00"}, {86501, "0.00"}} {
		got := rows(t, []eventtime.Transaction{{Timestamp: 100, FromID: 1, ToID: 2, Amount: 10}, {Timestamp: tc.time, FromID: 2, ToID: 3, Amount: 5, SourceRowPosition: 1}}, true)
		if got[1][2] != tc.want {
			t.Fatalf("time=%d got=%s want=%s", tc.time, got[1][2], tc.want)
		}
	}
	txs := []eventtime.Transaction{{Timestamp: 100, FromID: 1, ToID: 2, Amount: 10}, {Timestamp: 100, FromID: 2, ToID: 3, Amount: 5, SourceRowPosition: 1}}
	if got := rows(t, txs, true); got[1][2] != "0.00" {
		t.Fatal("same-time leakage", got)
	}
}
func TestCorrectedFutureNoninterferenceDeterminismAndOrdering(t *testing.T) {
	txs := []eventtime.Transaction{{Timestamp: 100, FromID: 1, ToID: 2, Amount: 10}, {Timestamp: 101, FromID: 2, ToID: 3, Amount: 5, SourceRowPosition: 1}}
	a := rows(t, txs, true)
	b := rows(t, txs, true)
	if !reflect.DeepEqual(a, b) {
		t.Fatal("nondeterministic")
	}
	txs = append(txs, eventtime.Transaction{Timestamp: 1000, FromID: 3, ToID: 1, Amount: 99, SourceRowPosition: 2})
	if c := rows(t, txs, true); !reflect.DeepEqual(a, c[:2]) {
		t.Fatal("future affected past")
	}
	txs[0], txs[2] = txs[2], txs[0]
	if eventtime.IsSorted(txs) {
		t.Fatal("unsorted accepted")
	}
	eventtime.SortTransactions(txs)
	if !eventtime.IsSorted(txs) {
		t.Fatal("sort failed")
	}
}
