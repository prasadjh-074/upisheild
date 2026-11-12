// Package replayer provides deterministic, controlled-speed replay over the
// existing event-time mapping. It preserves source-row traceability and uses
// same-timestamp isolation while keeping candidate delivery optional and
// bounded.
package completionphase3

import (
	"bufio"
	"context"
	"encoding/csv"
	"encoding/json"
	"fmt"
	"io"
	"math"
	"net/http"
	"os"
	"runtime"
	rmetrics "runtime/metrics"
	"sort"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"github.com/dmitryikh/leaves"

	"upishield/internal/detectors"
	"upishield/internal/eventtime"
	"upishield/internal/flags"
	"upishield/internal/graph"
)

const (
	DefaultInput                     = "event_time/ordered_transactions.csv"
	DefaultGraphWindowSeconds  int64 = 24 * 60 * 60
	LegacyMLGraphWindowSeconds int64 = 7 * 24 * 60 * 60
	DefaultMaxAccounts               = 520000
	DefaultQueueCapacity             = 256
	MaxReplaySpeed                   = 1000.0
)

var MappingHeader = []string{"EventTimePosition", "SourceRowPosition", "Timestamp", "FromID", "ToID", "Amount", "Is_Laundering"}

type Clock interface {
	Now() time.Time
	SleepUntil(context.Context, time.Time) error
}
type RealClock struct{}

func (RealClock) Now() time.Time { return time.Now() }
func (RealClock) SleepUntil(ctx context.Context, target time.Time) error {
	d := time.Until(target)
	if d <= 0 {
		return nil
	}
	t := time.NewTimer(d)
	defer t.Stop()
	select {
	case <-ctx.Done():
		return ctx.Err()
	case <-t.C:
		return nil
	}
}

type Config struct {
	InputPath, FeaturePath     string
	Speed                      float64
	MaxEvents, StartRow        int64
	Policy, APIURL             string
	GraphWindowSeconds         int64
	MaxAccounts, QueueCapacity int
	Clock                      Clock
	Sink                       Sink
	HTTPClient                 *http.Client
	Trace                      func(flags.IncomingFlag, time.Time, time.Time, time.Time, time.Time)
}
type Sink interface {
	Send(context.Context, flags.IncomingFlag) error
}
type NopSink struct{}

func (NopSink) Send(context.Context, flags.IncomingFlag) error { return nil }

type Metrics struct {
	InputPath                     string                        `json:"input_path"`
	RowsProcessed                 int64                         `json:"rows_processed"`
	TimestampGroups               int64                         `json:"timestamp_groups_processed"`
	StartRow                      int64                         `json:"start_row"`
	MaxEvents                     int64                         `json:"max_events"`
	ConfiguredSpeed               float64                       `json:"configured_speed"`
	NoPacingMode                  bool                          `json:"no_pacing_mode"`
	Policy                        string                        `json:"policy"`
	WallClockRuntimeSeconds       float64                       `json:"wall_clock_runtime_seconds"`
	ThroughputEventsPerSecond     float64                       `json:"throughput_events_per_second"`
	CandidateCount                int64                         `json:"candidate_count"`
	MLThreshold                   float64                       `json:"ml_threshold,omitempty"`
	MLZeroCandidatesAtThreshold   bool                          `json:"ml_zero_candidates_at_threshold,omitempty"`
	MLSafeThresholdZeroCandidates bool                          `json:"ml_safe_threshold_zero_candidates,omitempty"`
	APIQueued                     int64                         `json:"api_queued"`
	APIAccepted                   int64                         `json:"api_accepted"`
	APIRejected                   int64                         `json:"api_rejected"`
	APIFailed                     int64                         `json:"api_failed"`
	APIDropped                    int64                         `json:"api_dropped"`
	LatencyP50Milliseconds        float64                       `json:"processing_latency_p50_ms"`
	LatencyP95Milliseconds        float64                       `json:"processing_latency_p95_ms"`
	LatencyP99Milliseconds        float64                       `json:"processing_latency_p99_ms"`
	PeakGoHeapAllocBytes          uint64                        `json:"peak_go_heap_alloc_bytes"`
	PeakGoSysBytes                uint64                        `json:"peak_go_sys_bytes"`
	PeakRuntimeTotalMemoryBytes   uint64                        `json:"peak_runtime_total_memory_bytes"`
	LateOrRejectedEvents          int64                         `json:"late_or_rejected_events"`
	TemporalSearchCounters        detectors.TemporalSearchStats `json:"temporal_search_counters"`
	MaximumEdgesExaminedPerEvent  uint64                        `json:"maximum_edges_examined_per_event"`
	ConfiguredWorkBudgetPerEvent  int                           `json:"configured_work_budget_per_event"`
	ConfiguredBranchingCap        int                           `json:"configured_branching_cap"`
	WorkBudgetLimitReached        bool                          `json:"work_budget_limit_reached"`
	BranchingLimitReached         bool                          `json:"branching_limit_reached"`
	ManualReviewOnly              bool                          `json:"manual_review_only"`
	LatencyExcludesPacing         bool                          `json:"latency_excludes_intentional_replay_pacing"`
	LatencyExcludesBrowserRender  bool                          `json:"latency_excludes_external_browser_render"`
	GoVersion                     string                        `json:"go_version"`
	OS                            string                        `json:"os"`
	Architecture                  string                        `json:"architecture"`
	BenchmarkConfiguration        map[string]any                `json:"benchmark_configuration"`
}
type txRow struct {
	tx       eventtime.Transaction
	features []string
	arrival  time.Time
}

type AsyncSink struct {
	ctx                                         context.Context
	cancel                                      context.CancelFunc
	queue                                       chan flags.IncomingFlag
	sink                                        Sink
	wg                                          sync.WaitGroup
	once                                        sync.Once
	sendMu                                      sync.RWMutex
	closing                                     chan struct{}
	queued, accepted, rejected, failed, dropped atomic.Int64
}

func NewAsyncSink(parent context.Context, sink Sink, capacity int) *AsyncSink {
	if capacity <= 0 {
		capacity = DefaultQueueCapacity
	}
	ctx, cancel := context.WithCancel(parent)
	a := &AsyncSink{ctx: ctx, cancel: cancel, queue: make(chan flags.IncomingFlag, capacity), sink: sink, closing: make(chan struct{})}
	a.wg.Add(1)
	go a.worker()
	return a
}
func (a *AsyncSink) worker() {
	defer a.wg.Done()
	for item := range a.queue {
		if err := a.sink.Send(a.ctx, item); err != nil {
			if strings.HasPrefix(err.Error(), "rejected:") {
				a.rejected.Add(1)
			} else {
				a.failed.Add(1)
			}
		} else {
			a.accepted.Add(1)
		}
	}
}

// TrySend retains its historical name but now applies bounded backpressure.
// False means admission was cancelled/closed, never silent queue overflow.
func (a *AsyncSink) TrySend(item flags.IncomingFlag) bool {
	a.sendMu.RLock()
	defer a.sendMu.RUnlock()
	select {
	case <-a.closing:
		a.dropped.Add(1)
		return false
	case <-a.ctx.Done():
		a.dropped.Add(1)
		return false
	default:
	}
	select {
	case <-a.closing:
		a.dropped.Add(1)
		return false
	case <-a.ctx.Done():
		a.dropped.Add(1)
		return false
	case a.queue <- item:
		a.queued.Add(1)
		return true
	}
}

// Close stops admission, drains accepted work, and cancels delivery after a
// 30-second grace period. Sinks must honor context cancellation. Failed HTTP
// requests are counted, not retried (their acceptance may be ambiguous).
func (a *AsyncSink) Close() {
	a.once.Do(func() { close(a.closing); a.sendMu.Lock(); close(a.queue); a.sendMu.Unlock() })
	timer := time.AfterFunc(30*time.Second, a.cancel)
	a.wg.Wait()
	timer.Stop()
	a.cancel()
}
func (a *AsyncSink) Counts() (int64, int64, int64, int64, int64) {
	return a.queued.Load(), a.accepted.Load(), a.rejected.Load(), a.failed.Load(), a.dropped.Load()
}

type HTTPSink struct {
	URL    string
	Client *http.Client
}

func (h HTTPSink) Send(ctx context.Context, item flags.IncomingFlag) error {
	b, e := json.Marshal(item)
	if e != nil {
		return e
	}
	req, e := http.NewRequestWithContext(ctx, http.MethodPost, strings.TrimRight(h.URL, "/")+"/api/flags", strings.NewReader(string(b)))
	if e != nil {
		return e
	}
	req.Header.Set("Content-Type", "application/json")
	c := h.Client
	if c == nil {
		c = &http.Client{Timeout: 5 * time.Second}
	}
	resp, e := c.Do(req)
	if e != nil {
		return e
	}
	defer resp.Body.Close()
	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		return fmt.Errorf("rejected: HTTP %s", resp.Status)
	}
	return nil
}

type scorer struct {
	model     *leaves.Ensemble
	threshold float64
}

func loadML(modelPath, thresholdPath string) (*scorer, error) {
	m, e := leaves.LGEnsembleFromFile(modelPath, true)
	if e != nil {
		return nil, e
	}
	if m.NFeatures() != 12 {
		return nil, fmt.Errorf("event-time model has %d features, want 12", m.NFeatures())
	}
	b, e := os.ReadFile(thresholdPath)
	if e != nil {
		return nil, e
	}
	t, e := strconv.ParseFloat(strings.TrimSpace(string(b)), 64)
	if e != nil || t < 0 || t > 1 {
		return nil, fmt.Errorf("invalid event-time threshold")
	}
	rb, e := os.ReadFile("event_time/release_status.json")
	if e != nil {
		return nil, e
	}
	var d struct {
		ReleaseStatus           string `json:"release_status"`
		AutomatedActionsAllowed bool   `json:"automated_actions_allowed"`
	}
	if e = json.Unmarshal(rb, &d); e != nil {
		return nil, e
	}
	if d.ReleaseStatus != flags.ManualReviewOnly || d.AutomatedActionsAllowed {
		return nil, fmt.Errorf("event-time release guard is not manual_review_only")
	}
	return &scorer{m, t}, nil
}
func (s *scorer) score(row []string) (float64, error) {
	if len(row) != 14 {
		return 0, fmt.Errorf("feature row has %d columns, want 14", len(row))
	}
	x := make([]float64, 12)
	for i := range x {
		v, e := strconv.ParseFloat(row[i+1], 64)
		if e != nil {
			return 0, e
		}
		x[i] = float64(float32(v))
	}
	out := []float64{0}
	if e := s.model.Predict(x, 0, out); e != nil {
		return 0, e
	}
	return out[0], nil
}
func parseMapping(r []string) (eventtime.Transaction, error) {
	if len(r) != 7 {
		return eventtime.Transaction{}, fmt.Errorf("mapping row has %d columns", len(r))
	}
	pi := func(v string) (int64, error) { return strconv.ParseInt(v, 10, 64) }
	_, e := pi(r[0])
	if e != nil {
		return eventtime.Transaction{}, e
	}
	src, e := pi(r[1])
	if e != nil {
		return eventtime.Transaction{}, e
	}
	ts, e := pi(r[2])
	if e != nil {
		return eventtime.Transaction{}, e
	}
	from, e := strconv.ParseUint(r[3], 10, 32)
	if e != nil {
		return eventtime.Transaction{}, e
	}
	to, e := strconv.ParseUint(r[4], 10, 32)
	if e != nil {
		return eventtime.Transaction{}, e
	}
	amt, e := strconv.ParseFloat(r[5], 64)
	if e != nil || math.IsNaN(amt) || math.IsInf(amt, 0) || amt < 0 {
		return eventtime.Transaction{}, fmt.Errorf("invalid amount")
	}
	lab, e := strconv.ParseInt(r[6], 10, 8)
	if e != nil || lab < 0 || lab > 1 {
		return eventtime.Transaction{}, fmt.Errorf("invalid label")
	}
	return eventtime.Transaction{Timestamp: ts, FromID: uint32(from), ToID: uint32(to), Amount: amt, Label: int8(lab), SourceRowPosition: src}, nil
}
func detectFlags(g *graph.SlidingGraph, tx eventtime.Transaction) []flags.IncomingFlag {
	result, _ := detectFlagsWithStats(g, tx)
	return result
}

func detectFlagsWithStats(g *graph.SlidingGraph, tx eventtime.Transaction) ([]flags.IncomingFlag, detectors.TemporalSearchStats) {
	c := graph.CompactTx{Timestamp: tx.Timestamp, FromID: tx.FromID, ToID: tx.ToID, Amount: tx.Amount}
	by := map[uint32][]string{}
	if ok, r := detectors.CheckMuleRiskForTransaction(tx.FromID, &g.Nodes[tx.FromID], c); ok {
		by[tx.FromID] = append(by[tx.FromID], strings.Split(r, ",")...)
	}
	if tx.ToID != tx.FromID {
		if ok, r := detectors.CheckMuleRiskForTransaction(tx.ToID, &g.Nodes[tx.ToID], c); ok {
			by[tx.ToID] = append(by[tx.ToID], strings.Split(r, ",")...)
		}
	}
	temporal, stats := detectors.DetectTemporalPatternsWithStats(g, c)
	by[tx.FromID] = append(by[tx.FromID], temporal...)
	accounts := []uint32{}
	for a := range by {
		if len(by[a]) > 0 {
			accounts = append(accounts, a)
		}
	}
	sort.Slice(accounts, func(i, j int) bool { return accounts[i] < accounts[j] })
	out := []flags.IncomingFlag{}
	for _, a := range accounts {
		seen := map[string]struct{}{}
		rs := []string{}
		for _, r := range by[a] {
			if _, ok := seen[r]; !ok {
				seen[r] = struct{}{}
				rs = append(rs, r)
			}
		}
		sort.Strings(rs)
		src := tx.SourceRowPosition
		available := tx.Timestamp
		out = append(out, flags.IncomingFlag{SourceRowPosition: &src, EventTimestamp: tx.Timestamp, DetectionTimestamp: tx.Timestamp, FlagAvailabilityTimestamp: &available, AccountID: strconv.FormatUint(uint64(a), 10), FromID: strconv.FormatUint(uint64(tx.FromID), 10), ToID: strconv.FormatUint(uint64(tx.ToID), 10), Amount: tx.Amount, ReasonCodes: rs, ReleaseStatus: flags.ManualReviewOnly})
	}
	return out, stats
}
func validateSpeed(s float64) error {
	if math.IsNaN(s) || math.IsInf(s, 0) || s < 0 || s > MaxReplaySpeed || (s > 0 && s < 1) {
		return fmt.Errorf("speed must be 0 (no pacing) or between 1 and %.0f", MaxReplaySpeed)
	}
	return nil
}

func Replay(ctx context.Context, cfg Config) (Metrics, error) {
	if cfg.InputPath == "" {
		cfg.InputPath = DefaultInput
	}
	if cfg.Policy == "" {
		cfg.Policy = "rules"
	}
	if cfg.Policy != "rules" && cfg.Policy != "ml" {
		return Metrics{}, fmt.Errorf("policy must be rules or ml")
	}
	if e := validateSpeed(cfg.Speed); e != nil {
		return Metrics{}, e
	}
	if cfg.GraphWindowSeconds <= 0 {
		cfg.GraphWindowSeconds = DefaultGraphWindowSeconds
		if cfg.Policy == "ml" {
			cfg.GraphWindowSeconds = LegacyMLGraphWindowSeconds
		}
	}
	if cfg.MaxAccounts <= 0 {
		cfg.MaxAccounts = DefaultMaxAccounts
	}
	if cfg.Clock == nil {
		cfg.Clock = RealClock{}
	}
	f, e := os.Open(cfg.InputPath)
	if e != nil {
		return Metrics{}, e
	}
	defer f.Close()
	rd := csv.NewReader(bufio.NewReaderSize(f, 4*1024*1024))
	head, e := rd.Read()
	if e != nil || strings.Join(head, ",") != strings.Join(MappingHeader, ",") {
		return Metrics{}, fmt.Errorf("invalid mapping header")
	}
	var sc *scorer
	if cfg.Policy == "ml" {
		sc, e = loadML("event_time/lgbm_model.txt", "event_time/lgbm_threshold.txt")
		if e != nil {
			return Metrics{}, e
		}
	}
	var fr *csv.Reader
	var ff *os.File
	if cfg.Policy == "ml" {
		path := cfg.FeaturePath
		if path == "" {
			path = "event_time/ml_features.csv"
		}
		ff, e = os.Open(path)
		if e != nil {
			return Metrics{}, e
		}
		defer ff.Close()
		fr = csv.NewReader(bufio.NewReaderSize(ff, 4*1024*1024))
		if _, e = fr.Read(); e != nil {
			return Metrics{}, e
		}
	}
	g := graph.NewSlidingGraph(cfg.MaxAccounts, cfg.GraphWindowSeconds)
	start := cfg.Clock.Now()
	var replayStart time.Time
	var firstTs int64
	var prev *eventtime.Transaction
	group := []txRow{}
	var rows, skipped, groups, candidateCount int64
	latencies := []float64{}
	peakHeap, peakSys, peakRuntime := uint64(0), uint64(0), uint64(0)
	var searchStats detectors.TemporalSearchStats
	var maxWork uint64
	var async *AsyncSink
	if cfg.APIURL != "" {
		sink := cfg.Sink
		if sink == nil {
			sink = HTTPSink{URL: cfg.APIURL, Client: cfg.HTTPClient}
		}
		async = NewAsyncSink(ctx, sink, cfg.QueueCapacity)
		defer async.Close()
	}
	process := func() error {
		if len(group) == 0 {
			return nil
		}
		groups++
		ts := group[0].tx.Timestamp
		if cfg.Policy == "rules" {
			g.AdvanceTime(ts)
		}
		if replayStart.IsZero() {
			replayStart = start
			firstTs = ts
		}
		if cfg.Speed > 0 {
			delta := time.Duration(float64(ts-firstTs) * float64(time.Second) / cfg.Speed)
			if e := cfg.Clock.SleepUntil(ctx, replayStart.Add(delta)); e != nil {
				return e
			}
		}
		for _, it := range group {
			dstart := cfg.Clock.Now()
			var cs []flags.IncomingFlag
			if cfg.Policy == "rules" {
				var stats detectors.TemporalSearchStats
				cs, stats = detectFlagsWithStats(g, it.tx)
				addSearchStats(&searchStats, stats)
				if stats.EdgesExamined > maxWork {
					maxWork = stats.EdgesExamined
				}
			} else {
				p, e := sc.score(it.features)
				if e != nil {
					return e
				}
				if p >= sc.threshold {
					src := it.tx.SourceRowPosition
					score := p
					available := it.tx.Timestamp
					cs = []flags.IncomingFlag{{SourceRowPosition: &src, EventTimestamp: it.tx.Timestamp, DetectionTimestamp: it.tx.Timestamp, FlagAvailabilityTimestamp: &available, AccountID: strconv.FormatUint(uint64(it.tx.FromID), 10), FromID: strconv.FormatUint(uint64(it.tx.FromID), 10), ToID: strconv.FormatUint(uint64(it.tx.ToID), 10), Amount: it.tx.Amount, ModelScore: &score, ReasonCodes: []string{"ML_SCORE"}, ReleaseStatus: flags.ManualReviewOnly}}
				}
			}
			latencies = append(latencies, float64(cfg.Clock.Now().Sub(dstart))/float64(time.Millisecond))
			candidateCount += int64(len(cs))
			for _, c := range cs {
				if cfg.Trace != nil {
					cfg.Trace(c, it.arrival, dstart, time.Now(), time.Now())
				}
				if async != nil {
					if !async.TrySend(c) {
						return fmt.Errorf("candidate admission cancelled or closed")
					}
				}
			}
			sampleRuntime(&peakHeap, &peakSys, &peakRuntime)
		}
		for _, it := range group {
			g.Ingest(graph.CompactTx{Timestamp: it.tx.Timestamp, FromID: it.tx.FromID, ToID: it.tx.ToID, Amount: it.tx.Amount})
		}
		group = nil
		return nil
	}
	for {
		mr, me := rd.Read()
		sourceReady := time.Now()
		if me == io.EOF {
			break
		}
		if me != nil {
			return Metrics{}, me
		}
		var feat []string
		if cfg.Policy == "ml" {
			feat, e = fr.Read()
			if e != nil {
				return Metrics{}, e
			}
		}
		it, e := parseMapping(mr)
		if e != nil {
			return Metrics{}, e
		}
		if int(it.FromID) >= cfg.MaxAccounts || int(it.ToID) >= cfg.MaxAccounts {
			return Metrics{}, fmt.Errorf("account ID exceeds graph capacity at source row %d", it.SourceRowPosition)
		}
		if cfg.Policy == "ml" && (len(feat) != 14 || feat[0] != mr[2] || feat[13] != mr[6]) {
			return Metrics{}, fmt.Errorf("feature/mapping alignment mismatch at row %d", rows)
		}
		if prev != nil && !eventtime.IsSorted([]eventtime.Transaction{*prev, it}) {
			return Metrics{}, fmt.Errorf("input ordering invalid at source row %d", it.SourceRowPosition)
		}
		if it.SourceRowPosition < cfg.StartRow {
			skipped++
			prev = &it
			continue
		}
		if cfg.MaxEvents > 0 && rows >= cfg.MaxEvents {
			break
		}
		if len(group) > 0 && group[0].tx.Timestamp != it.Timestamp {
			if e := process(); e != nil {
				return Metrics{}, e
			}
		}
		group = append(group, txRow{it, feat, sourceReady})
		rows++
		prev = &it
	}
	if e := process(); e != nil {
		return Metrics{}, e
	}
	if async != nil {
		async.Close()
	}
	duration := cfg.Clock.Now().Sub(start).Seconds()
	m := Metrics{InputPath: cfg.InputPath, RowsProcessed: rows, TimestampGroups: groups, StartRow: cfg.StartRow, MaxEvents: cfg.MaxEvents, ConfiguredSpeed: cfg.Speed, NoPacingMode: cfg.Speed == 0, Policy: cfg.Policy, WallClockRuntimeSeconds: duration, ManualReviewOnly: true, LatencyExcludesPacing: true, LatencyExcludesBrowserRender: true, GoVersion: runtime.Version(), OS: runtime.GOOS, Architecture: runtime.GOARCH, PeakGoHeapAllocBytes: peakHeap, PeakGoSysBytes: peakSys, PeakRuntimeTotalMemoryBytes: peakRuntime, LateOrRejectedEvents: 0, CandidateCount: candidateCount, BenchmarkConfiguration: map[string]any{"queue_capacity": cfg.QueueCapacity, "graph_window_seconds": cfg.GraphWindowSeconds, "skipped_before_start_row": skipped}}
	m.TemporalSearchCounters = searchStats
	m.MaximumEdgesExaminedPerEvent = maxWork
	m.ConfiguredWorkBudgetPerEvent = detectors.MaxTemporalSearchWorkPerTransaction
	m.ConfiguredBranchingCap = detectors.MaxTemporalBranching
	m.WorkBudgetLimitReached = searchStats.WorkBudgetExhaustions > 0
	m.BranchingLimitReached = searchStats.BranchingLimitHits > 0
	if sc != nil {
		m.MLThreshold = sc.threshold
		m.MLZeroCandidatesAtThreshold = candidateCount == 0
		m.MLSafeThresholdZeroCandidates = candidateCount == 0 && sc.threshold == 1
	}
	if duration > 0 {
		m.ThroughputEventsPerSecond = float64(rows) / duration
	}
	m.LatencyP50Milliseconds = percentile(latencies, .5)
	m.LatencyP95Milliseconds = percentile(latencies, .95)
	m.LatencyP99Milliseconds = percentile(latencies, .99)
	if async != nil {
		m.APIQueued, m.APIAccepted, m.APIRejected, m.APIFailed, m.APIDropped = async.Counts()
	}
	return m, nil
}
func sampleRuntime(h, s, r *uint64) {
	var m runtime.MemStats
	runtime.ReadMemStats(&m)
	if m.HeapAlloc > *h {
		*h = m.HeapAlloc
	}
	if m.Sys > *s {
		*s = m.Sys
	}
	x := []rmetrics.Sample{{Name: "/memory/classes/total:bytes"}}
	rmetrics.Read(x)
	if v := x[0].Value.Uint64(); v > *r {
		*r = v
	}
}

func addSearchStats(dst *detectors.TemporalSearchStats, value detectors.TemporalSearchStats) {
	dst.SearchesPerformed += value.SearchesPerformed
	dst.EdgesExamined += value.EdgesExamined
	dst.BranchingLimitHits += value.BranchingLimitHits
	dst.WorkBudgetExhaustions += value.WorkBudgetExhaustions
	dst.PathsRejectedByTimestamp += value.PathsRejectedByTimestamp
	dst.PathsRejectedByAmount += value.PathsRejectedByAmount
}

func percentile(v []float64, q float64) float64 {
	if len(v) == 0 {
		return 0
	}
	s := append([]float64(nil), v...)
	sort.Float64s(s)
	return s[int(float64(len(s)-1)*q)]
}
