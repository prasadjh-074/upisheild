package phase3

import (
	"math"
	"math/rand"
	"reflect"
	"strconv"
	"testing"
	"upishield/internal/eventtime"
)

func input(ts []int64, from, to []uint32, paid, recv []string, pc, rc []string) Input {
	in := Input{}
	for i, tm := range ts {
		p, e := ParseMoney(paid[i])
		if e != nil {
			panic(e)
		}
		r, e := ParseMoney(recv[i])
		if e != nil {
			panic(e)
		}
		in.Transactions = append(in.Transactions, eventtime.Transaction{Timestamp: tm, FromID: from[i], ToID: to[i], SourceRowPosition: int64(i)})
		in.Attributes = append(in.Attributes, Attr{Paid: p, Received: r, Payment: pc[i], Receiving: rc[i], Format: "ACH"})
	}
	return in
}
func collect(t *testing.T, in Input) [][]string {
	t.Helper()
	var out [][]string
	_, e := Walk(in, func(_ int64, _ eventtime.Transaction, f []string) error { out = append(out, f); return nil })
	if e != nil {
		t.Fatal(e)
	}
	return out
}
func field(t *testing.T, row []string, name string) string {
	t.Helper()
	for i, n := range FeatureNames() {
		if n == name {
			return row[i]
		}
	}
	t.Fatal(name)
	return ""
}
func TestStaleExpiryBoundariesAndIsolation(t *testing.T) {
	in := input([]int64{100, 3700, 3701, 86500, 86501}, []uint32{1, 2, 2, 2, 2}, []uint32{2, 3, 3, 3, 3}, []string{"10", "1", "1", "1", "1"}, []string{"10", "1", "1", "1", "1"}, []string{"USD", "USD", "USD", "USD", "USD"}, []string{"USD", "USD", "USD", "USD", "USD"})
	rows := collect(t, in)
	for _, tc := range []struct {
		i    int
		f, w string
	}{{1, "Sender_InAmountInCurrency_3600s", "10.000000"}, {2, "Sender_InAmountInCurrency_3600s", "0.000000"}, {3, "Sender_InAmountInCurrency_86400s", "10.000000"}, {4, "Sender_InAmountInCurrency_86400s", "0.000000"}} {
		if got := field(t, rows[tc.i], tc.f); got != tc.w {
			t.Fatalf("%+v got %s", tc, got)
		}
	}
	in.Transactions[1].Timestamp = 100
	rows = collect(t, in)
	if field(t, rows[1], "Sender_InCount_3600s") != "0" {
		t.Fatal("same-time leakage")
	}
}
func TestCurrenciesAndCrossCurrencySettlement(t *testing.T) {
	in := input([]int64{100, 101, 102, 103}, []uint32{1, 3, 2, 2}, []uint32{2, 2, 4, 4}, []string{"100", "7000", "5", "5"}, []string{"100", "80", "5", "5"}, []string{"USD", "INR", "USD", "EUR"}, []string{"USD", "EUR", "USD", "EUR"})
	r := collect(t, in)
	if got := field(t, r[2], "Sender_InAmountInCurrency_86400s"); got != "100.000000" {
		t.Fatal("USD pooled", got)
	}
	if got := field(t, r[3], "Sender_InAmountInCurrency_86400s"); got != "80.000000" {
		t.Fatal("EUR pooled or wrong settlement unit", got)
	}
	if got := field(t, r[3], "Sender_OutAmountInCurrency_86400s"); got != "0.000000" {
		t.Fatal("USD outflow leaked into EUR", got)
	}
	if field(t, r[2], "Sender_InCount_86400s") != "2" {
		t.Fatal("topology counts may span currencies")
	}
	if field(t, r[2], "Sender_RapidForwarding_86400s") != "1" {
		t.Fatal("missing same-currency forwarding")
	}
}
func TestFutureLabelInvarianceDeterminismAndSchema(t *testing.T) {
	in := input([]int64{100, 101}, []uint32{1, 2}, []uint32{2, 3}, []string{"10", "2"}, []string{"10", "2"}, []string{"USD", "USD"}, []string{"USD", "USD"})
	a := collect(t, in)
	if !reflect.DeepEqual(a, collect(t, in)) {
		t.Fatal("nondeterminism")
	}
	in.Transactions[0].Label = 1
	in.Transactions[1].Label = 1
	if !reflect.DeepEqual(a, collect(t, in)) {
		t.Fatal("label leakage")
	}
	in.Transactions = append(in.Transactions, eventtime.Transaction{Timestamp: 10000, FromID: 3, ToID: 4, SourceRowPosition: 2})
	in.Attributes = append(in.Attributes, Attr{Paid: 100 * Scale, Received: 100 * Scale, Payment: "EUR", Receiving: "EUR"})
	if r := collect(t, in); !reflect.DeepEqual(a, r[:2]) {
		t.Fatal("future leakage")
	}
	if e := ValidateContract(Version, SchemaHash(), FeatureNames()); e != nil {
		t.Fatal(e)
	}
	swapped := FeatureNames()
	swapped[0], swapped[1] = swapped[1], swapped[0]
	if ValidateContract(Version, SchemaHash(), swapped) == nil || ValidateContract("legacy-v1", SchemaHash(), FeatureNames()) == nil {
		t.Fatal("schema swap accepted")
	}
	in.Transactions[0], in.Transactions[2] = in.Transactions[2], in.Transactions[0]
	if _, e := Walk(in, func(int64, eventtime.Transaction, []string) error { return nil }); e == nil {
		t.Fatal("unsorted accepted")
	}
	eventtime.SortTransactions(in.Transactions)
	collect(t, in)
}
func TestFixedPointOverflowAndSelfTransfers(t *testing.T) {
	p, e := ParseMoney("1000000000000.000001")
	if e != nil || money(p) != "1000000000000.000001" {
		t.Fatal("precision lost", p, e)
	}
	for _, s := range []string{"-1", "0.0000001", "92233720368548", "NaN", "1e-6"} {
		if _, e := ParseMoney(s); e == nil {
			t.Fatal("invalid accepted", s)
		}
	}
	if _, e := add(math.MaxInt64, 1); e == nil {
		t.Fatal("overflow accepted")
	}
	in := input([]int64{100, 101}, []uint32{1, 1}, []uint32{1, 2}, []string{"10", "2"}, []string{"8", "2"}, []string{"USD", "EUR"}, []string{"EUR", "EUR"})
	r := collect(t, in)
	if field(t, r[1], "Sender_InAmountInCurrency_86400s") != "8.000000" || field(t, r[1], "Sender_OutAmountInCurrency_86400s") != "0.000000" {
		t.Fatal("self/cross currency contamination")
	}
}

// Independent brute-force historical sums/counts/peers against randomized input.
func TestHistoricalReferenceOracle(t *testing.T) {
	rng := rand.New(rand.NewSource(42))
	in := Input{}
	curr := []string{"USD", "INR", "EUR"}
	ts := int64(0)
	for i := 0; i < 250; i++ {
		ts += int64(rng.Intn(2000))
		in.Transactions = append(in.Transactions, eventtime.Transaction{Timestamp: ts, FromID: uint32(rng.Intn(5)), ToID: uint32(rng.Intn(5)), SourceRowPosition: int64(i)})
		in.Attributes = append(in.Attributes, Attr{Paid: int64(rng.Intn(1000)) * Scale, Received: int64(rng.Intn(1000)) * Scale, Payment: curr[rng.Intn(3)], Receiving: curr[rng.Intn(3)]})
	}
	rows := collect(t, in)
	for i, tx := range in.Transactions {
		for _, w := range Windows {
			var sum, n int64
			peers := map[uint32]bool{}
			for j, prior := range in.Transactions {
				if prior.Timestamp >= tx.Timestamp || prior.Timestamp < tx.Timestamp-w {
					continue
				}
				if prior.ToID == tx.FromID {
					n++
					peers[prior.FromID] = true
					if in.Attributes[j].Receiving == in.Attributes[i].Payment {
						sum += in.Attributes[j].Received
					}
				}
			}
			suffix := "_" + strconv.FormatInt(w, 10) + "s"
			if field(t, rows[i], "Sender_InAmountInCurrency"+suffix) != money(sum) || field(t, rows[i], "Sender_InCount"+suffix) != number(n) || field(t, rows[i], "Sender_InPeers"+suffix) != number(int64(len(peers))) {
				t.Fatalf("reference mismatch row=%d window=%d", i, w)
			}
		}
	}
}

func TestZeroInboundMissingValuesAndDuplicatePositions(t *testing.T) {
	in := input([]int64{0, 1}, []uint32{1, 2}, []uint32{2, 3}, []string{"0", "1"}, []string{"0", "1"}, []string{"UNSEEN_CURRENCY", "UNSEEN_CURRENCY"}, []string{"UNSEEN_CURRENCY", "UNSEEN_CURRENCY"})
	r := collect(t, in)
	if field(t, r[1], "Sender_PassRatioInCurrency_3600s") != "" || field(t, r[1], "Sender_NoInboundInCurrency_3600s") != "1" || field(t, r[1], "Sender_HasPriorIn_3600s") != "1" {
		t.Fatal("zero amount history confused with available funds")
	}
	in.Transactions[1].SourceRowPosition = 0
	if _, e := Walk(in, func(int64, eventtime.Transaction, []string) error { return nil }); e == nil {
		t.Fatal("duplicate source row accepted")
	}
}
