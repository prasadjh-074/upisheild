package main

import (
	"bufio"
	"bytes"
	"context"
	"encoding/csv"
	"encoding/json"
	"flag"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"
	r "upishield/experimental/completionphase2"
	"upishield/internal/flags"
)

type trace struct {
	Ready, Start, Done, Enqueued, Send, PostDone, Received time.Time
	ID                                                     uint64
	SSEID                                                  uint64
	Flag                                                   flags.Candidate
	Duplicate                                              int
}
type bench struct {
	mu     sync.Mutex
	items  map[string]*trace
	client *http.Client
	base   string
	errors []string
}

func key(source int64, account string) string { return fmt.Sprint(source) + ":" + account }
func (b *bench) Send(ctx context.Context, f flags.IncomingFlag) error {
	k := key(*f.SourceRowPosition, f.AccountID)
	b.mu.Lock()
	v := b.items[k]
	v.Send = time.Now()
	b.mu.Unlock()
	data, _ := json.Marshal(f)
	req, _ := http.NewRequestWithContext(ctx, "POST", b.base+"/api/flags", bytes.NewReader(data))
	req.Header.Set("Content-Type", "application/json")
	resp, e := b.client.Do(req)
	if e != nil {
		return e
	}
	defer resp.Body.Close()
	if resp.StatusCode != 202 {
		return fmt.Errorf("rejected: HTTP %d", resp.StatusCode)
	}
	var got struct {
		Accepted bool            `json:"accepted"`
		Flag     flags.Candidate `json:"flag"`
	}
	if e = json.NewDecoder(resp.Body).Decode(&got); e != nil {
		return e
	}
	b.mu.Lock()
	v.PostDone = time.Now()
	v.ID = got.Flag.ID
	v.Flag = got.Flag
	b.mu.Unlock()
	if !got.Accepted || got.Flag.ReleaseStatus != flags.ManualReviewOnly || got.Flag.Decision != "manual_review_candidate" {
		return fmt.Errorf("unsafe response")
	}
	return nil
}
func fixture(path string, cases int) {
	f, e := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0644)
	if e != nil {
		panic(e)
	}
	defer f.Close()
	w := csv.NewWriter(f)
	w.Write(r.MappingHeader)
	positions := int64(0)
	for slot, offset := range []int64{0, 1200, 2700, 3900, 4200, 5400} {
		for i := 0; i < cases; i++ {
			base := 10000 + i*8
			from, to, amount := base+slot, base+3, []int{20000, 15000, 25000, 19000, 19000, 19500}[slot]
			if slot >= 3 {
				from, to = base+3, base+slot+1
			}
			w.Write([]string{fmt.Sprint(positions), fmt.Sprint(positions), fmt.Sprint(1662026400 + offset), fmt.Sprint(from), fmt.Sprint(to), fmt.Sprint(amount), "0"})
			positions++
		}
	}
	w.Flush()
	if e = w.Error(); e != nil {
		panic(e)
	}
}
func quant(samples []float64) map[string]any {
	if len(samples) == 0 {
		return map[string]any{"samples": 0}
	}
	sort.Float64s(samples)
	q := func(f float64) float64 { return samples[int(f*float64(len(samples)-1))] }
	return map[string]any{"samples": len(samples), "p50_ms": q(.5), "p95_ms": q(.95), "p99_ms": q(.99), "max_ms": q(1)}
}
func main() {
	dir := flag.String("out", "", "new output directory")
	cases := flag.Int("cases", 1100, "independent deterministic engineering cases, labels0; not accuracy evidence")
	warm := flag.Int("warmup", 100, "first successful candidates excluded")
	capacity := flag.Int("queue", 4096, "async delivery queue")
	base := flag.String("api", "http://127.0.0.1:28080", "local API")
	flag.Parse()
	if *dir == "" {
		panic("out required")
	}
	os.MkdirAll(*dir, 0755)
	path := filepath.Join(*dir, "fixture.csv")
	fixture(path, *cases)
	b := &bench{items: map[string]*trace{}, client: &http.Client{Timeout: 5 * time.Second}, base: *base}
	stream, e := http.Get(*base + "/events")
	if e != nil {
		panic(e)
	}
	defer stream.Body.Close()
	if stream.StatusCode != 200 {
		panic(stream.Status)
	}
	capture, _ := os.Create(filepath.Join(*dir, "sse_capture.txt"))
	defer capture.Close()
	done := make(chan struct{})
	go func() {
		defer close(done)
		scanner := bufio.NewScanner(stream.Body)
		scanner.Buffer(make([]byte, 4096), 1<<20)
		for scanner.Scan() {
			line := scanner.Text()
			capture.WriteString(line + "\n")
			if !strings.HasPrefix(line, "data: ") {
				continue
			}
			var event flags.Event
			if json.Unmarshal([]byte(strings.TrimPrefix(line, "data: ")), &event) != nil || event.Type != "flag" || event.Flag.SourceRowPosition == nil {
				continue
			}
			k := key(*event.Flag.SourceRowPosition, event.Flag.AccountID)
			b.mu.Lock()
			if v := b.items[k]; v != nil {
				if !v.Received.IsZero() {
					v.Duplicate++
				}
				v.Received = time.Now()
				v.SSEID = event.Flag.ID
				if v.ID != 0 && v.ID != event.Flag.ID {
					b.errors = append(b.errors, "ID mismatch")
				}
			}
			b.mu.Unlock()
		}
	}()
	started := time.Now()
	metrics, e := r.Replay(context.Background(), r.Config{InputPath: path, Policy: "rules", Speed: 0, MaxAccounts: 520000, QueueCapacity: *capacity, APIURL: *base, Sink: b, Trace: func(f flags.IncomingFlag, ready, start, done, enqueued time.Time) {
		b.mu.Lock()
		b.items[key(*f.SourceRowPosition, f.AccountID)] = &trace{Ready: ready, Start: start, Done: done, Enqueued: enqueued}
		b.mu.Unlock()
	}})
	if e != nil {
		panic(e)
	}
	deadline := time.Now().Add(5 * time.Second)
	for time.Now().Before(deadline) {
		b.mu.Lock()
		received := 0
		for _, v := range b.items {
			if !v.Received.IsZero() {
				received++
			}
		}
		b.mu.Unlock()
		if int64(received) >= metrics.APIAccepted {
			break
		}
		time.Sleep(5 * time.Millisecond)
	}
	b.mu.Lock()
	var list []*trace
	var duplicates int
	for _, v := range b.items {
		duplicates += v.Duplicate
		if !v.Received.IsZero() {
			list = append(list, v)
		}
	}
	sort.Slice(list, func(i, j int) bool { return list[i].Start.Before(list[j].Start) })
	if len(list) > *warm {
		list = list[*warm:]
	} else {
		list = nil
	}
	durations := map[string][]float64{}
	seen := map[uint64]bool{}
	safe, reasons := true, true
	for _, v := range list {
		if v.ID != v.SSEID {
			b.errors = append(b.errors, "POST/SSE ID mismatch")
		}
		if seen[v.SSEID] {
			duplicates++
		}
		seen[v.SSEID] = true
		safe = safe && v.Flag.ReleaseStatus == flags.ManualReviewOnly && v.Flag.Decision == "manual_review_candidate"
		for _, code := range []string{"FANIN_3", "FANOUT_3", "HOLD_45M", "PASSTHRU_96"} {
			found := false
			for _, r := range v.Flag.ReasonCodes {
				found = found || r == code
			}
			reasons = reasons && found
		}
		for name, d := range map[string]time.Duration{"validated_input_ready_to_SSE": v.Received.Sub(v.Ready), "group_buffer_and_expiration": v.Start.Sub(v.Ready), "detector_processing": v.Done.Sub(v.Start), "async_queue_and_handoff": v.Send.Sub(v.Enqueued), "HTTP_POST_roundtrip": v.PostDone.Sub(v.Send), "POST_start_to_SSE": v.Received.Sub(v.Send)} {
			durations[name] = append(durations[name], float64(d)/float64(time.Millisecond))
		}
	}
	result := map[string]any{"engineering_fixture": true, "not_fraud_accuracy_evidence": true, "cases": *cases, "transactions": *cases * 6, "warmup_candidates": *warm, "async_workers": 1, "queue_capacity": *capacity, "SSE_benchmark_clients": 1, "wall_seconds": time.Since(started).Seconds(), "replay_metrics": metrics, "duplicate_event_ids": duplicates, "reason_codes_match_synopsis": reasons, "manual_review_only": safe, "errors": b.errors, "latency": map[string]any{}}
	for k, v := range durations {
		result["latency"].(map[string]any)[k] = quant(v)
	}
	b.mu.Unlock()
	data, _ := json.MarshalIndent(result, "", "  ")
	os.WriteFile(filepath.Join(*dir, "result.json"), data, 0644)
	fmt.Println(string(data))
	// One successful fixture can be used as the browser-visible demonstration.
	if *cases == 1 {
		resp, e := http.Get(*base + "/risk/10003")
		if e == nil {
			var v any
			json.NewDecoder(resp.Body).Decode(&v)
			resp.Body.Close()
			d, _ := json.MarshalIndent(v, "", "  ")
			os.WriteFile(filepath.Join(*dir, "risk_lookup.json"), d, 0644)
		}
	}
	stream.Body.Close()
	<-done
	_ = strconv.Itoa(0)
}
