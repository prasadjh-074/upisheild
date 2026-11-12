package main

import (
	"crypto/sha256"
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

type count struct{ Rows, Positives int64 }

type splitRange struct {
	Start     int64 `json:"event_time_position_start_inclusive"`
	End       int64 `json:"event_time_position_end_exclusive"`
	Rows      int64 `json:"rows"`
	Positives int64 `json:"positive_count"`
}
type splitDocument struct {
	SplitRanges map[string]splitRange `json:"split_ranges"`
}

func validateSplits(in p.Input, doc splitDocument) error {
	var end int64
	for _, name := range []string{"train", "validation", "test"} {
		r, ok := doc.SplitRanges[name]
		if !ok || r.Start != end || r.End <= r.Start || r.End > int64(len(in.Transactions)) || r.Rows != r.End-r.Start {
			return fmt.Errorf("invalid fixed split %s", name)
		}
		if r.Start > 0 && in.Transactions[r.Start-1].Timestamp == in.Transactions[r.Start].Timestamp {
			return fmt.Errorf("split %s breaks timestamp group", name)
		}
		var positives int64
		for _, tx := range in.Transactions[r.Start:r.End] {
			positives += int64(tx.Label)
		}
		if positives != r.Positives {
			return fmt.Errorf("split %s label count mismatch", name)
		}
		end = r.End
	}
	if len(doc.SplitRanges) != 3 || end != int64(len(in.Transactions)) {
		return fmt.Errorf("fixed split population mismatch")
	}
	return nil
}
func run() error {
	input := flag.String("input", "HI-Small_Trans.csv", "immutable original 11-field raw source")
	out := flag.String("out-dir", "reports/ml/phase3/generated_sample", "new output directory; existing directory refused")
	sample := flag.Int64("sample-every", 10000, "emit every Nth source row plus first row each UTC day; all input events update state; 1 emits full table")
	split := flag.String("split-manifest", "event_time/split_manifest.json", "immutable population boundaries")
	flag.Parse()
	if *sample < 1 {
		return fmt.Errorf("sample-every must be >=1")
	}
	if _, e := os.Stat(*out); !os.IsNotExist(e) {
		return fmt.Errorf("output directory already exists or cannot be inspected: %s", *out)
	}
	before, e := hash(*input)
	if e != nil {
		return e
	}
	var splits splitDocument
	b, e := os.ReadFile(*split)
	if e != nil {
		return e
	}
	if e = json.Unmarshal(b, &splits); e != nil {
		return e
	}
	started := time.Now()
	in, e := load(*input)
	if e != nil {
		return e
	}
	if e = validateSplits(in, splits); e != nil {
		return e
	}
	if e = os.MkdirAll(*out, 0755); e != nil {
		return e
	}
	success := false
	defer func() {
		if !success {
			os.WriteFile(filepath.Join(*out, "INCOMPLETE"), []byte("Generation failed; do not use partial outputs.\n"), 0644)
		}
	}()
	file, e := os.OpenFile(filepath.Join(*out, "features.csv.partial"), os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0644)
	if e != nil {
		return e
	}
	w := csv.NewWriter(file)
	if e = w.Write(p.Headers()); e != nil {
		return e
	}
	var emitted int64
	lastDay := int64(-1)
	pop := map[string]*count{}
	bump := func(key string, label int8) {
		c := pop[key]
		if c == nil {
			c = &count{}
			pop[key] = c
		}
		c.Rows++
		c.Positives += int64(label)
	}
	sum, e := p.Walk(in, func(pos int64, t eventtime.Transaction, features []string) error {
		for name, r := range splits.SplitRanges {
			if pos >= r.Start && pos < r.End {
				bump("split_"+name, t.Label)
			}
		}
		segment := "ordinary_20220901_10"
		if t.Timestamp >= 1662854400 {
			segment = "sparse_pattern_tail_20220911_18"
		}
		bump(segment, t.Label)
		day := t.Timestamp / 86400
		emit := t.SourceRowPosition%*sample == 0 || day != lastDay
		lastDay = day
		if !emit {
			return nil
		}
		emitted++
		meta := []string{strconv.FormatInt(pos, 10), strconv.FormatInt(t.SourceRowPosition, 10), strconv.FormatInt(t.Timestamp, 10), strconv.FormatUint(uint64(t.FromID), 10), strconv.FormatUint(uint64(t.ToID), 10), strconv.FormatInt(int64(t.Label), 10)}
		return w.Write(append(meta, features...))
	})
	w.Flush()
	flushErr := w.Error()
	closeErr := file.Close()
	if e != nil {
		return e
	}
	if flushErr != nil {
		return flushErr
	}
	if closeErr != nil {
		return closeErr
	}
	after, e := hash(*input)
	if e != nil || before != after {
		return fmt.Errorf("input hash changed")
	}
	if e = os.Rename(filepath.Join(*out, "features.csv.partial"), filepath.Join(*out, "features.csv")); e != nil {
		return e
	}
	schema, _ := json.MarshalIndent(p.Schema(), "", "  ")
	if e = os.WriteFile(filepath.Join(*out, "schema.json"), append(schema, '\n'), 0644); e != nil {
		return e
	}
	outputHash, e := hash(filepath.Join(*out, "features.csv"))
	if e != nil {
		return e
	}
	manifest := map[string]any{"status": "complete", "summary": sum, "source_path": *input, "source_sha256_before": before, "source_sha256_after": after, "feature_sha256": outputHash, "emitted_rows": emitted, "sample_every_source_rows": *sample, "sampling_policy": "every Nth original source row plus first event each UTC day; selection independent of label; every input row updates historical state", "population_counts": pop, "runtime_seconds": time.Since(started).Seconds(), "split_manifest_sha256": fmt.Sprintf("%x", sha256.Sum256(b)), "purpose": "experimental features only; no trained model; sampled outputs are not a full training population", "release_status": "manual_review_only", "automated_actions_allowed": false}
	m, _ := json.MarshalIndent(manifest, "", "  ")
	if e = os.WriteFile(filepath.Join(*out, "manifest.json"), append(m, '\n'), 0644); e != nil {
		return e
	}
	success = true
	fmt.Println(string(m))
	return nil
}
func main() {
	if e := run(); e != nil {
		fmt.Fprintln(os.Stderr, e)
		os.Exit(1)
	}
}
