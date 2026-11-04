package main

import (
	"encoding/csv"
	"encoding/json"
	"os"
	"path/filepath"
	"reflect"
	"testing"
)

func writeTransactions(t *testing.T, path string, rows [][]string) {
	t.Helper()
	file, err := os.Create(path)
	if err != nil {
		t.Fatal(err)
	}
	writer := csv.NewWriter(file)
	for _, row := range rows {
		if err := writer.Write(row); err != nil {
			_ = file.Close()
			t.Fatal(err)
		}
	}
	writer.Flush()
	if err := writer.Error(); err != nil {
		_ = file.Close()
		t.Fatal(err)
	}
	if err := file.Close(); err != nil {
		t.Fatal(err)
	}
}

func readCSV(t *testing.T, path string) [][]string {
	t.Helper()
	file, err := os.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	defer file.Close()
	rows, err := csv.NewReader(file).ReadAll()
	if err != nil {
		t.Fatal(err)
	}
	return rows
}

func TestBatchReplayWritesTimestampSourceOrderAndIsolatedFeatures(t *testing.T) {
	dir := t.TempDir()
	input := filepath.Join(dir, "transactions.csv")
	out := filepath.Join(dir, "event_time")
	writeTransactions(t, input, [][]string{
		transactionHeader,
		{"20", "1", "4", "10.00", "0"},  // source row 0, later timestamp
		{"10", "1", "2", "100.00", "0"}, // source row 1
		{"10", "2", "3", "100.00", "1"}, // source row 2, same timestamp group
	})
	if err := os.MkdirAll(out, 0o755); err != nil {
		t.Fatal(err)
	}
	if err := buildBatch(input, out, 86400, 300, 100); err != nil {
		t.Fatal(err)
	}
	mapping := readCSV(t, filepath.Join(out, "ordered_transactions.csv"))
	wantMapping := [][]string{
		mappingHeader,
		{"0", "1", "10", "1", "2", "100", "0"},
		{"1", "2", "10", "2", "3", "100", "1"},
		{"2", "0", "20", "1", "4", "10", "0"},
	}
	if !reflect.DeepEqual(mapping, wantMapping) {
		t.Fatalf("ordered mapping=%v, want %v", mapping, wantMapping)
	}
	features := readCSV(t, filepath.Join(out, "ml_features.csv"))
	if len(features) != 4 {
		t.Fatalf("feature rows=%d, want header plus 3 data rows", len(features))
	}
	if features[1][2] != "0.00" || features[1][3] != "0.00" || features[1][5] != "0" {
		t.Fatalf("first timestamp group did not start from empty graph state: %v", features[1])
	}
	if features[2][2] != "0.00" || features[2][3] != "0.00" || features[2][4] != "0" || features[2][5] != "0" {
		t.Fatalf("same-timestamp sibling leaked graph state: %v", features[2])
	}
	if features[3][3] != "100.00" || features[3][5] != "1" {
		t.Fatalf("later timestamp did not observe completed group: %v", features[3])
	}
	var summary replaySummary
	data, err := os.ReadFile(filepath.Join(out, "run_summary.json"))
	if err != nil {
		t.Fatal(err)
	}
	if err := json.Unmarshal(data, &summary); err != nil {
		t.Fatal(err)
	}
	if summary.SourceRows != 3 || summary.ProcessedRows != 3 || summary.LateRows != 0 {
		t.Fatalf("unexpected replay summary: %+v", summary)
	}
}

func TestWatermarkModeReportsLateRowsWithoutApplyingThem(t *testing.T) {
	dir := t.TempDir()
	input := filepath.Join(dir, "transactions.csv")
	out := filepath.Join(dir, "event_time")
	writeTransactions(t, input, [][]string{
		transactionHeader,
		{"10", "1", "2", "100.00", "0"},
		{"13", "2", "3", "100.00", "0"},
		{"11", "1", "4", "500.00", "1"}, // arrives behind watermark 12
	})
	if err := os.MkdirAll(out, 0o755); err != nil {
		t.Fatal(err)
	}
	if err := buildWatermark(input, out, 86400, 1, 10, 8); err != nil {
		t.Fatal(err)
	}
	var summary replaySummary
	data, err := os.ReadFile(filepath.Join(out, "run_summary.json"))
	if err != nil {
		t.Fatal(err)
	}
	if err := json.Unmarshal(data, &summary); err != nil {
		t.Fatal(err)
	}
	if summary.SourceRows != 3 || summary.ProcessedRows != 2 || summary.LateRows != 1 {
		t.Fatalf("watermark summary source=%d processed=%d late=%d", summary.SourceRows, summary.ProcessedRows, summary.LateRows)
	}
	late := readCSV(t, filepath.Join(out, "late_events.csv"))
	if len(late) != 2 || late[1][1] != "2" || late[1][2] != "11" {
		t.Fatalf("late event not reported with source position: %v", late)
	}
	mapping := readCSV(t, filepath.Join(out, "ordered_transactions.csv"))
	if len(mapping) != 3 || mapping[1][1] != "0" || mapping[2][1] != "1" {
		t.Fatalf("late event was applied or accepted rows not watermark ordered: %v", mapping)
	}
}
