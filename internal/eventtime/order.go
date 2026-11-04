package eventtime

import "sort"

// Transaction is one source-row transaction with traceable zero-based origin.
// SourceRowPosition is ordering metadata and must never enter model features.
type Transaction struct {
	Timestamp         int64
	FromID            uint32
	ToID              uint32
	Amount            float64
	Label             int8
	SourceRowPosition int64
}

// SortTransactions orders by event timestamp and then original source row.
func SortTransactions(transactions []Transaction) {
	sort.Slice(transactions, func(i, j int) bool {
		if transactions[i].Timestamp != transactions[j].Timestamp {
			return transactions[i].Timestamp < transactions[j].Timestamp
		}
		return transactions[i].SourceRowPosition < transactions[j].SourceRowPosition
	})
}

// IsSorted reports whether transactions follow the deterministic event-time
// ordering rule.
func IsSorted(transactions []Transaction) bool {
	for i := 1; i < len(transactions); i++ {
		previous, current := transactions[i-1], transactions[i]
		if previous.Timestamp > current.Timestamp ||
			(previous.Timestamp == current.Timestamp && previous.SourceRowPosition > current.SourceRowPosition) {
			return false
		}
	}
	return true
}
