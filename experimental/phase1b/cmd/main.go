package main

import (
	"bufio"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	p "upishield/experimental/phase1b"
)

// Disk record is explicitly little-endian without Go struct padding.
type record struct {
	Event, Source, Timestamp                                                              int64
	Account, From, To, Currency                                                           uint32
	Label, Role, Baseline, CycleBits, ChainBits, PairTruncated                            uint8
	InAmount, OutAmount, CurrentAmount                                                    float64
	FanIn6, FanOut24, InCount6, OutCount6, OutPeers6, InCount24, OutCount24, PairSample16 uint32
	AgeIn                                                                                 int64
	ProcessNs                                                                             uint64
}

func main() {
	dir := "reports/final_completion/phase1b/work"
	if len(os.Args) > 1 {
		dir = os.Args[1]
	}
	if err := os.MkdirAll(dir, 0755); err != nil {
		panic(err)
	}
	f, err := os.OpenFile(filepath.Join(dir, "probes.bin"), os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0644)
	if err != nil {
		panic(err)
	}
	defer f.Close()
	w := bufio.NewWriterSize(f, 4<<20)
	currencies := map[string]uint32{}
	var rows int64
	conf := p.Config{MappingPath: "event_time/ordered_transactions.csv", RawInputPath: "HI-Small_Trans.csv", StreamingFlagsPath: filepath.Join(dir, "baseline_streaming.csv"), DailyBatchFlagsPath: filepath.Join(dir, "baseline_daily.csv"), WeeklyBatchFlagsPath: filepath.Join(dir, "baseline_weekly.csv"), GraphWindowSeconds: 86400, Probe: func(v p.Probe) {
		code, ok := currencies[v.Currency]
		if !ok {
			code = uint32(len(currencies))
			currencies[v.Currency] = code
		}
		r := record{v.Event, v.Source, v.Timestamp, v.Account, v.From, v.To, code, v.Label, v.Role, v.Baseline, v.CycleBits, v.ChainBits, v.PairTruncated, v.InAmount, v.OutAmount, v.CurrentAmount, v.FanIn6, v.FanOut24, v.InCount6, v.OutCount6, v.OutPeers6, v.InCount24, v.OutCount24, v.PairSample16, v.AgeIn, v.ProcessNs}
		if err := binary.Write(w, binary.LittleEndian, r); err != nil {
			panic(err)
		}
		rows++
	}}
	metrics, err := p.RunCurrency(conf)
	if err != nil {
		panic(err)
	}
	if err = w.Flush(); err != nil {
		panic(err)
	}
	if err = f.Sync(); err != nil {
		panic(err)
	}
	if err = p.WriteCurrencyMetrics(filepath.Join(dir, "baseline_metrics.json"), metrics); err != nil {
		panic(err)
	}
	doc := map[string]any{"probe_rows": rows, "record_bytes": binary.Size(record{}), "byte_order": "little-endian,packed", "currencies": currencies, "scope": "all non-self transaction endpoints; strictly pre-group state plus current row; temporal signal bits reflect original bounded DFS; label is evaluation metadata only", "processing_latency_scope": "monotonic per-account projection, DFS (sender), snapshot construction and explanation; excludes shared graph lookups, export I/O, graph expiration, candidate persistence, API/browser"}
	data, _ := json.MarshalIndent(doc, "", "  ")
	if err = os.WriteFile(filepath.Join(dir, "probe_manifest.json"), data, 0644); err != nil {
		panic(err)
	}
	fmt.Println(string(data))
}
