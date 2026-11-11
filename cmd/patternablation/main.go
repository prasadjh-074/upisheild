// Command patternablation measures the account-rule one-signal counterfactual
// on a sorted mapping without changing the production detector behavior.
package main

import (
	"encoding/csv"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strconv"
	"strings"

	"upishield/internal/detectors"
	"upishield/internal/graph"
)

const windowSeconds int64 = 24 * 60 * 60

var expectedHeader = []string{"EventTimePosition", "SourceRowPosition", "Timestamp", "FromID", "ToID", "Amount", "Is_Laundering"}

type transaction struct {
	graphTx        graph.CompactTx
	eventPosition  int64
	sourcePosition int64
	label          int
}

type measure struct {
	Rows               int64   `json:"rows"`
	PositiveRows       int64   `json:"positive_rows"`
	Candidates         int64   `json:"candidate_rows"`
	CandidatePositives int64   `json:"candidate_positive_rows"`
	Precision          float64 `json:"precision"`
	Recall             float64 `json:"recall"`
}

type report struct {
	Analysis       string  `json:"analysis"`
	Input          string  `json:"input"`
	WindowSeconds  int64   `json:"window_seconds"`
	CandidateScope string  `json:"candidate_scope"`
	OneSignal      measure `json:"one_signal"`
	TwoSignal      measure `json:"two_signal"`
}

func main() {
	inPath := flag.String("mapping", "event_time_v3/ordered_transactions.csv", "timestamp/source-row ordered mapping CSV")
	outDir := flag.String("out-dir", "event_time_v3/pattern_ablation", "new output directory; existing files are not overwritten")
	flag.Parse()
	if err := run(*inPath, *outDir); err != nil {
		fmt.Fprintln(os.Stderr, "patternablation:", err)
		os.Exit(1)
	}
}

func run(inputPath, outDir string) error {
	input, err := os.Open(inputPath)
	if err != nil {
		return err
	}
	defer input.Close()
	r := csv.NewReader(input)
	header, err := r.Read()
	if err != nil {
		return err
	}
	if strings.Join(header, "\x00") != strings.Join(expectedHeader, "\x00") {
		return fmt.Errorf("unexpected mapping header %v", header)
	}
	if err := os.MkdirAll(outDir, 0o755); err != nil {
		return err
	}
	oneWriter, oneFile, err := newCandidateWriter(filepath.Join(outDir, "one_signal_candidates.csv"))
	if err != nil {
		return err
	}
	twoWriter, twoFile, err := newCandidateWriter(filepath.Join(outDir, "two_signal_candidates.csv"))
	if err != nil {
		_ = oneFile.Close()
		return err
	}
	closed := false
	defer func() {
		if !closed {
			_ = oneFile.Close()
			_ = twoFile.Close()
		}
	}()

	var maxID uint32
	var previousTimestamp, previousSource int64
	havePrevious := false
	for {
		row, readErr := r.Read()
		if readErr == io.EOF {
			break
		}
		if readErr != nil {
			return readErr
		}
		tx, err := parse(row)
		if err != nil {
			return err
		}
		if havePrevious && (tx.graphTx.Timestamp < previousTimestamp || (tx.graphTx.Timestamp == previousTimestamp && tx.sourcePosition < previousSource)) {
			return fmt.Errorf("mapping is not sorted at event position %d", tx.eventPosition)
		}
		havePrevious = true
		previousTimestamp, previousSource = tx.graphTx.Timestamp, tx.sourcePosition
		if tx.graphTx.FromID > maxID {
			maxID = tx.graphTx.FromID
		}
		if tx.graphTx.ToID > maxID {
			maxID = tx.graphTx.ToID
		}
	}
	if !havePrevious {
		return fmt.Errorf("mapping contains no transactions")
	}
	// The first pass validates order and discovers capacity; rewind through a
	// second streaming pass so the graph has a fixed account array.
	if _, err := input.Seek(0, io.SeekStart); err != nil {
		return err
	}
	r = csv.NewReader(input)
	_, _ = r.Read()
	g := graph.NewSlidingGraph(int(maxID)+1, windowSeconds)
	var one, two measure
	var current []transaction
	for {
		row, readErr := r.Read()
		if readErr == io.EOF {
			break
		}
		if readErr != nil {
			return readErr
		}
		tx, err := parse(row)
		if err != nil {
			return err
		}
		if len(current) > 0 && tx.graphTx.Timestamp != current[0].graphTx.Timestamp {
			if err := scoreGroup(current, g, oneWriter, twoWriter, &one, &two); err != nil {
				return err
			}
			current = current[:0]
		}
		current = append(current, tx)
	}
	if err := scoreGroup(current, g, oneWriter, twoWriter, &one, &two); err != nil {
		return err
	}
	if err := closeWriter(oneWriter, oneFile); err != nil {
		return err
	}
	if err := closeWriter(twoWriter, twoFile); err != nil {
		return err
	}
	closed = true
	finish(&one)
	finish(&two)
	doc := report{
		Analysis:       "offline counterfactual; production remains unchanged",
		Input:          inputPath,
		WindowSeconds:  windowSeconds,
		CandidateScope: "account-rule signals only; a transaction qualifies when either endpoint has the required number of signals; temporal cycle/chain codes are excluded",
		OneSignal:      one,
		TwoSignal:      two,
	}
	path := filepath.Join(outDir, "metrics.json")
	f, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o644)
	if err != nil {
		return err
	}
	enc := json.NewEncoder(f)
	enc.SetIndent("", "  ")
	if err := enc.Encode(doc); err != nil {
		_ = f.Close()
		return err
	}
	if err := f.Close(); err != nil {
		return err
	}
	fmt.Printf("one-signal candidates=%d precision=%.6f recall=%.6f; two-signal candidates=%d precision=%.6f recall=%.6f\n", one.Candidates, one.Precision, one.Recall, two.Candidates, two.Precision, two.Recall)
	return nil
}

func parse(row []string) (transaction, error) {
	if len(row) != len(expectedHeader) {
		return transaction{}, fmt.Errorf("mapping row has %d columns", len(row))
	}
	var tx transaction
	var err error
	if tx.eventPosition, err = strconv.ParseInt(row[0], 10, 64); err != nil {
		return tx, err
	}
	if tx.sourcePosition, err = strconv.ParseInt(row[1], 10, 64); err != nil {
		return tx, err
	}
	if tx.graphTx.Timestamp, err = strconv.ParseInt(row[2], 10, 64); err != nil {
		return tx, err
	}
	from, err := strconv.ParseUint(row[3], 10, 32)
	if err != nil {
		return tx, err
	}
	to, err := strconv.ParseUint(row[4], 10, 32)
	if err != nil {
		return tx, err
	}
	if tx.graphTx.Amount, err = strconv.ParseFloat(row[5], 64); err != nil {
		return tx, err
	}
	label, err := strconv.Atoi(row[6])
	if err != nil || (label != 0 && label != 1) {
		return tx, fmt.Errorf("invalid label %q", row[6])
	}
	tx.graphTx.FromID, tx.graphTx.ToID, tx.label = uint32(from), uint32(to), label
	return tx, nil
}

func scoreGroup(group []transaction, g *graph.SlidingGraph, oneWriter, twoWriter *csv.Writer, one, two *measure) error {
	if len(group) == 0 {
		return nil
	}
	timestamp := group[0].graphTx.Timestamp
	g.AdvanceTime(timestamp)
	for _, tx := range group {
		one.Rows++
		two.Rows++
		one.PositiveRows += int64(tx.label)
		two.PositiveRows += int64(tx.label)
		sender := detectors.RuleSignalCodesForTransaction(tx.graphTx.FromID, &g.Nodes[tx.graphTx.FromID], tx.graphTx)
		receiver := detectors.RuleSignalCodesForTransaction(tx.graphTx.ToID, &g.Nodes[tx.graphTx.ToID], tx.graphTx)
		oneCodes := unique(append(append([]string{}, sender...), receiver...))
		twoCodes := []string{}
		if len(sender) >= 2 {
			twoCodes = append(twoCodes, sender...)
		}
		if len(receiver) >= 2 {
			twoCodes = append(twoCodes, receiver...)
		}
		twoCodes = unique(twoCodes)
		if len(oneCodes) > 0 {
			one.Candidates++
			one.CandidatePositives += int64(tx.label)
			if err := oneWriter.Write([]string{strconv.FormatInt(tx.eventPosition, 10), strconv.FormatInt(tx.sourcePosition, 10), strconv.Itoa(tx.label), strings.Join(oneCodes, ",")}); err != nil {
				return err
			}
		}
		if len(twoCodes) > 0 {
			two.Candidates++
			two.CandidatePositives += int64(tx.label)
			if err := twoWriter.Write([]string{strconv.FormatInt(tx.eventPosition, 10), strconv.FormatInt(tx.sourcePosition, 10), strconv.Itoa(tx.label), strings.Join(twoCodes, ",")}); err != nil {
				return err
			}
		}
	}
	for _, tx := range group {
		g.Ingest(tx.graphTx)
	}
	return nil
}

func unique(values []string) []string {
	seen := make(map[string]struct{}, len(values))
	out := make([]string, 0, len(values))
	for _, value := range values {
		if _, ok := seen[value]; ok {
			continue
		}
		seen[value] = struct{}{}
		out = append(out, value)
	}
	return out
}

func newCandidateWriter(path string) (*csv.Writer, *os.File, error) {
	f, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o644)
	if err != nil {
		return nil, nil, err
	}
	w := csv.NewWriter(f)
	if err := w.Write([]string{"EventTimePosition", "SourceRowPosition", "Is_Laundering", "RuleSignals"}); err != nil {
		_ = f.Close()
		return nil, nil, err
	}
	return w, f, nil
}

func closeWriter(w *csv.Writer, f *os.File) error {
	w.Flush()
	if err := w.Error(); err != nil {
		_ = f.Close()
		return err
	}
	return f.Close()
}
func finish(m *measure) {
	if m.Candidates > 0 {
		m.Precision = float64(m.CandidatePositives) / float64(m.Candidates)
	}
	if m.PositiveRows > 0 {
		m.Recall = float64(m.CandidatePositives) / float64(m.PositiveRows)
	}
}
