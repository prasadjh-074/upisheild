// Package samldtransfer builds shared, causal graph features for an offline benchmark.
package samldtransfer

import (
	"cmp"
	"fmt"
	"slices"
)

const Version = "shared-graph-v1"

var windows = [...]int64{3600, 21600, 86400}
var formatNames = [...]string{"ACH", "Cheque", "Credit Card", "Debit Card", "Cash", "Cash Deposit", "Cash Withdrawal", "Cross-border", "Wire", "Bitcoin", "Reinvestment"}

const fieldsPerEndpoint = 5
const fieldsPerWindow = 2*fieldsPerEndpoint + 1
const FeatureCount = fieldsPerWindow * len(windows)
const IndexRecordBytes = 13

// Event contains no raw amount, label, or typology. Format is output metadata.
type Event struct {
	Timestamp int64
	Sender    uint32
	Receiver  uint32
	SourceRow uint32
	Format    uint8
}

type Schema struct {
	Version      string   `json:"version"`
	Windows      []int64  `json:"window_seconds"`
	Features     []string `json:"feature_columns"`
	FeatureFile  string   `json:"feature_file_layout"`
	IndexFile    string   `json:"row_index_layout"`
	Formats      []string `json:"payment_format_codes"`
	Boundary     string   `json:"history_boundary"`
	MissingLag   int      `json:"missing_activity_seconds"`
	SelfTransfer string   `json:"self_transfer_policy"`
}

func FeatureSchema() Schema {
	names := make([]string, 0, FeatureCount)
	for _, seconds := range windows {
		for _, role := range []string{"sender", "receiver"} {
			for _, name := range []string{"in_transfers", "out_transfers", "in_peers", "out_peers", "seconds_since_activity"} {
				names = append(names, fmt.Sprintf("%s_%s_%ds", role, name, seconds))
			}
		}
		names = append(names, fmt.Sprintf("pair_prior_transfers_%ds", seconds))
	}
	return Schema{
		Version: Version, Windows: slices.Clone(windows[:]), Features: names, Formats: slices.Clone(formatNames[:]),
		FeatureFile: "features.f32: row-major little-endian float32, 33 columns, no header",
		IndexFile:   "rows.bin: little-endian int64 timestamp, uint32 zero-based source row, uint8 payment format code, no padding or header",
		Boundary:    "[t-W,t); expire first; derive all rows at timestamp t before ingesting any of them",
		MissingLag:  -1, SelfTransfer: "count as a transfer on each side and in the directed pair; omit from distinct counterparties",
	}
}

func eventCompare(a, b Event) int {
	if a.Timestamp != b.Timestamp {
		return cmp.Compare(a.Timestamp, b.Timestamp)
	}
	return cmp.Compare(a.SourceRow, b.SourceRow)
}

type endpoint struct {
	latest            int64
	in, out           uint32
	inPeers, outPeers uint32
}

type windowState struct {
	nodes []endpoint
	pairs map[uint64]uint32
	head  int
}

func pairKey(tx Event) uint64 { return uint64(tx.Sender)<<32 | uint64(tx.Receiver) }

func (w *windowState) insert(row Event) {
	u, v := &w.nodes[row.Sender], &w.nodes[row.Receiver]
	u.out++
	v.in++
	u.latest, v.latest = row.Timestamp, row.Timestamp
	key := pairKey(row)
	if w.pairs[key] == 0 && row.Sender != row.Receiver {
		u.outPeers++
		v.inPeers++
	}
	w.pairs[key]++
}

func (w *windowState) expire(row Event) {
	u, v := &w.nodes[row.Sender], &w.nodes[row.Receiver]
	u.out--
	v.in--
	key := pairKey(row)
	if count := w.pairs[key]; count > 1 {
		w.pairs[key] = count - 1
	} else {
		delete(w.pairs, key)
		if row.Sender != row.Receiver {
			u.outPeers--
			v.inPeers--
		}
	}
}

func writeEndpoint(out []float32, n endpoint, ts int64) {
	out[0], out[1] = float32(n.in), float32(n.out)
	out[2], out[3] = float32(n.inPeers), float32(n.outPeers)
	out[4] = -1
	if n.in != 0 || n.out != 0 {
		out[4] = float32(ts - n.latest)
	}
}

type WindowStats struct {
	Seconds   int64 `json:"seconds"`
	Expired   int   `json:"expired_rows"`
	MaxActive int   `json:"maximum_active_rows"`
}

type ReplayStats struct {
	Rows       int           `json:"rows"`
	Groups     int           `json:"timestamp_groups"`
	LargestTie int           `json:"largest_timestamp_group"`
	Windows    []WindowStats `json:"rolling_window_stats"`
}

func checkInput(events []Event, accounts int) error {
	if len(events) == 0 || len(events) > 1<<24 || accounts < 1 {
		return fmt.Errorf("invalid row or account count for exact float32 count features")
	}
	seen := make([]bool, len(events))
	for i, row := range events {
		if int(row.Sender) >= accounts || int(row.Receiver) >= accounts || int(row.Format) >= len(formatNames) {
			return fmt.Errorf("event %d has an invalid account or format code", i)
		}
		if int(row.SourceRow) >= len(seen) || seen[row.SourceRow] {
			return fmt.Errorf("event %d has a duplicate or out-of-range source row", i)
		}
		seen[row.SourceRow] = true
		if i > 0 && eventCompare(events[i-1], row) >= 0 {
			return fmt.Errorf("event %d violates timestamp/source-row ordering", i)
		}
	}
	return nil
}

// Replay emits one row per observed transfer. The value buffer is reused.
func Replay(events []Event, accounts int, emit func(Event, []float32) error) (ReplayStats, error) {
	if err := checkInput(events, accounts); err != nil {
		return ReplayStats{}, err
	}
	var states [len(windows)]windowState
	stats := ReplayStats{Windows: make([]WindowStats, len(windows))}
	for i, seconds := range windows {
		states[i] = windowState{nodes: make([]endpoint, accounts), pairs: make(map[uint64]uint32)}
		stats.Windows[i].Seconds = seconds
	}
	var values [FeatureCount]float32
	for begin := 0; begin < len(events); {
		ts := events[begin].Timestamp
		end := begin + 1
		for end < len(events) && events[end].Timestamp == ts {
			end++
		}
		for i, seconds := range windows {
			state := &states[i]
			for state.head < begin && events[state.head].Timestamp < ts-seconds {
				state.expire(events[state.head])
				state.head++
			}
		}
		for _, row := range events[begin:end] {
			for i := range states {
				state := &states[i]
				start := i * fieldsPerWindow
				writeEndpoint(values[start:start+fieldsPerEndpoint], state.nodes[row.Sender], ts)
				writeEndpoint(values[start+fieldsPerEndpoint:start+2*fieldsPerEndpoint], state.nodes[row.Receiver], ts)
				values[start+2*fieldsPerEndpoint] = float32(state.pairs[pairKey(row)])
			}
			if err := emit(row, values[:]); err != nil {
				return stats, err
			}
		}
		for i := range states {
			state := &states[i]
			for _, row := range events[begin:end] {
				state.insert(row)
			}
			stats.Windows[i].Expired = state.head
			stats.Windows[i].MaxActive = max(stats.Windows[i].MaxActive, end-state.head)
		}
		stats.Groups++
		stats.LargestTie = max(stats.LargestTie, end-begin)
		stats.Rows = end
		begin = end
	}
	return stats, nil
}
