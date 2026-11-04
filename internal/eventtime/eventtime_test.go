package eventtime

import (
	"errors"
	"reflect"
	"testing"

	"upishield/internal/graph"
)

func TestSortTransactionsByTimestampThenSourceRow(t *testing.T) {
	transactions := []Transaction{
		{Timestamp: 20, SourceRowPosition: 1},
		{Timestamp: 10, SourceRowPosition: 9},
		{Timestamp: 10, SourceRowPosition: 2},
		{Timestamp: 20, SourceRowPosition: 0},
	}
	SortTransactions(transactions)
	want := []Transaction{
		{Timestamp: 10, SourceRowPosition: 2},
		{Timestamp: 10, SourceRowPosition: 9},
		{Timestamp: 20, SourceRowPosition: 0},
		{Timestamp: 20, SourceRowPosition: 1},
	}
	if !reflect.DeepEqual(transactions, want) {
		t.Fatalf("sorted transactions=%+v, want %+v", transactions, want)
	}
}

func TestSameTimestampTransactionsSharePreGroupState(t *testing.T) {
	transactions := []Transaction{
		{Timestamp: 100, FromID: 1, ToID: 2, Amount: 100, Label: 0, SourceRowPosition: 0},
		{Timestamp: 100, FromID: 2, ToID: 3, Amount: 100, Label: 1, SourceRowPosition: 1},
		{Timestamp: 110, FromID: 2, ToID: 4, Amount: 50, Label: 0, SourceRowPosition: 2},
	}
	g := graph.NewSlidingGraph(8, 86400)
	type emitted struct {
		tx       Transaction
		features []string
	}
	var rows []emitted
	err := WalkFeatures(transactions, g, func(_ int64, tx Transaction, features []string) error {
		rows = append(rows, emitted{tx: tx, features: append([]string(nil), features...)})
		return nil
	})
	if err != nil {
		t.Fatal(err)
	}
	if len(rows) != 3 {
		t.Fatalf("emitted %d rows, want 3", len(rows))
	}
	for i := 0; i < 2; i++ {
		if rows[i].features[2] != "0.00" || rows[i].features[3] != "0.00" || rows[i].features[4] != "0" || rows[i].features[5] != "0" {
			t.Fatalf("same-timestamp row %d observed group graph updates: %v", i, rows[i].features)
		}
	}
	if rows[2].features[2] != "100.00" || rows[2].features[3] != "100.00" || rows[2].features[4] != "1" || rows[2].features[5] != "1" {
		t.Fatalf("later timestamp did not observe completed prior group: %v", rows[2].features)
	}
}

func TestFutureEventDoesNotAffectEarlierFeatures(t *testing.T) {
	first := Transaction{Timestamp: 100, FromID: 1, ToID: 2, Amount: 100, SourceRowPosition: 0}
	future := Transaction{Timestamp: 1000, FromID: 1, ToID: 3, Amount: 500, SourceRowPosition: 1}
	buildFirst := func(transactions []Transaction) []string {
		g := graph.NewSlidingGraph(8, 86400)
		var firstFeatures []string
		err := WalkFeatures(transactions, g, func(position int64, tx Transaction, features []string) error {
			if position == 0 {
				firstFeatures = append([]string(nil), features...)
			}
			return nil
		})
		if err != nil {
			t.Fatal(err)
		}
		return firstFeatures
	}
	withFuture := []Transaction{first, future}
	SortTransactions(withFuture)
	withoutFuture := []Transaction{first}
	if got, want := buildFirst(withFuture), buildFirst(withoutFuture); !reflect.DeepEqual(got, want) {
		t.Fatalf("future event changed earlier features: got=%v want=%v", got, want)
	}
}

func TestWatermarkBufferKeepsTimestampGroupsTogetherAndReportsLate(t *testing.T) {
	buffer, err := NewWatermarkBuffer(1, 8)
	if err != nil {
		t.Fatal(err)
	}
	for _, tx := range []Transaction{
		{Timestamp: 10, SourceRowPosition: 2},
		{Timestamp: 10, SourceRowPosition: 1},
	} {
		ready, late, err := buffer.Add(tx)
		if err != nil || late || len(ready) != 0 {
			t.Fatalf("timestamp group was released early: ready=%v late=%t err=%v", ready, late, err)
		}
	}
	ready, late, err := buffer.Add(Transaction{Timestamp: 12, SourceRowPosition: 3})
	if err != nil || late {
		t.Fatalf("add watermark-advancing event: late=%t err=%v", late, err)
	}
	if len(ready) != 2 || ready[0].SourceRowPosition != 1 || ready[1].SourceRowPosition != 2 {
		t.Fatalf("equal-timestamp rows not released together in source-row order: %+v", ready)
	}
	_, late, err = buffer.Add(Transaction{Timestamp: 10, SourceRowPosition: 0})
	if err != nil || !late || buffer.LateEvents() != 1 {
		t.Fatalf("behind-watermark event not counted as late: late=%t count=%d err=%v", late, buffer.LateEvents(), err)
	}
	flushed := buffer.Flush()
	if len(flushed) != 1 || flushed[0].Timestamp != 12 {
		t.Fatalf("flush returned %+v, want the pending t=12 event", flushed)
	}
}

func TestWatermarkBufferCapacityAppliesBackpressureWithoutDropping(t *testing.T) {
	buffer, err := NewWatermarkBuffer(100, 1)
	if err != nil {
		t.Fatal(err)
	}
	if _, late, err := buffer.Add(Transaction{Timestamp: 10, SourceRowPosition: 0}); err != nil || late {
		t.Fatalf("first add failed: late=%t err=%v", late, err)
	}
	_, late, err := buffer.Add(Transaction{Timestamp: 11, SourceRowPosition: 1})
	if !errors.Is(err, ErrWatermarkBufferFull) || late || buffer.PendingEvents() != 1 {
		t.Fatalf("full buffer did not reject without dropping: late=%t pending=%d err=%v", late, buffer.PendingEvents(), err)
	}
	if got := buffer.Flush(); len(got) != 1 || got[0].SourceRowPosition != 0 {
		t.Fatalf("flush lost the accepted event: %+v", got)
	}
}
