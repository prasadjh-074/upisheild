package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"math"
	"os"
	"runtime"
	"sort"
	"time"
	m "upishield/experimental/mlprecision"
)

func main() {
	model := flag.String("model", "", "text model")
	schema := flag.String("schema", "", "versioned schema")
	hash := flag.String("schema-sha", "", "pinned schema SHA256")
	fixture := flag.String("fixture", "", "preencoded private parity fixture")
	flag.Parse()
	p, e := m.LoadEncoded(*model, *schema, *hash)
	if e != nil {
		panic(e)
	}
	var rows []struct {
		Features []float64 `json:"features"`
		Python   float64   `json:"python_probability"`
	}
	b, e := os.ReadFile(*fixture)
	if e != nil {
		panic(e)
	}
	if e = json.Unmarshal(b, &rows); e != nil {
		panic(e)
	}
	if len(rows) == 0 {
		panic("no fixture rows")
	}
	max := 0.
	for _, row := range rows {
		s, e := p.PredictEncoded(row.Features)
		if e != nil {
			panic(e)
		}
		if d := math.Abs(s - row.Python); d > max {
			max = d
		}
	}
	if max > 1e-12 {
		panic(fmt.Sprintf("parity error %g", max))
	}
	for i := 0; i < 100; i++ {
		p.PredictEncoded(rows[i%len(rows)].Features)
	}
	times := make([]float64, 10000)
	for i := range times {
		start := time.Now()
		if _, e := p.PredictEncoded(rows[i%len(rows)].Features); e != nil {
			panic(e)
		}
		times[i] = float64(time.Since(start)) / float64(time.Millisecond)
	}
	sort.Float64s(times)
	var mem runtime.MemStats
	runtime.ReadMemStats(&mem)
	d, _ := json.MarshalIndent(map[string]any{"parity_rows": len(rows), "max_absolute_error": max, "tolerance": 1e-12, "samples": len(times), "warmup": 100, "p50_ms": times[4999], "p95_ms": times[9499], "p99_ms": times[9899], "go_heap_alloc_bytes_after": mem.HeapAlloc, "go_sys_bytes_after": mem.Sys, "scope": "preencoded model inference only,including per-call float32 quantization/allocation; excludes raw feature state,preprocessing,Redis,API,SSE,browser", "production_integration": false}, "", "  ")
	fmt.Println(string(d))
}
