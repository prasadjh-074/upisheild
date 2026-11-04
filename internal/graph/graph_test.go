package graph

import "testing"

func TestSlidingGraphAmountsInsertAndEvict(t *testing.T) {
	g := NewSlidingGraph(10, 86400)
	base := int64(100000)
	g.Ingest(CompactTx{Timestamp: base, FromID: 1, ToID: 2, Amount: 100})
	g.Ingest(CompactTx{Timestamp: base + 3600, FromID: 2, ToID: 3, Amount: 50})

	if got := g.Nodes[1].OutAmountWindow; got != 100 {
		t.Fatalf("sender total after insert = %f, want 100", got)
	}
	if got := g.Nodes[2].InAmountWindow; got != 100 {
		t.Fatalf("receiver total after insert = %f, want 100", got)
	}
	if got := g.Nodes[2].OutAmountWindow; got != 50 {
		t.Fatalf("second sender total after insert = %f, want 50", got)
	}
	if got := g.Nodes[3].InAmountWindow; got != 50 {
		t.Fatalf("second receiver total after insert = %f, want 50", got)
	}
	if g.Nodes[2].LastInTimestamp != base {
		t.Fatalf("last incoming timestamp = %d, want %d", g.Nodes[2].LastInTimestamp, base)
	}

	g.Ingest(CompactTx{Timestamp: base + 86401, FromID: 3, ToID: 4, Amount: 25})
	if got := g.Nodes[1].OutAmountWindow; got != 0 {
		t.Fatalf("expired sender total = %f, want 0", got)
	}
	if got := g.Nodes[2].InAmountWindow; got != 0 {
		t.Fatalf("expired receiver total = %f, want 0", got)
	}
	if got := g.Nodes[2].OutAmountWindow; got != 50 {
		t.Fatalf("unexpired sender total = %f, want 50", got)
	}
	if g.TotalEvicted() != 1 || g.ActiveTransactionCount() != 2 {
		t.Fatalf("evicted=%d active=%d, want 1 and 2", g.TotalEvicted(), g.ActiveTransactionCount())
	}
}

func TestRepeatedCounterpartyDegreeDecrementsAfterFinalEdge(t *testing.T) {
	g := NewSlidingGraph(10, 10)
	g.Ingest(CompactTx{Timestamp: 100, FromID: 1, ToID: 2, Amount: 100})
	g.Ingest(CompactTx{Timestamp: 105, FromID: 1, ToID: 2, Amount: 50})
	if g.Nodes[1].OutDegree != 1 || g.Nodes[2].InDegree != 1 {
		t.Fatalf("repeated edges should count one unique peer: sender=%d receiver=%d", g.Nodes[1].OutDegree, g.Nodes[2].InDegree)
	}
	if g.Nodes[1].OutTxCount != 2 || g.Nodes[2].InTxCount != 2 {
		t.Fatalf("model edge counts after repeated transfers = sender:%d receiver:%d, want 2 each", g.Nodes[1].OutTxCount, g.Nodes[2].InTxCount)
	}
	if got := g.Nodes[1].outPeerRefs[2]; got != 2 {
		t.Fatalf("sender peer refcount = %d, want 2", got)
	}

	g.Ingest(CompactTx{Timestamp: 111, FromID: 3, ToID: 4, Amount: 5}) // evicts t=100 only
	if g.Nodes[1].OutDegree != 1 || g.Nodes[2].InDegree != 1 {
		t.Fatalf("degree fell before final edge expired: sender=%d receiver=%d", g.Nodes[1].OutDegree, g.Nodes[2].InDegree)
	}
	if g.Nodes[1].OutTxCount != 1 || g.Nodes[2].InTxCount != 1 {
		t.Fatalf("edge counts after first eviction = sender:%d receiver:%d, want 1 each", g.Nodes[1].OutTxCount, g.Nodes[2].InTxCount)
	}
	if got := g.Nodes[1].outPeerRefs[2]; got != 1 {
		t.Fatalf("sender peer refcount after first eviction = %d, want 1", got)
	}
	if g.Nodes[2].LastInTimestamp != 105 {
		t.Fatalf("last incoming timestamp after first eviction = %d, want 105", g.Nodes[2].LastInTimestamp)
	}

	g.Ingest(CompactTx{Timestamp: 116, FromID: 5, ToID: 6, Amount: 5}) // evicts t=105
	if g.Nodes[1].OutDegree != 0 || g.Nodes[2].InDegree != 0 {
		t.Fatalf("degree did not fall after final edge expired: sender=%d receiver=%d", g.Nodes[1].OutDegree, g.Nodes[2].InDegree)
	}
	if g.Nodes[1].OutTxCount != 0 || g.Nodes[2].InTxCount != 0 {
		t.Fatalf("edge counts after final eviction = sender:%d receiver:%d, want 0 each", g.Nodes[1].OutTxCount, g.Nodes[2].InTxCount)
	}
	if _, exists := g.Nodes[1].outPeerRefs[2]; exists {
		t.Fatal("expired peer reference remains in sender map")
	}
	if g.Nodes[2].LastInTimestamp != 0 {
		t.Fatalf("last incoming timestamp after final eviction = %d, want 0", g.Nodes[2].LastInTimestamp)
	}
}

func TestSlidingGraphTotalsAndPeerRefsNeverGoNegative(t *testing.T) {
	g := NewSlidingGraph(10, 3)
	for i := int64(0); i < 1000; i++ {
		g.Ingest(CompactTx{Timestamp: i, FromID: 1, ToID: 2, Amount: 0.1})
		for id := range g.Nodes {
			node := &g.Nodes[id]
			if node.InAmountWindow < 0 || node.OutAmountWindow < 0 || node.InDegree < 0 || node.OutDegree < 0 {
				t.Fatalf("negative rolling state at account %d: %+v", id, node)
			}
			for peer, count := range node.inPeerRefs {
				if count == 0 {
					t.Fatalf("zero inbound reference retained for account %d peer %d", id, peer)
				}
			}
			for peer, count := range node.outPeerRefs {
				if count == 0 {
					t.Fatalf("zero outbound reference retained for account %d peer %d", id, peer)
				}
			}
		}
	}
	if g.Nodes[1].OutAmountWindow < 0 || g.Nodes[2].InAmountWindow < 0 {
		t.Fatal("totals ended negative")
	}
}

func TestSlidingGraphQueueAndAdjacencyStayBoundedAfterEvictions(t *testing.T) {
	const total = 10000
	g := NewSlidingGraph(4, 10)
	for i := int64(0); i < total; i++ {
		g.Ingest(CompactTx{Timestamp: i, FromID: 1, ToID: 2, Amount: 1})
	}
	if got := g.ActiveTransactionCount(); got != 11 {
		t.Fatalf("active transactions = %d, want 11", got)
	}
	if got := len(g.TxWindow); got > g.ActiveTransactionCount()+1023 {
		t.Fatalf("queue retains %d entries for %d active transactions", got, g.ActiveTransactionCount())
	}
	if g.Nodes[1].OutDegree != 1 || g.Nodes[2].InDegree != 1 || g.Nodes[1].outPeerRefs[2] != 11 || g.Nodes[2].inPeerRefs[1] != 11 {
		t.Fatalf("active adjacency/refcount mismatch: sender=%+v receiver=%+v", g.Nodes[1], g.Nodes[2])
	}
	if got := g.RecentIncoming(2, 100); len(got) != 11 {
		t.Fatalf("active incoming edges = %d, want 11", len(got))
	}
}

func BenchmarkSlidingGraphIngest(b *testing.B) {
	g := NewSlidingGraph(1024, 600)
	b.ReportAllocs()
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		from := uint32(i % 512)
		to := from + 512
		g.Ingest(CompactTx{Timestamp: int64(i), FromID: from, ToID: to, Amount: 12.34})
	}
}
