package main

import (
	"encoding/csv"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"upishield/internal/detectors"
	"upishield/internal/graph"
)

func TestReplayStopsAtValidationEndWithoutParsingConfirmationRow(t *testing.T) {
	root := t.TempDir()
	mapping := filepath.Join(root, "mapping.csv")
	file, err := os.Create(mapping)
	if err != nil {
		t.Fatal(err)
	}
	w := csv.NewWriter(file)
	_ = w.Write(expectedHeader)
	_ = w.Write([]string{"0", "0", "100", "1", "2", "10", "0"})
	_ = w.Write([]string{"1", "1", "200", "2", "3", "10", "0"})
	// The confirmation row is deliberately malformed. Reading or parsing it
	// would fail this train/validation-only replay.
	_ = w.Write([]string{"2", "2", "300", "not-an-account", "3", "10", "test-label"})
	w.Flush()
	if err := w.Error(); err != nil {
		t.Fatal(err)
	}
	if err := file.Close(); err != nil {
		t.Fatal(err)
	}

	out := filepath.Join(root, "run")
	if err := run(mapping, out, 1, 2, 86400); err != nil {
		t.Fatalf("run failed: %v", err)
	}
	var got summary
	encoded, err := os.ReadFile(filepath.Join(out, "summary.json"))
	if err != nil {
		t.Fatal(err)
	}
	if err := json.Unmarshal(encoded, &got); err != nil {
		t.Fatal(err)
	}
	if got.RowsRead != 2 || got.ValidationRows != 1 || got.TestRowsRead != 0 {
		t.Fatalf("unexpected row scope: %+v", got)
	}
}

func TestSameTimestampSignalsUsePreGroupState(t *testing.T) {
	g := graph.NewSlidingGraph(64, 86400)
	g.Ingest(graph.CompactTx{Timestamp: 1, FromID: 1, ToID: 50, Amount: 10})
	g.Ingest(graph.CompactTx{Timestamp: 2, FromID: 2, ToID: 50, Amount: 10})
	group := []transaction{
		{tx: graph.CompactTx{Timestamp: 3, FromID: 3, ToID: 50, Amount: 10}, eventPos: 10, source: 10},
		{tx: graph.CompactTx{Timestamp: 3, FromID: 4, ToID: 50, Amount: 10}, eventPos: 11, source: 11},
	}
	var output strings.Builder
	w := csv.NewWriter(&output)
	var stats detectors.TemporalSearchStats
	var one, two, temporal, motif int64
	if err := scoreGroup(group, g, 10, w, &stats, &one, &two, &temporal, &motif); err != nil {
		t.Fatal(err)
	}
	w.Flush()
	if err := w.Error(); err != nil {
		t.Fatal(err)
	}
	r := csv.NewReader(strings.NewReader(output.String()))
	rows, err := r.ReadAll()
	if err != nil {
		t.Fatal(err)
	}
	if len(rows) != 2 {
		t.Fatalf("wrote %d signal rows, want 2", len(rows))
	}
	for _, row := range rows {
		if row[7] != "FANIN_3" {
			t.Fatalf("same-timestamp receiver signal=%q, want FANIN_3; row=%v", row[7], row)
		}
	}
	if g.Nodes[50].InDegree != 4 {
		t.Fatalf("post-group graph state has degree %d, want 4", g.Nodes[50].InDegree)
	}
}
