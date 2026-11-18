package main

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	p "upishield/experimental/phase1b"
)

func main() {
	if len(os.Args) != 3 {
		panic("usage: runner selected_rule.json NEW_OUTPUT_DIR")
	}
	configPath, dir := os.Args[1], os.Args[2]
	data, e := os.ReadFile(configPath)
	if e != nil {
		panic(e)
	}
	var c p.RuleConfig
	if e = json.Unmarshal(data, &c); e != nil {
		panic(e)
	}
	policy := p.NewRulePolicy(c)
	if e = os.MkdirAll(dir, 0755); e != nil {
		panic(e)
	}
	var samples []uint64
	m, e := p.RunCurrency(p.Config{MappingPath: "event_time/ordered_transactions.csv", RawInputPath: "HI-Small_Trans.csv", StreamingFlagsPath: filepath.Join(dir, "streaming_flags.csv"), DailyBatchFlagsPath: filepath.Join(dir, "daily_batch_flags.csv"), WeeklyBatchFlagsPath: filepath.Join(dir, "weekly_batch_flags.csv"), GraphWindowSeconds: 86400, Choose: policy.Accept, PolicyName: c.Name, Latency: func(ns uint64) { samples = append(samples, ns) }})
	if e != nil {
		panic(e)
	}
	if e = p.WriteCurrencyMetrics(filepath.Join(dir, "metrics.json"), m); e != nil {
		panic(e)
	}
	sort.Slice(samples, func(i, j int) bool { return samples[i] < samples[j] })
	q := func(f float64) any {
		if len(samples) == 0 {
			return nil
		}
		return float64(samples[int(f*float64(len(samples)-1))]) / 1e6
	}
	result := map[string]any{"samples": len(samples), "p50_ms": q(.5), "p95_ms": q(.95), "p99_ms": q(.99), "maximum_ms": q(1), "scope": "actual monotonic time from detector-call entry to candidate-object construction in instrumented Go experiment; includes snapshot/projection/DFS/predicate/cooldown/explanation; excludes pre-group expiration, raw/mapping I/O, graph insertion, CSV/API/Redis/browser and analyst work", "elapsed_time_not_event_time": true}
	out, _ := json.MarshalIndent(result, "", "  ")
	if e = os.WriteFile(filepath.Join(dir, "processing_latency.json"), out, 0644); e != nil {
		panic(e)
	}
	fmt.Println(string(out))
}
