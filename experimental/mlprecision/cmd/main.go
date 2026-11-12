package main

import (
	"bufio"
	"crypto/sha256"
	"encoding/binary"
	"encoding/csv"
	"encoding/hex"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"reflect"
	"strconv"
	"time"
	m "upishield/experimental/mlprecision"
	p "upishield/experimental/phase3"
	"upishield/internal/eventtime"
)

var rawHeader = []string{"Timestamp", "From Bank", "Account", "To Bank", "Account", "Amount Received", "Receiving Currency", "Amount Paid", "Payment Currency", "Payment Format", "Is Laundering"}

func hash(path string) (string, error) {
	f, e := os.Open(path)
	if e != nil {
		return "", e
	}
	defer f.Close()
	h := sha256.New()
	_, e = io.Copy(h, f)
	return hex.EncodeToString(h.Sum(nil)), e
}
func load(path string) (p.Input, error) {
	f, e := os.Open(path)
	if e != nil {
		return p.Input{}, e
	}
	defer f.Close()
	r := csv.NewReader(f)
	r.ReuseRecord = true
	h, e := r.Read()
	if e != nil || !reflect.DeepEqual(h, rawHeader) {
		return p.Input{}, fmt.Errorf("unexpected original raw header")
	}
	in := p.Input{}
	ids := map[string]uint32{}
	interns := map[string]string{}
	intern := func(s string) string {
		v, ok := interns[s]
		if !ok {
			interns[s] = s
			v = s
		}
		return v
	}
	id := func(bank, acct string) uint32 {
		k := bank + ":" + acct
		v, ok := ids[k]
		if !ok {
			v = uint32(len(ids))
			ids[k] = v
		}
		return v
	}
	for {
		row, e := r.Read()
		if e == io.EOF {
			break
		}
		if e != nil {
			return in, e
		}
		if len(row) != 11 {
			return in, fmt.Errorf("row arity")
		}
		ts, e := time.Parse("2006/01/02 15:04", row[0])
		if e != nil {
			return in, e
		}
		paid, e := p.ParseMoney(row[7])
		if e != nil {
			return in, fmt.Errorf("source row %d paid: %w", len(in.Transactions), e)
		}
		received, e := p.ParseMoney(row[5])
		if e != nil {
			return in, e
		}
		label, e := strconv.ParseInt(row[10], 10, 8)
		if e != nil || label < 0 || label > 1 {
			return in, fmt.Errorf("invalid raw label")
		}
		in.Transactions = append(in.Transactions, eventtime.Transaction{Timestamp: ts.Unix(), FromID: id(row[1], row[2]), ToID: id(row[3], row[4]), Amount: float64(paid) / float64(p.Scale), Label: int8(label), SourceRowPosition: int64(len(in.Transactions))})
		in.Attributes = append(in.Attributes, p.Attr{Paid: paid, Received: received, Payment: intern(row[8]), Receiving: intern(row[6]), Format: intern(row[9])})
	}
	eventtime.SortTransactions(in.Transactions)
	return in, nil
}

func main() {
	input := flag.String("input", "HI-Small_Trans.csv", "immutable raw input")
	out := flag.String("out-dir", "", "NEW output dir")
	flag.Parse()
	if *out == "" {
		panic("out-dir required")
	}
	if _, e := os.Stat(*out); !os.IsNotExist(e) {
		panic("refuse overwrite")
	}
	before, e := hash(*input)
	if e != nil {
		panic(e)
	}
	in, e := load(*input)
	if e != nil {
		panic(e)
	}
	if e = os.MkdirAll(*out, 0755); e != nil {
		panic(e)
	}
	f, e := os.OpenFile(filepath.Join(*out, "extras.f32"), os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0644)
	if e != nil {
		panic(e)
	}
	w := bufio.NewWriterSize(f, 4<<20)
	started := time.Now()
	sum, e := m.Enhance(in, func(i int64, t eventtime.Transaction, values []float32) error {
		return binary.Write(w, binary.LittleEndian, values)
	})
	if e != nil {
		panic(e)
	}
	if e = w.Flush(); e != nil {
		panic(e)
	}
	f.Close()
	after, e := hash(*input)
	if e != nil || before != after {
		panic("source changed")
	}
	h, e := hash(filepath.Join(*out, "extras.f32"))
	if e != nil {
		panic(e)
	}
	data, _ := json.MarshalIndent(map[string]any{"version": m.Version, "names": m.Names, "shape": []int64{sum.Rows, int64(len(m.Names))}, "base_summary": sum, "source_sha256": before, "features_sha256": h, "runtime_seconds": time.Since(started).Seconds(), "ordering": "event time,original source position; equal-time pre-group state; no label features", "prediction_boundary": "completed observed transfer", "paths": "same-currency only; max5hops,16branch,4096work; incomplete searches may miss motifs"}, "", "  ")
	os.WriteFile(filepath.Join(*out, "manifest.json"), append(data, '\n'), 0644)
	fmt.Println(string(data))
}
