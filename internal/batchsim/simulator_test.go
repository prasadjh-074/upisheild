package batchsim

import (
	"encoding/csv"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"reflect"
	"testing"
	"time"

	"upishield/internal/eventtime"
)

func writeMappingFixture(t *testing.T, path string, rows [][]string) {
	t.Helper()
	file, err := os.Create(path)
	if err != nil {
		t.Fatal(err)
	}
	w := csv.NewWriter(file)
	if err := w.Write(MappingHeader); err != nil {
		t.Fatal(err)
	}
	for _, row := range rows {
		if err := w.Write(row); err != nil {
			t.Fatal(err)
		}
	}
	w.Flush()
	if err := w.Error(); err != nil {
		t.Fatal(err)
	}
	if err := file.Close(); err != nil {
		t.Fatal(err)
	}
}

func readFlags(t *testing.T, path string) [][]string {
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

func TestModesShareDetectorResultsButAvailabilityDiffers(t *testing.T) {
	dir := t.TempDir()
	mapping := filepath.Join(dir, "ordered.csv")
	writeMappingFixture(t, mapping, [][]string{
		{"0", "0", "100", "1", "2", "100", "0"},
		{"1", "1", "110", "2", "3", "100", "0"},
		{"2", "2", "120", "3", "1", "100", "1"},
	})
	metrics, err := Run(Config{MappingPath: mapping, StreamingFlagsPath: filepath.Join(dir, "stream.csv"), DailyBatchFlagsPath: filepath.Join(dir, "daily.csv"), WeeklyBatchFlagsPath: filepath.Join(dir, "weekly.csv"), MaxAccounts: 8})
	if err != nil {
		t.Fatal(err)
	}
	if !metrics.UnderlyingDetectorResultsIdentical {
		t.Fatal("underlying detector results were not identical")
	}
	stream, daily, weekly := readFlags(t, filepath.Join(dir, "stream.csv")), readFlags(t, filepath.Join(dir, "daily.csv")), readFlags(t, filepath.Join(dir, "weekly.csv"))
	if len(stream) != 2 || len(daily) != 2 {
		t.Fatalf("stream/daily rows=%d/%d, want 2/2 including headers", len(stream), len(daily))
	}
	if len(weekly) != 2 {
		t.Fatalf("weekly rows=%d, want 2 including header", len(weekly))
	}
	if stream[1][0] != daily[1][0] || stream[1][8] != daily[1][8] {
		t.Fatalf("underlying flag differs: stream=%v daily=%v", stream[1], daily[1])
	}
	if stream[1][3] != "120" {
		t.Fatalf("stream flag available at %s, want detection timestamp 120", stream[1][3])
	}
	if daily[1][3] != "86400" {
		t.Fatalf("daily flag available at %s, want UTC day close 86400", daily[1][3])
	}
	if weekly[1][3] != fmt.Sprint(WeeklyBatchClose(120)) {
		t.Fatalf("weekly flag available at %s, want Monday UTC week close %d", weekly[1][3], WeeklyBatchClose(120))
	}
	if metrics.Streaming.AvailabilityDelayMedianSeconds == nil || *metrics.Streaming.AvailabilityDelayMedianSeconds != 0 {
		t.Fatalf("streaming delay=%v, want zero", metrics.Streaming.AvailabilityDelayMedianSeconds)
	}
	if metrics.DailyBatch.AvailabilityDelayMedianSeconds == nil || *metrics.DailyBatch.AvailabilityDelayMedianSeconds != 86280 {
		t.Fatalf("daily delay=%v, want 86280", metrics.DailyBatch.AvailabilityDelayMedianSeconds)
	}
	if metrics.Streaming.TimeToFlagCount != 1 || metrics.DailyBatch.TimeToFlagCount != 1 {
		t.Fatalf("time-to-flag account count=%d/%d, want one labelled account flagged once", metrics.Streaming.TimeToFlagCount, metrics.DailyBatch.TimeToFlagCount)
	}
	if metrics.WeeklyBatch.TimeToFlagCount != 1 {
		t.Fatalf("weekly time-to-flag account count=%d, want one", metrics.WeeklyBatch.TimeToFlagCount)
	}
}

func TestPassThroughWorkedExampleHasExpectedReasonAndTimeToFlag(t *testing.T) {
	dir := t.TempDir()
	mapping := filepath.Join(dir, "ordered.csv")
	base := time.Date(2026, time.November, 3, 10, 0, 0, 0, time.UTC).Unix()
	writeMappingFixture(t, mapping, [][]string{
		{"0", "0", fmt.Sprint(base), "1", "10", "20000", "1"},
		{"1", "1", fmt.Sprint(base + 20*60), "2", "10", "15000", "0"},
		{"2", "2", fmt.Sprint(base + 45*60), "3", "10", "25000", "0"},
		{"3", "3", fmt.Sprint(base + 65*60), "10", "11", "19000", "0"},
		{"4", "4", fmt.Sprint(base + 70*60), "10", "12", "19000", "0"},
		{"5", "5", fmt.Sprint(base + 90*60), "10", "13", "19500", "0"},
	})
	metrics, err := Run(Config{
		MappingPath: mapping, StreamingFlagsPath: filepath.Join(dir, "stream.csv"),
		DailyBatchFlagsPath: filepath.Join(dir, "daily.csv"), WeeklyBatchFlagsPath: filepath.Join(dir, "weekly.csv"), MaxAccounts: 128,
	})
	if err != nil {
		t.Fatal(err)
	}
	stream := readFlags(t, filepath.Join(dir, "stream.csv"))
	if len(stream) != 2 || stream[1][0] != "5" || stream[1][1] != fmt.Sprint(base+90*60) || stream[1][2] != fmt.Sprint(base+90*60) || stream[1][4] != "10" || stream[1][5] != "10" || stream[1][6] != "13" || stream[1][7] != "19500" || stream[1][8] != "FANIN_3,FANOUT_3,HOLD_45M,PASSTHRU_96" {
		t.Fatalf("pass-through candidate=%v", stream)
	}
	if metrics.Streaming.TimeToFlagCount != 1 || metrics.Streaming.TimeToFlagMedianSeconds == nil || *metrics.Streaming.TimeToFlagMedianSeconds != 90*60 {
		t.Fatalf("streaming time-to-flag=%+v, want one account at 90 minutes", metrics.Streaming)
	}
	if *metrics.Streaming.TimeToFlagMedianSeconds != 90*60 {
		t.Fatalf("streaming time-to-flag=%v, want 5400 seconds", *metrics.Streaming.TimeToFlagMedianSeconds)
	}
	if metrics.Streaming.ReasonCodeDistribution["FANIN_3"] != 1 || metrics.Streaming.ReasonCodeDistribution["FANOUT_3"] != 1 || metrics.Streaming.ReasonCodeDistribution["PASSTHRU_96"] != 1 || metrics.Streaming.ReasonCodeDistribution["HOLD_45M"] != 1 {
		t.Fatalf("reason distribution=%v, want exact synopsis reasons", metrics.Streaming.ReasonCodeDistribution)
	}
	if metrics.Streaming.ReasonCodeDistribution["PASSTHRU_95"] != 0 {
		t.Fatalf("pass-through ratio was truncated: %v", metrics.Streaming.ReasonCodeDistribution)
	}
	if metrics.WeeklyBatch.TimeToFlagCount != 1 || metrics.WeeklyBatch.TimeToFlagMedianSeconds == nil || *metrics.WeeklyBatch.TimeToFlagMedianSeconds != float64(WeeklyBatchClose(base+90*60)-base) {
		t.Fatalf("weekly time-to-flag=%+v, want weekly availability from first label", metrics.WeeklyBatch)
	}
}

func TestWeeklyCloseUsesMondayUTCCalendarBoundary(t *testing.T) {
	tests := []struct {
		name string
		at   time.Time
		want time.Time
	}{
		{"monday_start", time.Date(2026, time.November, 2, 0, 0, 0, 0, time.UTC), time.Date(2026, time.November, 9, 0, 0, 0, 0, time.UTC)},
		{"sunday_end", time.Date(2026, time.November, 8, 23, 59, 59, 0, time.UTC), time.Date(2026, time.November, 9, 0, 0, 0, 0, time.UTC)},
		{"next_monday", time.Date(2026, time.November, 9, 0, 0, 0, 0, time.UTC), time.Date(2026, time.November, 16, 0, 0, 0, 0, time.UTC)},
	}
	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			if got := time.Unix(WeeklyBatchClose(tc.at.Unix()), 0).UTC(); !got.Equal(tc.want) {
				t.Fatalf("weekly close=%s, want %s", got, tc.want)
			}
		})
	}
}

func TestGraphStateCarriesAcrossBatchBoundaryAndSameTimestampIsolated(t *testing.T) {
	dir := t.TempDir()
	mapping := filepath.Join(dir, "ordered.csv")
	writeMappingFixture(t, mapping, [][]string{
		{"0", "0", "86380", "1", "2", "50", "0"},
		{"1", "1", "86390", "2", "3", "50", "0"},
		{"2", "2", "86410", "3", "1", "50", "1"},
		{"3", "3", "86410", "9", "10", "50", "0"},
	})
	metrics, err := Run(Config{MappingPath: mapping, StreamingFlagsPath: filepath.Join(dir, "stream.csv"), DailyBatchFlagsPath: filepath.Join(dir, "daily.csv"), WeeklyBatchFlagsPath: filepath.Join(dir, "weekly.csv"), MaxAccounts: 16})
	if err != nil {
		t.Fatal(err)
	}
	stream := readFlags(t, filepath.Join(dir, "stream.csv"))
	if len(stream) != 2 {
		t.Fatalf("flags=%d, want header plus one cycle flag; same-timestamp sibling may have leaked", len(stream))
	}
	if stream[1][0] != "2" || stream[1][8] != "CYCLE_3" {
		t.Fatalf("cross-boundary cycle flag=%v", stream[1])
	}
	weekly := readFlags(t, filepath.Join(dir, "weekly.csv"))
	if len(weekly) != 2 || weekly[1][0] != "2" || weekly[1][8] != "CYCLE_3" {
		t.Fatalf("weekly cross-boundary cycle flag=%v", weekly)
	}
	if metrics.RowsProcessed != 4 || metrics.TimestampGroups != 3 {
		t.Fatalf("rows/groups=%d/%d, want 4/3", metrics.RowsProcessed, metrics.TimestampGroups)
	}
	if !metrics.UnderlyingDetectorResultsIdentical {
		t.Fatal("streaming, daily, and weekly detector results differ")
	}
}

func TestWeeklyGraphStateCarriesAcrossMondayBoundary(t *testing.T) {
	dir := t.TempDir()
	mapping := filepath.Join(dir, "ordered.csv")
	weekStart := time.Date(2026, time.November, 2, 0, 0, 0, 0, time.UTC).Unix()
	writeMappingFixture(t, mapping, [][]string{
		{"0", "0", fmt.Sprint(weekStart - 20), "1", "2", "50", "0"},
		{"1", "1", fmt.Sprint(weekStart - 10), "2", "3", "50", "0"},
		{"2", "2", fmt.Sprint(weekStart + 10), "3", "1", "50", "1"},
		{"3", "3", fmt.Sprint(weekStart + 10), "9", "10", "50", "0"},
	})
	_, err := Run(Config{MappingPath: mapping, StreamingFlagsPath: filepath.Join(dir, "stream.csv"), DailyBatchFlagsPath: filepath.Join(dir, "daily.csv"), WeeklyBatchFlagsPath: filepath.Join(dir, "weekly.csv"), MaxAccounts: 16})
	if err != nil {
		t.Fatal(err)
	}
	weekly := readFlags(t, filepath.Join(dir, "weekly.csv"))
	if len(weekly) != 2 || weekly[1][0] != "2" || weekly[1][8] != "CYCLE_3" {
		t.Fatalf("weekly Monday-boundary cycle flag=%v", weekly)
	}
	if weekly[1][3] != fmt.Sprint(weekStart+WeekDurationSeconds) {
		t.Fatalf("weekly availability=%s, want %d", weekly[1][3], weekStart+WeekDurationSeconds)
	}
}

func TestEscapedMoneyAndAccountTimeDoNotDoubleCount(t *testing.T) {
	dir := t.TempDir()
	mapping := filepath.Join(dir, "ordered.csv")
	writeMappingFixture(t, mapping, [][]string{
		{"0", "0", "100", "1", "2", "10", "1"},
		{"1", "1", "101", "1", "3", "20", "1"},
	})
	metrics, err := Run(Config{MappingPath: mapping, StreamingFlagsPath: filepath.Join(dir, "stream.csv"), DailyBatchFlagsPath: filepath.Join(dir, "daily.csv"), WeeklyBatchFlagsPath: filepath.Join(dir, "weekly.csv"), MaxAccounts: 8})
	if err != nil {
		t.Fatal(err)
	}
	if metrics.Streaming.EscapedLabeledTransactionCount != 2 || metrics.DailyBatch.EscapedLabeledTransactionCount != 2 {
		t.Fatalf("escaped counts=%d/%d, want two labelled rows counted once each", metrics.Streaming.EscapedLabeledTransactionCount, metrics.DailyBatch.EscapedLabeledTransactionCount)
	}
	if metrics.Streaming.EscapedLabeledAmount != 30 || metrics.DailyBatch.EscapedLabeledAmount != 30 {
		t.Fatalf("escaped amount=%v/%v, want 30", metrics.Streaming.EscapedLabeledAmount, metrics.DailyBatch.EscapedLabeledAmount)
	}
	if metrics.WeeklyBatch.EscapedLabeledTransactionCount != 2 || metrics.WeeklyBatch.EscapedLabeledAmount != 30 {
		t.Fatalf("weekly escaped count/amount=%d/%v, want 2/30", metrics.WeeklyBatch.EscapedLabeledTransactionCount, metrics.WeeklyBatch.EscapedLabeledAmount)
	}
	if metrics.Streaming.AccountsWithLabeledTransactions != 3 {
		t.Fatalf("account labels=%d, want 3 unique endpoint accounts", metrics.Streaming.AccountsWithLabeledTransactions)
	}
}

func TestTimeToFlagRequiresDetectionAtOrAfterFirstLabel(t *testing.T) {
	state := newModeState(8, BatchDurationSeconds)
	state.recordFlag(Flag{SourceRowPosition: 0, DetectionTimestamp: 100, FlagAvailabilityTimestamp: 86400, Account: 1, HistoricalLabel: 0})
	metrics := state.metrics(1, map[uint32]int64{1: 200})
	if metrics.TimeToFlagCount != 0 {
		t.Fatalf("pre-label detection was credited after delayed availability: count=%d", metrics.TimeToFlagCount)
	}
}

func TestDeterministicOutputAcrossRepeatedRuns(t *testing.T) {
	dir := t.TempDir()
	mapping := filepath.Join(dir, "ordered.csv")
	writeMappingFixture(t, mapping, [][]string{
		{"0", "0", "100", "1", "2", "100", "0"}, {"1", "1", "110", "2", "3", "100", "0"}, {"2", "2", "120", "3", "1", "100", "1"},
	})
	firstDir, secondDir := filepath.Join(dir, "a"), filepath.Join(dir, "b")
	_ = os.Mkdir(firstDir, 0o755)
	_ = os.Mkdir(secondDir, 0o755)
	first, err := Run(Config{MappingPath: mapping, StreamingFlagsPath: filepath.Join(firstDir, "stream.csv"), DailyBatchFlagsPath: filepath.Join(firstDir, "daily.csv"), WeeklyBatchFlagsPath: filepath.Join(firstDir, "weekly.csv"), MaxAccounts: 8})
	if err != nil {
		t.Fatal(err)
	}
	second, err := Run(Config{MappingPath: mapping, StreamingFlagsPath: filepath.Join(secondDir, "stream.csv"), DailyBatchFlagsPath: filepath.Join(secondDir, "daily.csv"), WeeklyBatchFlagsPath: filepath.Join(secondDir, "weekly.csv"), MaxAccounts: 8})
	if err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(first.Streaming.ReasonCodeDistribution, second.Streaming.ReasonCodeDistribution) || !reflect.DeepEqual(first.DailyBatch.ReasonCodeDistribution, second.DailyBatch.ReasonCodeDistribution) {
		t.Fatal("metrics differ across repeated runs")
	}
	if string(mustRead(t, filepath.Join(firstDir, "stream.csv"))) != string(mustRead(t, filepath.Join(secondDir, "stream.csv"))) {
		t.Fatal("streaming output is not deterministic")
	}
	if string(mustRead(t, filepath.Join(firstDir, "daily.csv"))) != string(mustRead(t, filepath.Join(secondDir, "daily.csv"))) {
		t.Fatal("daily output is not deterministic")
	}
	if string(mustRead(t, filepath.Join(firstDir, "weekly.csv"))) != string(mustRead(t, filepath.Join(secondDir, "weekly.csv"))) {
		t.Fatal("weekly output is not deterministic")
	}
	data, err := json.Marshal(first)
	if err != nil {
		t.Fatal(err)
	}
	if len(data) == 0 {
		t.Fatal("empty metrics")
	}
}

func TestPreLabelDetectionDoesNotReceiveWeeklyTimeToFlagCredit(t *testing.T) {
	state := newModeState(8, BatchDurationSeconds)
	state.recordFlag(Flag{SourceRowPosition: 0, DetectionTimestamp: 100, FlagAvailabilityTimestamp: WeeklyBatchClose(100), Account: 1, HistoricalLabel: 0})
	metrics := state.metrics(1, map[uint32]int64{1: 200})
	if metrics.TimeToFlagCount != 0 {
		t.Fatalf("pre-label detection was credited after weekly availability: count=%d", metrics.TimeToFlagCount)
	}
}

func TestEscapedFlagRequiresStrictlyEarlierAvailability(t *testing.T) {
	state := newModeState(8, BatchDurationSeconds)
	state.recordFlag(Flag{Account: 1, DetectionTimestamp: 90, FlagAvailabilityTimestamp: 100})
	state.promote(100)
	if state.endpointWasFlaggedBefore(eventtime.Transaction{Timestamp: 100, FromID: 1, ToID: 2}) {
		t.Fatal("candidate available at the transaction timestamp was counted as strictly earlier")
	}
	state.promote(101)
	if !state.endpointWasFlaggedBefore(eventtime.Transaction{Timestamp: 101, FromID: 1, ToID: 2}) {
		t.Fatal("candidate available before the transaction timestamp was not recognized")
	}
}

func TestWeeklyFinalPartialWeekIsClosedAtFollowingMonday(t *testing.T) {
	dir := t.TempDir()
	mapping := filepath.Join(dir, "ordered.csv")
	start := time.Date(2026, time.November, 3, 12, 0, 0, 0, time.UTC).Unix()
	writeMappingFixture(t, mapping, [][]string{
		{"0", "0", "" + fmt.Sprint(start), "1", "2", "100", "0"},
		{"1", "1", "" + fmt.Sprint(start+10), "2", "3", "100", "0"},
		{"2", "2", "" + fmt.Sprint(start+20), "3", "1", "100", "1"},
	})
	_, err := Run(Config{MappingPath: mapping, StreamingFlagsPath: filepath.Join(dir, "stream.csv"), DailyBatchFlagsPath: filepath.Join(dir, "daily.csv"), WeeklyBatchFlagsPath: filepath.Join(dir, "weekly.csv"), MaxAccounts: 8})
	if err != nil {
		t.Fatal(err)
	}
	weekly := readFlags(t, filepath.Join(dir, "weekly.csv"))
	if len(weekly) != 2 {
		t.Fatalf("weekly rows=%d, want header plus one candidate", len(weekly))
	}
	want := time.Date(2026, time.November, 9, 0, 0, 0, 0, time.UTC).Unix()
	if weekly[1][3] != fmt.Sprint(want) {
		t.Fatalf("final partial-week availability=%s, want %d", weekly[1][3], want)
	}
}

func mustRead(t *testing.T, path string) []byte {
	t.Helper()
	data, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	return data
}
