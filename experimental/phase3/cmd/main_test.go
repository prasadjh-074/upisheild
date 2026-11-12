package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestRawSourceIdentityCurrencyAndStableOrder(t *testing.T) {
	path := filepath.Join(t.TempDir(), "raw.csv")
	header := strings.Join(rawHeader, ",") + "\n"
	body := "2022/09/01 00:02,001,A,002,A,80,EUR,100,USD,ACH,1\n2022/09/01 00:01,001,A,002,A,70,EUR,90,USD,Wire,0\n2022/09/01 00:01,002,A,001,A,5,USD,5,USD,ACH,0\n"
	if e := os.WriteFile(path, []byte(header+body), 0600); e != nil {
		t.Fatal(e)
	}
	in, e := load(path)
	if e != nil {
		t.Fatal(e)
	}
	if in.Transactions[0].SourceRowPosition != 1 || in.Transactions[1].SourceRowPosition != 2 || in.Transactions[2].SourceRowPosition != 0 {
		t.Fatal("tie/order mismatch")
	}
	if in.Transactions[2].FromID == in.Transactions[2].ToID {
		t.Fatal("banks collapsed")
	}
	a := in.Attributes[0]
	if a.Payment != "USD" || a.Receiving != "EUR" || a.Paid != 100000000 || a.Received != 80000000 || in.Transactions[2].Label != 1 {
		t.Fatal("raw attributes or target changed")
	}
	if e = os.WriteFile(path, []byte("wrong,header\n"), 0600); e != nil {
		t.Fatal(e)
	}
	if _, e = load(path); e == nil {
		t.Fatal("incompatible raw schema accepted")
	}
}

func TestSplitManifestPopulationAndGroupGuards(t *testing.T) {
	path := filepath.Join(t.TempDir(), "raw.csv")
	body := strings.Join(rawHeader, ",") + "\n2022/09/01 00:00,1,A,2,B,1,USD,1,USD,ACH,0\n2022/09/01 00:01,1,A,2,B,1,USD,1,USD,ACH,1\n2022/09/01 00:02,1,A,2,B,1,USD,1,USD,ACH,0\n"
	os.WriteFile(path, []byte(body), 0600)
	in, e := load(path)
	if e != nil {
		t.Fatal(e)
	}
	doc := splitDocument{SplitRanges: map[string]splitRange{"train": {0, 1, 1, 0}, "validation": {1, 2, 1, 1}, "test": {2, 3, 1, 0}}}
	if e = validateSplits(in, doc); e != nil {
		t.Fatal(e)
	}
	in.Transactions[1].Timestamp = in.Transactions[0].Timestamp
	if validateSplits(in, doc) == nil {
		t.Fatal("broken timestamp group accepted")
	}
	in.Transactions[1].Timestamp++
	doc.SplitRanges["validation"] = splitRange{1, 2, 1, 0}
	if validateSplits(in, doc) == nil {
		t.Fatal("altered label population accepted")
	}
}
