package batchsim

import (
	"encoding/csv"
	"fmt"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
	"testing"
	"time"
	"upishield/internal/eventtime"
)

func led(t int64, u, v uint32, n int64, c string) ledgerRow {
	return ledgerRow{t, u, v, n * moneyScale, n * moneyScale, c, c, 0}
}
func detectLedger(rows []ledgerRow) []Flag {
	b := newCurrencyBook()
	var out []Flag
	for i := 0; i < len(rows); {
		j := i + 1
		for j < len(rows) && rows[j].Timestamp == rows[i].Timestamp {
			j++
		}
		b.advance(rows[i].Timestamp)
		for k := i; k < j; k++ {
			r := rows[k]
			out = append(out, b.detect(eventtime.Transaction{Timestamp: r.Timestamp, FromID: r.From, ToID: r.To, Amount: float64(r.Paid) / float64(moneyScale), Label: r.Label, SourceRowPosition: int64(k)}, r)...)
		}
		for k := i; k < j; k++ {
			b.ingest(rows[k])
		}
		i = j
	}
	return out
}
func exampleRows() []ledgerRow {
	return []ledgerRow{led(100, 1, 10, 20000, "INR"), led(1300, 2, 10, 15000, "INR"), led(2800, 3, 10, 25000, "INR"), led(4000, 10, 11, 19000, "INR"), led(4300, 10, 12, 19000, "INR"), led(5500, 10, 13, 19500, "INR")}
}
func codesAt(flags []Flag, source int64) string {
	for _, f := range flags {
		if f.SourceRowPosition == source {
			return strings.Join(f.ReasonCodes, ",")
		}
	}
	return ""
}
func TestCurrencySynopsisFanPassAndHolding(t *testing.T) {
	f := detectLedger(exampleRows())
	if len(f) != 1 {
		t.Fatalf("flags=%v", f)
	}
	for _, c := range []string{"FANIN_3", "FANIN_3_6H", "FANOUT_3", "PASSTHRU_96", "HOLD_45M", "SHORT_HOLD_LE_60M"} {
		if !strings.Contains(codesAt(f, 5), c) {
			t.Fatalf("missing %s: %v", c, f)
		}
	}
}
func TestCurrencyDistinctPeersNotTransferCounts(t *testing.T) {
	r := exampleRows()
	r[1].From = r[0].From
	r[2].From = r[0].From
	if s := codesAt(detectLedger(r), 5); strings.Contains(s, "FANIN_") {
		t.Fatal(s)
	}
	r = exampleRows()
	r[5].To = r[4].To
	if s := codesAt(detectLedger(r), 5); strings.Contains(s, "FANOUT_") {
		t.Fatal(s)
	}
}
func TestCurrencySixHourBoundaryAnd24HourExpiration(t *testing.T) {
	for _, tc := range []struct {
		last int64
		fan  bool
	}{{21700, true}, {21701, false}, {86501, false}} {
		r := []ledgerRow{led(100, 1, 10, 20000, "INR"), led(200, 2, 10, 15000, "INR"), led(300, 3, 10, 25000, "INR"), led(tc.last-2, 10, 11, 19000, "INR"), led(tc.last-1, 10, 12, 19000, "INR"), led(tc.last, 10, 13, 19500, "INR")}
		s := codesAt(detectLedger(r), 5)
		if strings.Contains(s, "FANIN_3_6H") != tc.fan {
			t.Fatalf("last=%d codes=%s", tc.last, s)
		}
		if tc.last > 86500 && strings.Contains(s, "PASSTHRU") {
			t.Fatalf("stale monetary state %s", s)
		}
	}
}
func TestCurrencySeparationAndRecordedCredit(t *testing.T) {
	r := exampleRows()
	for i := 0; i < 3; i++ {
		r[i].Payment = "USD"
		r[i].Receiving = "USD"
	}
	if f := detectLedger(r); len(f) > 0 {
		t.Fatalf("mixed currencies flagged: %v", f)
	}
	r = exampleRows()
	for i := 0; i < 3; i++ {
		r[i].Payment = "USD"
		r[i].Paid = moneyScale
	}
	if s := codesAt(detectLedger(r), 5); !strings.Contains(s, "PASSTHRU_96") {
		t.Fatalf("recorded INR credits lost: %s", s)
	}
}
func TestCurrencyShortHoldBoundaryAndNegativePassThrough(t *testing.T) {
	for _, lag := range []int64{3600, 3601} {
		r := exampleRows()
		r[3].Timestamp = r[2].Timestamp + lag - 2
		r[4].Timestamp = r[2].Timestamp + lag - 1
		r[5].Timestamp = r[2].Timestamp + lag
		s := codesAt(detectLedger(r), 5)
		if strings.Contains(s, "SHORT_HOLD_LE_60M") != (lag == 3600) {
			t.Fatalf("lag=%d %s", lag, s)
		}
	}
	r := exampleRows()
	for i := 3; i < 6; i++ {
		r[i].Paid = 1000 * moneyScale
		r[i].Received = r[i].Paid
	}
	if s := codesAt(detectLedger(r), 5); strings.Contains(s, "PASSTHRU_") {
		t.Fatal(s)
	}
	// Fan-in and fan-out alone may trigger the established two-signal policy.
	r = exampleRows()
	for i := 0; i < 3; i++ {
		r[i].Paid = 1000 * moneyScale
		r[i].Received = r[i].Paid
	}
	if s := codesAt(detectLedger(r), 5); strings.Contains(s, "PASSTHRU_") {
		t.Fatalf("minimum volume ignored: %s", s)
	}
}
func TestCurrencyTemporalPositiveNegativeAndHopBounds(t *testing.T) {
	for hops := 2; hops <= 5; hops++ {
		t.Run(fmt.Sprint("cycle", hops), func(t *testing.T) {
			var r []ledgerRow
			for i := 0; i < hops; i++ {
				r = append(r, led(int64(100+i), uint32(i+1), uint32((i+1)%hops+1), 100, "USD"))
			}
			if s := codesAt(detectLedger(r), int64(hops-1)); !strings.Contains(s, fmt.Sprintf("CYCLE_%d", hops)) {
				t.Fatal(s)
			}
			for i := range r {
				r[i].Timestamp = 100
			}
			if len(detectLedger(r)) > 0 {
				t.Fatal("same-timestamp cycle")
			}
		})
	}
	for hops := 3; hops <= 6; hops++ {
		var r []ledgerRow
		for i := 0; i < hops; i++ {
			r = append(r, led(int64(100+i), uint32(i+1), uint32(i+2), 100, "USD"))
		}
		s := codesAt(detectLedger(r), int64(hops-1))
		if hops <= 5 && !strings.Contains(s, fmt.Sprintf("CHAIN_%d", hops)) {
			t.Fatal(s)
		}
		if hops == 6 && strings.Contains(s, "CHAIN_") {
			t.Fatalf("longer chain truncated: %s", s)
		}
	}
	r := []ledgerRow{led(100, 1, 2, 100, "USD"), led(110, 2, 3, 200, "USD"), led(120, 3, 1, 100, "USD")}
	if strings.Contains(codesAt(detectLedger(r), 2), "CYCLE") {
		t.Fatal("broken flow")
	}
	r[1].Payment = "EUR"
	r[1].Receiving = "USD"
	if strings.Contains(codesAt(detectLedger(r), 2), "CYCLE") {
		t.Fatal("FX bridge treated as conserved path")
	}
	r = []ledgerRow{led(100, 1, 1, 10000, "USD"), led(110, 1, 1, 10000, "USD"), led(120, 1, 1, 10000, "USD")}
	if len(detectLedger(r)) != 0 {
		t.Fatal("self transfers flagged")
	}
}
func TestCurrencyCycleWindowBoundary(t *testing.T) {
	for _, last := range []int64{86500, 86501} {
		r := []ledgerRow{led(100, 1, 2, 100, "USD"), led(200, 2, 3, 100, "USD"), led(last, 3, 1, 100, "USD")}
		s := codesAt(detectLedger(r), 2)
		if strings.Contains(s, "CYCLE_3") != (last == 86500) {
			t.Fatalf("last=%d %s", last, s)
		}
	}
}
func TestCurrencyFutureLabelAndReplayIndependence(t *testing.T) {
	r := exampleRows()
	f := detectLedger(r)
	r = append(r, led(99999, 11, 10, 99999, "USD"))
	g := detectLedger(r)
	if !reflect.DeepEqual(f, g[:len(f)]) {
		t.Fatal("future altered past")
	}
	for i := range r {
		r[i].Label = 1
	}
	h := detectLedger(r)
	if len(g) != len(h) {
		t.Fatal("labels changed candidates")
	}
	for i := range g {
		if g[i].Account != h[i].Account || g[i].SourceRowPosition != h[i].SourceRowPosition || !reflect.DeepEqual(g[i].ReasonCodes, h[i].ReasonCodes) {
			t.Fatal("label-dependent selection")
		}
	}
	if !reflect.DeepEqual(h, detectLedger(r)) {
		t.Fatal("nondeterministic replay")
	}
}
func TestCurrencySameGroupCannotCreateFanIn(t *testing.T) {
	r := exampleRows()
	for i := range r {
		r[i].Timestamp = 100
	}
	if len(detectLedger(r)) != 0 {
		t.Fatal("same group contamination")
	}
}
func TestCurrencyExposureUsesEligibleDetectionNotPrelabelFlag(t *testing.T) {
	s := newModeState(0, 86400)
	s.active[1] = 10
	labels := map[uint32]int64{1: 100}
	e := newExposure()
	r := led(100, 1, 2, 50, "USD")
	r.Label = 1
	if err := e.accumulate(r, s, labels); err != nil {
		t.Fatal(err)
	}
	if e.labeled["USD"] != nil || e.labeledOnset["USD"].Int64() != 50*moneyScale {
		t.Fatal(e)
	}
	e.eligible[1] = 100
	r.Timestamp = 100
	e.accumulate(r, s, labels)
	if e.labeledOnset["USD"].Int64() != 100*moneyScale {
		t.Fatal("same timestamp prevented exposure")
	}
	r.Timestamp = 101
	e.accumulate(r, s, labels)
	if e.labeledOnset["USD"].Int64() != 100*moneyScale {
		t.Fatal("earlier eligible flag ignored")
	}
}
func TestCurrencyMoneyParsingAndOverflow(t *testing.T) {
	for _, s := range []string{"-1", "NaN", "1e4", "1.1234567", "9223372036855"} {
		if _, e := parseMicros(s); e == nil {
			t.Fatalf("accepted %s", s)
		}
	}
	if n, e := parseMicros("0.0100000"); e != nil || n != 10000 {
		t.Fatal(n, e)
	}
	if mappingPaidMismatch("166061714364.73", 166061714364730000) {
		t.Fatal("exact large decimal alignment failed")
	}
	if !mappingPaidMismatch("166061714364.74", 166061714364730000) {
		t.Fatal("different amount accepted")
	}
}
func TestDailyCloseBeforeEpoch(t *testing.T) {
	if batchClose(-1) != 0 || batchClose(-86400) != 0 {
		t.Fatal("negative epoch boundary")
	}
}

func writeCurrencyFixture(t *testing.T, dir string) Config {
	t.Helper()
	raw := filepath.Join(dir, "raw.csv")
	f, e := os.Create(raw)
	if e != nil {
		t.Fatal(e)
	}
	w := csv.NewWriter(f)
	w.Write([]string{"Timestamp", "From Bank", "Account", "To Bank", "Account", "Amount Received", "Receiving Currency", "Amount Paid", "Payment Currency", "Payment Format", "Is Laundering"})
	for _, r := range exampleRows() {
		w.Write([]string{time.Unix(1661990400+r.Timestamp/60*60, 0).UTC().Format("2006/01/02 15:04"), "1", fmt.Sprint(r.From), "1", fmt.Sprint(r.To), moneyString(r.Received), r.Receiving, moneyString(r.Paid), r.Payment, "ACH", "1"})
	}
	w.Flush()
	f.Close()
	ledger, e := loadLedger(raw)
	if e != nil {
		t.Fatal(e)
	}
	mapping := filepath.Join(dir, "mapping.csv")
	var rows [][]string
	order := make([]int, len(ledger))
	for i := range order {
		order[i] = i
	}
	sort.SliceStable(order, func(i, j int) bool { return ledger[order[i]].Timestamp < ledger[order[j]].Timestamp })
	for i, k := range order {
		r := ledger[k]
		rows = append(rows, []string{fmt.Sprint(i), fmt.Sprint(k), fmt.Sprint(r.Timestamp), fmt.Sprint(r.From), fmt.Sprint(r.To), strconvAmount(r.Paid), fmt.Sprint(r.Label)})
	}
	writeMappingFixture(t, mapping, rows)
	return Config{RawInputPath: raw, MappingPath: mapping, StreamingFlagsPath: filepath.Join(dir, "stream.csv"), DailyBatchFlagsPath: filepath.Join(dir, "daily.csv"), WeeklyBatchFlagsPath: filepath.Join(dir, "week.csv")}
}
func strconvAmount(m int64) string { return fmt.Sprintf("%.6f", float64(m)/float64(moneyScale)) }
func TestCurrencyEndToEndModesAndRefuseOverwrite(t *testing.T) {
	c := writeCurrencyFixture(t, t.TempDir())
	m, e := RunCurrency(c)
	if e != nil {
		t.Fatal(e)
	}
	if m.RowsProcessed != 6 || m.TotalLabeledTransactions != 6 || m.Streaming.CandidateCount != m.WeeklyBatch.CandidateCount || m.Streaming.CandidateCount != 1 {
		t.Fatalf("%+v", m)
	}
	if m.Streaming.TimeToFlagCount != 1 || m.Streaming.TimeToFlagMedianSeconds == nil || *m.Streaming.TimeToFlagMedianSeconds != 5400 {
		t.Fatalf("TTF %+v", m.Streaming)
	}
	if len(m.Exposure["streaming"].LabeledMoneyBeforeEndpointFlag) != 1 {
		t.Fatal("mixed monetary total")
	}
	a, b := readFlags(t, c.StreamingFlagsPath), readFlags(t, c.DailyBatchFlagsPath)
	if len(a) != len(b) || a[1][8] != b[1][8] || a[1][3] == b[1][3] {
		t.Fatal("availability comparison inconsistent")
	}
	if len(a[0]) != 14 || a[1][10] != "INR" {
		t.Fatal(a)
	}
	if _, e = RunCurrency(c); e == nil {
		t.Fatal("overwrote outputs")
	}
}
func TestCurrencyRejectMappingCorruption(t *testing.T) {
	c := writeCurrencyFixture(t, t.TempDir())
	rows := readFlags(t, c.MappingPath)
	rows[1][5] = "999"
	f, _ := os.Create(c.MappingPath)
	w := csv.NewWriter(f)
	w.WriteAll(rows)
	f.Close()
	if _, e := RunCurrency(c); e == nil {
		t.Fatal("misaligned ledger accepted")
	}
}

func TestCurrencyZeroAmountsAndSameTimeIsolationCannotCompletePath(t *testing.T) {
	rows := []ledgerRow{led(100, 1, 2, 0, "USD"), led(110, 2, 3, 0, "USD"), led(120, 3, 1, 0, "USD")}
	if len(detectLedger(rows)) != 0 {
		t.Fatal("zero-amount cycle flagged")
	}
	rows = []ledgerRow{led(100, 1, 2, 100, "USD"), led(110, 2, 3, 100, "USD"), led(110, 3, 1, 100, "USD")}
	if strings.Contains(codesAt(detectLedger(rows), 2), "CYCLE") {
		t.Fatal("equal-time predecessor leaked")
	}
}
func TestCurrencyLargeAggregateRemainsExact(t *testing.T) {
	e := newExposure()
	s := newModeState(0, 86400)
	labels := map[uint32]int64{}
	r := led(100, 1, 2, 9000000000000, "JPY")
	for i := 0; i < 3; i++ {
		if err := e.accumulate(r, s, labels); err != nil {
			t.Fatal(err)
		}
	}
	if got := e.output().AllMoneyBeforeEndpointFlag["JPY"]; got != "27000000000000.000000" {
		t.Fatal(got)
	}
}
