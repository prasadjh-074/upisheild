package graph

import "math"

// CompactTx is the memory-optimized transaction using uint32 account IDs.
type CompactTx struct {
	Timestamp int64
	FromID    uint32
	ToID      uint32
	Amount    float64
	// Optional recorded-ledger sides. Zero values preserve historical semantics.
	ReceivedAmount         float64
	SeparateReceivedAmount bool
	OmitIncoming           bool
	OmitOutgoing           bool
}

// IncomingAmount uses the recorded credit value when explicitly supplied.
func (tx CompactTx) IncomingAmount() float64 {
	if tx.SeparateReceivedAmount {
		return tx.ReceivedAmount
	}
	return tx.Amount
}

// ActiveEdge is one transaction that is still inside the rolling source-order
// window. The links are private so graph maintenance always goes through
// SlidingGraph.Ingest and expired links cannot be retained accidentally.
type ActiveEdge struct {
	Transaction CompactTx
	outPrev     *ActiveEdge
	outNext     *ActiveEdge
	inPrev      *ActiveEdge
	inNext      *ActiveEdge
}

// AccountNode holds rolling account statistics. Peer references count active
// transactions, while InDegree and OutDegree count distinct active peers.
type AccountNode struct {
	InAmountWindow  float64
	OutAmountWindow float64
	LastInTimestamp int64
	InDegree        int
	OutDegree       int
	// InTxCount and OutTxCount preserve the model's historical multi-edge
	// degree feature values. InDegree and OutDegree count distinct peers.
	InTxCount  int
	OutTxCount int

	inPeerRefs  map[uint32]uint32
	outPeerRefs map[uint32]uint32
	inHead      *ActiveEdge
	outHead     *ActiveEdge
}

// ProjectAccountNode returns the account state that would result from adding
// tx to node, without mutating the rolling graph. Replayers use this to make
// the current edge visible to detectors while keeping equal-timestamp rows
// isolated from one another until the whole timestamp group is applied.
func ProjectAccountNode(node *AccountNode, accountID uint32, tx CompactTx) AccountNode {
	if node == nil {
		return AccountNode{}
	}
	projected := *node
	if tx.FromID == accountID && !tx.OmitOutgoing {
		projected.OutAmountWindow += tx.Amount
		projected.OutTxCount++
		if node.outPeerRefs == nil || node.outPeerRefs[tx.ToID] == 0 {
			projected.OutDegree++
		}
	}
	if tx.ToID == accountID && !tx.OmitIncoming {
		projected.InAmountWindow += tx.IncomingAmount()
		projected.InTxCount++
		projected.LastInTimestamp = tx.Timestamp
		if node.inPeerRefs == nil || node.inPeerRefs[tx.FromID] == 0 {
			projected.InDegree++
		}
	}
	return projected
}

// SlidingGraph maintains a rolling source-order transaction queue and active
// adjacency links. Ingest evicts from the queue head using the current
// transaction's timestamp as the cutoff; it does not reorder input and does
// not claim strict event-time semantics.
type SlidingGraph struct {
	Nodes      []AccountNode
	TxWindow   []*ActiveEdge
	HeadIndex  int
	WindowSecs int64
	Evicted    uint64
}

func NewSlidingGraph(maxAccounts int, windowSecs int64) *SlidingGraph {
	return &SlidingGraph{
		Nodes:      make([]AccountNode, maxAccounts),
		TxWindow:   make([]*ActiveEdge, 0),
		WindowSecs: windowSecs,
	}
}

// Ingest appends a transaction, updates rolling totals and peer counts, and
// removes expired queue entries and their adjacency links. Insert and eviction
// touch a constant number of nodes/links; periodic queue compaction is
// amortized O(1) per transaction.
func (g *SlidingGraph) Ingest(tx CompactTx) {
	g.AdvanceTime(tx.Timestamp)

	edge := &ActiveEdge{Transaction: tx}
	g.add(edge)
	g.TxWindow = append(g.TxWindow, edge)
	g.compactQueue()
}

// AdvanceTime expires edges outside the rolling window without inserting a
// transaction. Event-time feature extraction calls this before deriving a
// timestamp group's features so stale state is not visible to that group.
func (g *SlidingGraph) AdvanceTime(timestamp int64) {
	cutoff := timestamp - g.WindowSecs
	for g.HeadIndex < len(g.TxWindow) && g.TxWindow[g.HeadIndex].Transaction.Timestamp < cutoff {
		edge := g.TxWindow[g.HeadIndex]
		g.evict(edge)
		g.TxWindow[g.HeadIndex] = nil // release the consumed queue reference immediately
		g.HeadIndex++
		g.Evicted++
	}
	g.compactQueue()
}

func (g *SlidingGraph) add(edge *ActiveEdge) {
	tx := edge.Transaction
	if !tx.OmitOutgoing {
		from := &g.Nodes[tx.FromID]
		from.OutAmountWindow += tx.Amount
		from.OutTxCount++
		if from.outPeerRefs == nil {
			from.outPeerRefs = make(map[uint32]uint32)
		}
		if from.outPeerRefs[tx.ToID] == 0 {
			from.OutDegree++
		}
		from.outPeerRefs[tx.ToID]++
		edge.outNext = from.outHead
		if from.outHead != nil {
			from.outHead.outPrev = edge
		}
		from.outHead = edge
	}
	if !tx.OmitIncoming {
		to := &g.Nodes[tx.ToID]
		to.InAmountWindow += tx.IncomingAmount()
		to.InTxCount++
		to.LastInTimestamp = tx.Timestamp
		if to.inPeerRefs == nil {
			to.inPeerRefs = make(map[uint32]uint32)
		}
		if to.inPeerRefs[tx.FromID] == 0 {
			to.InDegree++
		}
		to.inPeerRefs[tx.FromID]++
		edge.inNext = to.inHead
		if to.inHead != nil {
			to.inHead.inPrev = edge
		}
		to.inHead = edge
	}
}

func (g *SlidingGraph) evict(edge *ActiveEdge) {
	tx := edge.Transaction
	if !tx.OmitOutgoing {
		from := &g.Nodes[tx.FromID]
		from.OutAmountWindow = subtractNonNegative(from.OutAmountWindow, tx.Amount)
		if from.OutTxCount > 0 {
			from.OutTxCount--
		}
		if from.OutTxCount == 0 {
			from.OutAmountWindow = 0
		}
		if edge.outPrev != nil {
			edge.outPrev.outNext = edge.outNext
		} else {
			from.outHead = edge.outNext
		}
		if edge.outNext != nil {
			edge.outNext.outPrev = edge.outPrev
		}
		decrementPeer(from.outPeerRefs, tx.ToID, &from.OutDegree)
	}
	if !tx.OmitIncoming {
		to := &g.Nodes[tx.ToID]
		to.InAmountWindow = subtractNonNegative(to.InAmountWindow, tx.IncomingAmount())
		if to.InTxCount > 0 {
			to.InTxCount--
		}
		if to.InTxCount == 0 {
			to.InAmountWindow = 0
		}
		if edge.inPrev != nil {
			edge.inPrev.inNext = edge.inNext
		} else {
			to.inHead = edge.inNext
			if to.inHead == nil {
				to.LastInTimestamp = 0
			} else {
				to.LastInTimestamp = to.inHead.Transaction.Timestamp
			}
		}
		if edge.inNext != nil {
			edge.inNext.inPrev = edge.inPrev
		}
		decrementPeer(to.inPeerRefs, tx.FromID, &to.InDegree)
	}
	edge.outPrev, edge.outNext, edge.inPrev, edge.inNext = nil, nil, nil, nil
}

func decrementPeer(refs map[uint32]uint32, peer uint32, degree *int) {
	count := refs[peer]
	if count <= 1 {
		if count == 1 {
			delete(refs, peer)
			if *degree > 0 {
				*degree--
			}
		}
		return
	}
	refs[peer] = count - 1
}

func subtractNonNegative(total, amount float64) float64 {
	remaining := total - amount
	if remaining <= 1e-9 || math.IsNaN(remaining) {
		return 0
	}
	return remaining
}

// compactQueue discards consumed queue slots. At a compaction point at least
// half the backing slice is consumed, so copying the live tail is amortized
// O(1) per eviction. The queue's retained length is bounded by active entries
// plus fewer than 1024 not-yet-compacted entries.
func (g *SlidingGraph) compactQueue() {
	if g.HeadIndex == len(g.TxWindow) {
		g.TxWindow = nil
		g.HeadIndex = 0
		return
	}
	if g.HeadIndex < 1024 || g.HeadIndex*2 < len(g.TxWindow) {
		return
	}
	active := len(g.TxWindow) - g.HeadIndex
	compacted := make([]*ActiveEdge, active, active*2)
	copy(compacted, g.TxWindow[g.HeadIndex:])
	g.TxWindow = compacted
	g.HeadIndex = 0
}

// ActiveTransactionCount returns the number of transactions currently held in
// the rolling window.
func (g *SlidingGraph) ActiveTransactionCount() int {
	return len(g.TxWindow) - g.HeadIndex
}

// TotalEvicted returns the cumulative count of source-order queue entries
// evicted so far. HeadIndex remains a local queue pointer and may reset during
// compaction.
func (g *SlidingGraph) TotalEvicted() uint64 { return g.Evicted }

// RecentIncoming returns at most limit active incoming transactions for acctID
// in reverse ingestion order (newest source row first). This bounds temporal
// detector branching while preserving the source-order replay semantics.
func (g *SlidingGraph) RecentIncoming(acctID uint32, limit int) []CompactTx {
	transactions, _ := g.RecentIncomingWithOverflow(acctID, limit)
	return transactions
}

// RecentIncomingWithOverflow returns at most limit active incoming
// transactions and reports whether the account has additional active edges.
// The count comes from the incrementally maintained transaction count, so
// checking the branching cap does not scan the remaining adjacency list.
func (g *SlidingGraph) RecentIncomingWithOverflow(acctID uint32, limit int) ([]CompactTx, bool) {
	if limit <= 0 {
		return nil, g.Nodes[acctID].InTxCount > 0
	}
	result := make([]CompactTx, 0, limit)
	for edge := g.Nodes[acctID].inHead; edge != nil && len(result) < limit; edge = edge.inNext {
		result = append(result, edge.Transaction)
	}
	return result, g.Nodes[acctID].InTxCount > len(result)
}
