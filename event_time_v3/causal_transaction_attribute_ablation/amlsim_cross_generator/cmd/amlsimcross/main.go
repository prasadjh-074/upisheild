// Command amlsimcross emits label-blind, pre-group rule and temporal signals
// from a timestamp/source-row ordered event-time mapping. It is an isolated
// cross-generator research utility and does not write release artifacts.
package main

import (
	"encoding/csv"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"strconv"
	"strings"

	"upishield/internal/detectors"
	"upishield/internal/graph"
)

var header = []string{"EventTimePosition", "SourceRowPosition", "Timestamp", "FromID", "ToID", "Amount", "Is_Laundering"}

type row struct {
	event  int64
	source int64
	tx     graph.CompactTx
}

type signals struct {
	event     int64
	source    int64
	oneSignal []string
	twoSignal []string
	temporal  []string
}

func main() {
	in := flag.String("mapping", "", "event-time ordered mapping CSV")
	out := flag.String("out", "", "new signal CSV output path; existing paths are refused")
	window := flag.Int64("graph-window-seconds", 86400, "active graph window in seconds")
	flag.Parse()
	if *in == "" || *out == "" || *window <= 0 {
		fmt.Fprintln(os.Stderr, "usage: amlsimcross -mapping ordered_transactions.csv -out signals.csv [-graph-window-seconds N]")
		os.Exit(2)
	}
	if err := run(*in, *out, *window); err != nil {
		fmt.Fprintln(os.Stderr, "amlsimcross:", err)
		os.Exit(1)
	}
}

func run(inputPath, outputPath string, window int64) error {
	rows, maxID, err := readMapping(inputPath)
	if err != nil {
		return err
	}
	f, err := os.OpenFile(outputPath, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o644)
	if err != nil {
		return fmt.Errorf("create new signal output: %w", err)
	}
	defer f.Close()
	w := csv.NewWriter(f)
	if err := w.Write([]string{"EventTimePosition", "SourceRowPosition", "OneSignalCodes", "TwoSignalCodes", "TemporalCodes"}); err != nil {
		return err
	}
	g := graph.NewSlidingGraph(int(maxID)+1, window)
	for start := 0; start < len(rows); {
		end := start + 1
		for end < len(rows) && rows[end].tx.Timestamp == rows[start].tx.Timestamp {
			end++
		}
		groupSignals := scoreGroup(rows[start:end], g)
		for _, s := range groupSignals {
			if err := w.Write([]string{
				strconv.FormatInt(s.event, 10),
				strconv.FormatInt(s.source, 10),
				strings.Join(s.oneSignal, ","),
				strings.Join(s.twoSignal, ","),
				strings.Join(s.temporal, ","),
			}); err != nil {
				return err
			}
		}
		for _, r := range rows[start:end] {
			g.Ingest(r.tx)
		}
		start = end
	}
	w.Flush()
	if err := w.Error(); err != nil {
		return err
	}
	if err := f.Close(); err != nil {
		return err
	}
	fmt.Printf("rows=%d signal_output=%s label_columns_read=false\n", len(rows), outputPath)
	return nil
}

func readMapping(path string) ([]row, uint32, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, 0, err
	}
	defer f.Close()
	r := csv.NewReader(f)
	h, err := r.Read()
	if err != nil {
		return nil, 0, err
	}
	if strings.Join(h, "\x00") != strings.Join(header, "\x00") {
		return nil, 0, fmt.Errorf("unexpected mapping header %v", h)
	}
	rows := make([]row, 0, 900000)
	var maxID uint32
	var priorTime, priorSource int64
	for {
		v, readErr := r.Read()
		if errors.Is(readErr, io.EOF) {
			break
		}
		if readErr != nil {
			return nil, 0, readErr
		}
		if len(v) != len(header) {
			return nil, 0, fmt.Errorf("mapping row %d has %d columns", len(rows), len(v))
		}
		var x row
		if x.event, err = strconv.ParseInt(v[0], 10, 64); err != nil {
			return nil, 0, err
		}
		if x.source, err = strconv.ParseInt(v[1], 10, 64); err != nil {
			return nil, 0, err
		}
		if x.tx.Timestamp, err = strconv.ParseInt(v[2], 10, 64); err != nil {
			return nil, 0, err
		}
		from, parseErr := strconv.ParseUint(v[3], 10, 32)
		if parseErr != nil {
			return nil, 0, parseErr
		}
		to, parseErr := strconv.ParseUint(v[4], 10, 32)
		if parseErr != nil {
			return nil, 0, parseErr
		}
		x.tx.FromID, x.tx.ToID = uint32(from), uint32(to)
		if x.tx.Amount, err = strconv.ParseFloat(v[5], 64); err != nil {
			return nil, 0, err
		}
		// v[6] is Is_Laundering and is deliberately neither parsed nor retained.
		if x.event != int64(len(rows)) {
			return nil, 0, fmt.Errorf("event position %d is not contiguous at row %d", x.event, len(rows))
		}
		if len(rows) > 0 && (x.tx.Timestamp < priorTime || (x.tx.Timestamp == priorTime && x.source < priorSource)) {
			return nil, 0, fmt.Errorf("mapping is not timestamp/source-row ordered at event %d", x.event)
		}
		priorTime, priorSource = x.tx.Timestamp, x.source
		if x.tx.FromID > maxID {
			maxID = x.tx.FromID
		}
		if x.tx.ToID > maxID {
			maxID = x.tx.ToID
		}
		rows = append(rows, x)
	}
	if len(rows) == 0 {
		return nil, 0, fmt.Errorf("mapping has no transactions")
	}
	return rows, maxID, nil
}

func scoreGroup(group []row, g *graph.SlidingGraph) []signals {
	if len(group) == 0 {
		return nil
	}
	g.AdvanceTime(group[0].tx.Timestamp)
	out := make([]signals, 0, len(group))
	for _, r := range group {
		sender := detectors.RuleSignalCodesForTransaction(r.tx.FromID, &g.Nodes[r.tx.FromID], r.tx)
		receiver := detectors.RuleSignalCodesForTransaction(r.tx.ToID, &g.Nodes[r.tx.ToID], r.tx)
		one := unique(append(append([]string{}, sender...), receiver...))
		var two []string
		if len(sender) >= 2 {
			two = append(two, sender...)
		}
		if len(receiver) >= 2 {
			two = append(two, receiver...)
		}
		out = append(out, signals{
			event:     r.event,
			source:    r.source,
			oneSignal: one,
			twoSignal: unique(two),
			temporal:  detectors.DetectTemporalPatterns(g, r.tx),
		})
	}
	return out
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
