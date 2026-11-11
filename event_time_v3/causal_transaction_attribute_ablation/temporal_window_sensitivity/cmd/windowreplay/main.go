// Command windowreplay creates label-free train/validation detector signals
// for an isolated temporal graph-window sensitivity study.
package main

import (
	"encoding/csv"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"

	"upishield/internal/detectors"
	"upishield/internal/graph"
)

var expectedHeader = []string{"EventTimePosition", "SourceRowPosition", "Timestamp", "FromID", "ToID", "Amount", "Is_Laundering"}

type transaction struct {
	tx       graph.CompactTx
	eventPos int64
	source   int64
}

type summary struct {
	Study                  string                        `json:"study"`
	Input                  string                        `json:"input"`
	GraphWindowSeconds     int64                         `json:"graph_window_seconds"`
	TemporalWindowSeconds  int64                         `json:"temporal_window_seconds"`
	TrainEndExclusive      int64                         `json:"train_end_exclusive"`
	ValidationEndExclusive int64                         `json:"validation_end_exclusive"`
	RowsRead               int64                         `json:"rows_read_through_validation_end"`
	ValidationRows         int64                         `json:"validation_rows"`
	TestRowsRead           int64                         `json:"test_rows_read"`
	OneSignalCandidates    int64                         `json:"one_signal_candidates"`
	TwoSignalCandidates    int64                         `json:"two_signal_candidates"`
	TemporalCandidates     int64                         `json:"temporal_candidates"`
	MotifCandidates        int64                         `json:"motif_union_candidates"`
	TemporalSearch         detectors.TemporalSearchStats `json:"validation_temporal_search"`
	InputLabelPolicy       string                        `json:"input_label_policy"`
	TimestampPolicy        string                        `json:"timestamp_policy"`
}

func main() {
	mapping := flag.String("mapping", "event_time_v3/ordered_transactions.csv", "timestamp/source-row ordered mapping CSV")
	outDir := flag.String("out-dir", "", "new output directory; must not already exist")
	trainEnd := flag.Int64("train-end", 3046861, "exclusive event-time position where validation begins")
	validationEnd := flag.Int64("validation-end", 4062781, "exclusive event-time position where validation ends")
	window := flag.Int64("window-seconds", 86400, "graph and temporal search window in seconds")
	flag.Parse()
	if *outDir == "" {
		fatal(errors.New("-out-dir is required"))
	}
	if err := run(*mapping, *outDir, *trainEnd, *validationEnd, *window); err != nil {
		fatal(err)
	}
}

func fatal(err error) {
	fmt.Fprintln(os.Stderr, "windowreplay:", err)
	os.Exit(1)
}

func run(mappingPath, outDir string, trainEnd, validationEnd, window int64) error {
	if trainEnd < 0 || validationEnd <= trainEnd || window <= 0 {
		return fmt.Errorf("invalid ranges/window: train-end=%d validation-end=%d window=%d", trainEnd, validationEnd, window)
	}
	if err := os.Mkdir(outDir, 0o755); err != nil {
		return fmt.Errorf("create new output directory (existing paths are refused): %w", err)
	}
	maxID, err := inspectPrefix(mappingPath, validationEnd)
	if err != nil {
		return err
	}
	input, err := os.Open(mappingPath)
	if err != nil {
		return err
	}
	defer input.Close()
	r := csv.NewReader(input)
	if err := readHeader(r); err != nil {
		return err
	}
	graphState := graph.NewSlidingGraph(int(maxID)+1, window)
	candidatePath := filepath.Join(outDir, "signals.csv")
	file, err := os.OpenFile(candidatePath, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o644)
	if err != nil {
		return err
	}
	w := csv.NewWriter(file)
	if err := w.Write([]string{"EventTimePosition", "SourceRowPosition", "Timestamp", "FromID", "ToID", "Amount", "SenderSignals", "ReceiverSignals", "TemporalSignals", "OneSignal", "TwoSignal", "MotifCandidate"}); err != nil {
		_ = file.Close()
		return err
	}
	var stats detectors.TemporalSearchStats
	var oneCount, twoCount, temporalCount, motifCount int64
	var group []transaction
	var rowsRead int64
	for rowsRead < validationEnd {
		row, readErr := r.Read()
		if readErr == io.EOF {
			break
		}
		if readErr != nil {
			_ = file.Close()
			return readErr
		}
		item, err := parse(row)
		if err != nil {
			_ = file.Close()
			return fmt.Errorf("event position %d: %w", rowsRead, err)
		}
		if item.eventPos != rowsRead {
			_ = file.Close()
			return fmt.Errorf("non-contiguous event position: row=%d event=%d", rowsRead, item.eventPos)
		}
		if len(group) > 0 && item.tx.Timestamp != group[0].tx.Timestamp {
			if err := scoreGroup(group, graphState, trainEnd, w, &stats, &oneCount, &twoCount, &temporalCount, &motifCount); err != nil {
				_ = file.Close()
				return err
			}
			group = group[:0]
		}
		group = append(group, item)
		rowsRead++
	}
	if rowsRead != validationEnd {
		_ = file.Close()
		return fmt.Errorf("mapping ended at row %d before validation end %d", rowsRead, validationEnd)
	}
	if err := scoreGroup(group, graphState, trainEnd, w, &stats, &oneCount, &twoCount, &temporalCount, &motifCount); err != nil {
		_ = file.Close()
		return err
	}
	w.Flush()
	if err := w.Error(); err != nil {
		_ = file.Close()
		return err
	}
	if err := file.Close(); err != nil {
		return err
	}
	doc := summary{
		Study:                  "label-free signal generation for train/validation-only graph-window sensitivity study",
		Input:                  mappingPath,
		GraphWindowSeconds:     window,
		TemporalWindowSeconds:  window,
		TrainEndExclusive:      trainEnd,
		ValidationEndExclusive: validationEnd,
		RowsRead:               rowsRead,
		ValidationRows:         validationEnd - trainEnd,
		TestRowsRead:           0,
		OneSignalCandidates:    oneCount,
		TwoSignalCandidates:    twoCount,
		TemporalCandidates:     temporalCount,
		MotifCandidates:        motifCount,
		TemporalSearch:         stats,
		InputLabelPolicy:       "label column is present in the source header but is never parsed; read stops exactly at validation-end-exclusive",
		TimestampPolicy:        "ascending timestamp and source-row order; derive each validation timestamp group from pre-group state, then apply the group",
	}
	return writeJSONExclusive(filepath.Join(outDir, "summary.json"), doc)
}

func inspectPrefix(path string, end int64) (uint32, error) {
	f, err := os.Open(path)
	if err != nil {
		return 0, err
	}
	defer f.Close()
	r := csv.NewReader(f)
	if err := readHeader(r); err != nil {
		return 0, err
	}
	var maxID uint32
	var prevTS, prevSource int64
	for pos := int64(0); pos < end; pos++ {
		row, readErr := r.Read()
		if readErr == io.EOF {
			return 0, fmt.Errorf("mapping ended at row %d before requested prefix %d", pos, end)
		}
		if readErr != nil {
			return 0, readErr
		}
		item, err := parse(row)
		if err != nil {
			return 0, fmt.Errorf("event position %d: %w", pos, err)
		}
		if item.eventPos != pos {
			return 0, fmt.Errorf("non-contiguous event position at CSV row %d: got %d", pos, item.eventPos)
		}
		if pos > 0 && (item.tx.Timestamp < prevTS || (item.tx.Timestamp == prevTS && item.source < prevSource)) {
			return 0, fmt.Errorf("mapping ordering violation at event position %d", pos)
		}
		prevTS, prevSource = item.tx.Timestamp, item.source
		if item.tx.FromID > maxID {
			maxID = item.tx.FromID
		}
		if item.tx.ToID > maxID {
			maxID = item.tx.ToID
		}
	}
	return maxID, nil
}

func readHeader(r *csv.Reader) error {
	header, err := r.Read()
	if err != nil {
		return err
	}
	if strings.Join(header, "\x00") != strings.Join(expectedHeader, "\x00") {
		return fmt.Errorf("unexpected mapping header %v", header)
	}
	return nil
}

func parse(row []string) (transaction, error) {
	if len(row) != len(expectedHeader) {
		return transaction{}, fmt.Errorf("expected %d fields, got %d", len(expectedHeader), len(row))
	}
	var item transaction
	var err error
	if item.eventPos, err = strconv.ParseInt(row[0], 10, 64); err != nil {
		return item, err
	}
	if item.source, err = strconv.ParseInt(row[1], 10, 64); err != nil {
		return item, err
	}
	if item.tx.Timestamp, err = strconv.ParseInt(row[2], 10, 64); err != nil {
		return item, err
	}
	from, err := strconv.ParseUint(row[3], 10, 32)
	if err != nil {
		return item, err
	}
	to, err := strconv.ParseUint(row[4], 10, 32)
	if err != nil {
		return item, err
	}
	if item.tx.Amount, err = strconv.ParseFloat(row[5], 64); err != nil {
		return item, err
	}
	item.tx.FromID, item.tx.ToID = uint32(from), uint32(to)
	return item, nil
}

func scoreGroup(group []transaction, g *graph.SlidingGraph, trainEnd int64, w *csv.Writer, stats *detectors.TemporalSearchStats, oneCount, twoCount, temporalCount, motifCount *int64) error {
	if len(group) == 0 {
		return nil
	}
	timestamp := group[0].tx.Timestamp
	g.AdvanceTime(timestamp)
	type rowSignals struct {
		sender, receiver, temporal []string
		one, two, motif            bool
	}
	signals := make([]rowSignals, len(group))
	for i, item := range group {
		if item.eventPos < trainEnd {
			continue
		}
		sender := detectors.RuleSignalCodesForTransaction(item.tx.FromID, &g.Nodes[item.tx.FromID], item.tx)
		receiver := detectors.RuleSignalCodesForTransaction(item.tx.ToID, &g.Nodes[item.tx.ToID], item.tx)
		sender = uniqueSorted(sender)
		receiver = uniqueSorted(receiver)
		temporal, searchStats := detectors.DetectTemporalPatternsWithWindowAndStats(g, item.tx, g.WindowSecs)
		stats.SearchesPerformed += searchStats.SearchesPerformed
		stats.EdgesExamined += searchStats.EdgesExamined
		stats.BranchingLimitHits += searchStats.BranchingLimitHits
		stats.WorkBudgetExhaustions += searchStats.WorkBudgetExhaustions
		stats.PathsRejectedByTimestamp += searchStats.PathsRejectedByTimestamp
		stats.PathsRejectedByAmount += searchStats.PathsRejectedByAmount
		one := len(sender)+len(receiver) > 0
		two := len(sender) >= 2 || len(receiver) >= 2
		motif := one || len(temporal) > 0
		signals[i] = rowSignals{sender: sender, receiver: receiver, temporal: temporal, one: one, two: two, motif: motif}
	}
	for i, item := range group {
		if item.eventPos < trainEnd {
			continue
		}
		s := signals[i]
		if s.one {
			*oneCount++
		}
		if s.two {
			*twoCount++
		}
		if len(s.temporal) > 0 {
			*temporalCount++
		}
		if s.motif {
			*motifCount++
		}
		if !s.one && !s.two && !s.motif {
			continue
		}
		if err := w.Write([]string{
			strconv.FormatInt(item.eventPos, 10), strconv.FormatInt(item.source, 10), strconv.FormatInt(item.tx.Timestamp, 10),
			strconv.FormatUint(uint64(item.tx.FromID), 10), strconv.FormatUint(uint64(item.tx.ToID), 10), strconv.FormatFloat(item.tx.Amount, 'f', -1, 64),
			strings.Join(s.sender, ","), strings.Join(s.receiver, ","), strings.Join(s.temporal, ","),
			strconv.FormatBool(s.one), strconv.FormatBool(s.two), strconv.FormatBool(s.motif),
		}); err != nil {
			return err
		}
	}
	for _, item := range group {
		g.Ingest(item.tx)
	}
	return nil
}

func uniqueSorted(codes []string) []string {
	if len(codes) < 2 {
		return codes
	}
	seen := make(map[string]struct{}, len(codes))
	out := make([]string, 0, len(codes))
	for _, code := range codes {
		if _, ok := seen[code]; !ok {
			seen[code] = struct{}{}
			out = append(out, code)
		}
	}
	sort.Strings(out)
	return out
}

func writeJSONExclusive(path string, value any) error {
	f, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o644)
	if err != nil {
		return err
	}
	enc := json.NewEncoder(f)
	enc.SetIndent("", "  ")
	if err := enc.Encode(value); err != nil {
		_ = f.Close()
		return err
	}
	return f.Close()
}
