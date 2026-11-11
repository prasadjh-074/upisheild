package eventtime

import (
	"fmt"
	"strconv"

	"upishield/internal/detectors"
	"upishield/internal/graph"
)

// WalkFeatures derives every row in an equal-timestamp group from the same
// pre-group graph state, emits those rows in source-row tie order, and only then
// applies the group's transactions to the graph.
func WalkFeatures(transactions []Transaction, g *graph.SlidingGraph, emit func(eventTimePosition int64, tx Transaction, features []string) error) error {
	return walkFeatures(transactions, g, emit, false)
}

// WalkEventTimeV3Features derives corrected 24-hour amount and distinct-peer
// features. It advances expiration to the start of each timestamp group,
// derives all rows from that group's pre-ingest graph state, then ingests the
// group. The legacy walk intentionally remains available for reproducing the
// existing model's feature semantics.
func WalkEventTimeV3Features(transactions []Transaction, g *graph.SlidingGraph, emit func(eventTimePosition int64, tx Transaction, features []string) error) error {
	return walkFeatures(transactions, g, emit, true)
}

func walkFeatures(transactions []Transaction, g *graph.SlidingGraph, emit func(eventTimePosition int64, tx Transaction, features []string) error, corrected bool) error {
	if g == nil {
		return fmt.Errorf("event-time graph is nil")
	}
	if emit == nil {
		return fmt.Errorf("event-time feature emitter is nil")
	}
	if !IsSorted(transactions) {
		return fmt.Errorf("transactions are not sorted by timestamp and source-row position")
	}
	var eventTimePosition int64
	for groupStart := 0; groupStart < len(transactions); {
		groupEnd := groupStart + 1
		timestamp := transactions[groupStart].Timestamp
		for groupEnd < len(transactions) && transactions[groupEnd].Timestamp == timestamp {
			groupEnd++
		}
		if corrected {
			g.AdvanceTime(timestamp)
		}

		for i := groupStart; i < groupEnd; i++ {
			tx := transactions[i]
			if tx.Label != 0 && tx.Label != 1 {
				return fmt.Errorf("source row %d has label %d, want 0 or 1", tx.SourceRowPosition, tx.Label)
			}
			compact := toCompact(tx)
			var features []string
			if corrected {
				features = detectors.ExtractEventTimeV3Features(compact, &g.Nodes[tx.FromID], &g.Nodes[tx.ToID])
			} else {
				features = detectors.ExtractFeatures(compact, &g.Nodes[tx.FromID], &g.Nodes[tx.ToID])
			}
			features = append(features, strconv.FormatInt(int64(tx.Label), 10))
			if err := emit(eventTimePosition, tx, features); err != nil {
				return fmt.Errorf("emit event-time row %d (source row %d): %w", eventTimePosition, tx.SourceRowPosition, err)
			}
			eventTimePosition++
		}
		for i := groupStart; i < groupEnd; i++ {
			g.Ingest(toCompact(transactions[i]))
		}
		groupStart = groupEnd
	}
	return nil
}

func toCompact(tx Transaction) graph.CompactTx {
	return graph.CompactTx{Timestamp: tx.Timestamp, FromID: tx.FromID, ToID: tx.ToID, Amount: tx.Amount}
}
