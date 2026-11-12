package graph

import "testing"

func TestLastExpiredMonetaryEdgeLeavesExactlyZero(t *testing.T) {
	g := NewSlidingGraph(3, 100)
	g.Ingest(CompactTx{Timestamp: 100, FromID: 1, ToID: 2, Amount: 166061714364.73})
	g.Ingest(CompactTx{Timestamp: 101, FromID: 1, ToID: 2, Amount: .01})
	g.AdvanceTime(202)
	if g.Nodes[1].OutTxCount != 0 || g.Nodes[2].InTxCount != 0 || g.Nodes[1].OutAmountWindow != 0 || g.Nodes[2].InAmountWindow != 0 {
		t.Fatalf("empty window retains rounded historical money: from=%+v to=%+v", g.Nodes[1], g.Nodes[2])
	}
}
