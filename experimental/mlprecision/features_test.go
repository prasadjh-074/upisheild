package mlprecision

import (
	"reflect"
	"testing"
	"upishield/experimental/phase3"
	"upishield/internal/eventtime"
)

func example() phase3.Input {
	in := phase3.Input{}
	for i, r := range []struct {
		ts   int64
		u, v uint32
	}{{100, 1, 2}, {200, 2, 3}, {300, 3, 1}, {400, 1, 4}} {
		in.Transactions = append(in.Transactions, eventtime.Transaction{Timestamp: r.ts, FromID: r.u, ToID: r.v, Amount: 100, SourceRowPosition: int64(i)})
		in.Attributes = append(in.Attributes, phase3.Attr{Paid: 100 * phase3.Scale, Received: 100 * phase3.Scale, Payment: "INR", Receiving: "INR", Format: "ACH"})
	}
	return in
}
func rows(t *testing.T, in phase3.Input) [][]float32 {
	t.Helper()
	var out [][]float32
	_, e := Enhance(in, func(_ int64, _ eventtime.Transaction, f []float32) error { out = append(out, f); return nil })
	if e != nil {
		t.Fatal(e)
	}
	return out
}
func TestMotifAndConcentration(t *testing.T) {
	r := rows(t, example())
	if r[2][10] != 3 || r[1][0] != 1 || r[0][0] != 0 {
		t.Fatalf("unexpected features %v", r)
	}
}
func TestEqualTimestampIsolationAndFutureNoninterference(t *testing.T) {
	in := example()
	in.Transactions[1].Timestamp = 100
	a := rows(t, in)
	short := phase3.Input{Transactions: in.Transactions[:2], Attributes: in.Attributes[:2]}
	b := rows(t, short)
	if !reflect.DeepEqual(a[:2], b) || a[1][0] != 0 {
		t.Fatal("same/future timestamp leakage")
	}
}
func TestCurrencySeparationAndExpiration(t *testing.T) {
	in := example()
	in.Attributes[0].Payment = "USD"
	in.Attributes[0].Receiving = "USD"
	r := rows(t, in)
	if r[1][0] != 0 || r[2][10] != 0 {
		t.Fatal("currencies contaminated")
	}
	in = example()
	in.Transactions[1].Timestamp = 86501
	in.Transactions = in.Transactions[:2]
	in.Attributes = in.Attributes[:2]
	r = rows(t, in)
	if r[1][0] != 0 {
		t.Fatal("expired edge contaminated")
	}
}
func TestFeaturesIndependentOfLabelsFormatAndRepeatable(t *testing.T) {
	in := example()
	a := rows(t, in)
	for i := range in.Transactions {
		in.Transactions[i].Label = 1
		in.Attributes[i].Format = "Wire"
	}
	b := rows(t, in)
	if !reflect.DeepEqual(a, b) || !reflect.DeepEqual(b, rows(t, in)) {
		t.Fatal("labels/format changed features or nondeterminism")
	}
}
func TestWindowBoundary(t *testing.T) {
	in := example()
	in.Transactions = in.Transactions[:2]
	in.Attributes = in.Attributes[:2]
	in.Transactions[1].Timestamp = 86500
	if rows(t, in)[1][0] != 1 {
		t.Fatal("inclusive window boundary lost")
	}
}
