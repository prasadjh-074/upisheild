package samldtransfer

import (
	"bytes"
	"encoding/binary"
	"math/rand/v2"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"testing"
)

func collect(t *testing.T, events []Event, accounts int) ([][]float32, ReplayStats) {
	t.Helper()
	var rows [][]float32
	stats, err := Replay(events, accounts, func(_ Event, row []float32) error {
		rows = append(rows, slices.Clone(row))
		return nil
	})
	if err != nil {
		t.Fatal(err)
	}
	return rows, stats
}

func TestSameTimestampAndFutureNoninterference(t *testing.T) {
	base := []Event{
		{Timestamp: 100, Sender: 0, Receiver: 1, SourceRow: 0},
		{Timestamp: 100, Sender: 2, Receiver: 1, SourceRow: 1},
		{Timestamp: 160, Sender: 1, Receiver: 3, SourceRow: 2},
	}
	prefix, _ := collect(t, base, 5)
	rows, stats := collect(t, append(base,
		Event{Timestamp: 160, Sender: 1, Receiver: 4, SourceRow: 3},
		Event{Timestamp: 220, Sender: 0, Receiver: 1, SourceRow: 4}), 5)
	if stats.Groups != 3 || stats.LargestTie != 2 {
		t.Fatalf("unexpected group counts: %+v", stats)
	}
	for i := range prefix {
		if !slices.Equal(prefix[i], rows[i]) {
			t.Fatalf("future or simultaneous row changed row %d", i)
		}
	}
	if !slices.Equal(rows[2][:fieldsPerEndpoint], []float32{2, 0, 2, 0, 60}) ||
		!slices.Equal(rows[3][:fieldsPerEndpoint], rows[2][:fieldsPerEndpoint]) {
		t.Fatalf("row did not see the expected pre-group history: %v, %v", rows[2], rows[3])
	}
	if !slices.Equal(rows[4][fieldsPerEndpoint:2*fieldsPerEndpoint], []float32{2, 2, 2, 2, 60}) {
		t.Fatalf("next group did not see both transfers: %v", rows[4])
	}
}

func TestWindowExpirationAndRepeatedPeers(t *testing.T) {
	events := make([]Event, 5)
	for i, ts := range []int64{100, 101, 3700, 3701, 7302} {
		events[i] = Event{Timestamp: ts, Sender: 0, Receiver: 1, SourceRow: uint32(i)}
	}
	rows, stats := collect(t, events, 2)
	for _, position := range []int{2, 3} {
		if rows[position][fieldsPerWindow-1] != 2 || rows[position][3] != 1 {
			t.Fatalf("lower window boundary or repeated-peer count differs: %v", rows[position])
		}
	}
	if rows[4][1] != 0 || rows[4][3] != 0 || rows[4][4] != -1 || rows[4][fieldsPerWindow-1] != 0 || stats.Windows[0].Expired != 4 {
		t.Fatalf("expired history survives: %v (%+v)", rows[4], stats.Windows[0])
	}
	if rows[4][fieldsPerWindow+4] != 3601 || rows[4][2*fieldsPerWindow-1] != 4 {
		t.Fatalf("longer window lost active history: %v", rows[4])
	}
}

func TestReplayAgainstDirectHistoryScan(t *testing.T) {
	const accounts = 8
	rng := rand.New(rand.NewPCG(20, 26))
	var events []Event
	ts := int64(100)
	for i := range 420 {
		ts += []int64{0, 0, 60, 3600, 21600, 86401}[rng.IntN(6)]
		events = append(events, Event{Timestamp: ts, Sender: rng.Uint32N(accounts), Receiver: rng.Uint32N(accounts), SourceRow: uint32(i)})
	}
	rows, _ := collect(t, events, accounts)
	for i, row := range events {
		var expected []float32
		for _, w := range windows {
			for _, id := range []uint32{row.Sender, row.Receiver} {
				inPeers, outPeers := map[uint32]bool{}, map[uint32]bool{}
				in, out, lag := 0, 0, int64(-1)
				for _, old := range events[:i] {
					if old.Timestamp >= row.Timestamp || old.Timestamp < row.Timestamp-w {
						continue
					}
					if old.Receiver == id {
						in++
						if old.Sender != id {
							inPeers[old.Sender] = true
						}
					}
					if old.Sender == id {
						out++
						if old.Receiver != id {
							outPeers[old.Receiver] = true
						}
					}
					if old.Sender == id || old.Receiver == id {
						lag = row.Timestamp - old.Timestamp
					}
				}
				expected = append(expected, float32(in), float32(out), float32(len(inPeers)), float32(len(outPeers)), float32(lag))
			}
			var pair float32
			for _, old := range events[:i] {
				if old.Timestamp < row.Timestamp && old.Timestamp >= row.Timestamp-w && old.Sender == row.Sender && old.Receiver == row.Receiver {
					pair++
				}
			}
			expected = append(expected, pair)
		}
		if !slices.Equal(rows[i], expected) {
			t.Fatalf("row %d differs from direct history scan:\n got %v\nwant %v", i, rows[i], expected)
		}
	}
}

func TestInputAdaptersShareFeatureContract(t *testing.T) {
	ibm := strings.Join(ibmHeader, ",") + "\n" +
		"2022/10/07 10:02,01,X,02,X,1,USD,1,USD,Cheque,1\n" +
		"2022/10/07 10:00,01,X,02,X,999,EUR,500,USD,Credit Card,0\n"
	saml := strings.Join(samldHeader, ",") + "\n" +
		"10:02:00,2022-10-07,100,200,7,US Dollar,US Dollar,UK,UK,ACH,0,Normal\n" +
		"10:00:00,2022-10-07,100,200,8,Euro,Yuan,US,UK,Credit card,1,InjectedType\n"
	a, err := readCSV(IBM, strings.NewReader(ibm), 2)
	if err != nil {
		t.Fatal(err)
	}
	b, err := readCSV(SAMLD, strings.NewReader(saml), 2)
	if err != nil {
		t.Fatal(err)
	}
	mutated := strings.Replace(saml, ",ACH,0,Normal", ",ACH,1,OtherTypology", 1)
	c, err := readCSV(SAMLD, strings.NewReader(mutated), 2)
	if err != nil {
		t.Fatal(err)
	}
	if a.Stats.Accounts != 2 || b.Stats.Accounts != 2 || a.Stats.SourceTimeInversions != 1 || !slices.Equal(b.Events, c.Events) {
		t.Fatalf("identity, sorting or label separation differs: %+v %+v", a, b)
	}
	if b.Stats.PaymentFormats["Credit Card"] != 1 || b.Events[0].SourceRow != 1 {
		t.Fatalf("format normalization or source-row tie break differs: %+v", b)
	}
	x, _ := collect(t, a.Events, a.Stats.Accounts)
	y, _ := collect(t, b.Events, b.Stats.Accounts)
	for i := range x {
		if !slices.Equal(x[i], y[i]) {
			t.Fatalf("the shared inputs yielded different features at row %d", i)
		}
	}
}

func TestBinaryOutputIsRepeatableAndRefusesOverwrite(t *testing.T) {
	in := Input{Events: []Event{
		{Timestamp: 100, Sender: 0, Receiver: 0, SourceRow: 1},
		{Timestamp: 101, Sender: 0, Receiver: 1, SourceRow: 0},
	}, Stats: InputStats{Dataset: SAMLD, Accounts: 2}}
	a, b := filepath.Join(t.TempDir(), "a"), filepath.Join(t.TempDir(), "b")
	for _, dir := range []string{a, b} {
		if _, err := WriteBundle(in, dir); err != nil {
			t.Fatal(err)
		}
	}
	for _, name := range []string{"features.f32", "rows.bin", "schema.json", "manifest.json"} {
		first, err := os.ReadFile(filepath.Join(a, name))
		if err != nil {
			t.Fatal(err)
		}
		second, err := os.ReadFile(filepath.Join(b, name))
		if err != nil || !bytes.Equal(first, second) {
			t.Fatalf("output changed across runs: %s", name)
		}
		if name == "rows.bin" && (len(first) != 2*IndexRecordBytes || binary.LittleEndian.Uint32(first[8:12]) != 1) {
			t.Fatal("index does not retain original source row in event order")
		}
	}
	if _, err := WriteBundle(in, a); err == nil {
		t.Fatal("bundle overwrote a previous run")
	}
}
