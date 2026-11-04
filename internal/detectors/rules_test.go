package detectors

import (
	"math"
	"testing"

	"upishield/internal/graph"
)

func TestSynopsisPassThroughUsesCurrentEdgeAndRoundsRatio(t *testing.T) {
	g := graph.NewSlidingGraph(32, 24*60*60)
	for _, tx := range []graph.CompactTx{
		{Timestamp: 0, FromID: 1, ToID: 10, Amount: 20000},
		{Timestamp: 20 * 60, FromID: 2, ToID: 10, Amount: 15000},
		{Timestamp: 45 * 60, FromID: 3, ToID: 10, Amount: 25000},
		{Timestamp: 65 * 60, FromID: 10, ToID: 11, Amount: 19000},
		{Timestamp: 70 * 60, FromID: 10, ToID: 12, Amount: 19000},
	} {
		g.Ingest(tx)
	}
	current := graph.CompactTx{Timestamp: 90 * 60, FromID: 10, ToID: 13, Amount: 19500}
	projected := graph.ProjectAccountNode(&g.Nodes[10], 10, current)
	ratio := projected.OutAmountWindow / projected.InAmountWindow
	if math.Abs(projected.InAmountWindow-60000) > 1e-9 || math.Abs(projected.OutAmountWindow-57500) > 1e-9 {
		t.Fatalf("projected amounts in=%v out=%v, want 60000 and 57500", projected.InAmountWindow, projected.OutAmountWindow)
	}
	if math.Abs(ratio-(57500.0/60000.0)) > 1e-12 {
		t.Fatalf("projected pass-through ratio=%v, want %v", ratio, 57500.0/60000.0)
	}
	ok, reasons := CheckMuleRiskForTransaction(10, &g.Nodes[10], current)
	if !ok || reasons != "PASSTHRU_96,FANIN_3,FANOUT_3,HOLD_45M" {
		t.Fatalf("candidate=%v reasons=%q, want exact synopsis reasons", ok, reasons)
	}
}
