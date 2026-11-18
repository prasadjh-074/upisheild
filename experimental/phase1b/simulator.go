// Package batchsim compares immediate streaming availability with fixed daily
// and weekly batch availability over the same event-time graph replay.
package phase1b

import (
	"bufio"
	"container/heap"
	"crypto/sha256"
	"encoding/csv"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"math"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"time"

	"upishield/internal/detectors"
	"upishield/internal/eventtime"
	"upishield/internal/graph"
)

const (
	BatchDurationSeconds      int64 = 24 * 60 * 60
	WeekDurationSeconds       int64 = 7 * BatchDurationSeconds
	DefaultGraphWindowSeconds int64 = BatchDurationSeconds
	DefaultMaxAccounts              = 520000
)

var MappingHeader = []string{"EventTimePosition", "SourceRowPosition", "Timestamp", "FromID", "ToID", "Amount", "Is_Laundering"}
var FlagHeader = []string{"SourceRowPosition", "EventTimestamp", "DetectionTimestamp", "FlagAvailabilityTimestamp", "Account", "FromID", "ToID", "Amount", "ReasonCodes", "HistoricalLabel"}

type Flag struct {
	SourceRowPosition         int64
	EventTimestamp            int64
	DetectionTimestamp        int64
	FlagAvailabilityTimestamp int64
	Account                   uint32
	FromID                    uint32
	ToID                      uint32
	Amount                    float64
	ReasonCodes               []string
	HistoricalLabel           int8
}

type ModeMetrics struct {
	CandidateCount                  int64            `json:"candidate_count"`
	CandidateRecordTruePositives    int64            `json:"candidate_record_true_positives"`
	CandidateRecordFalsePositives   int64            `json:"candidate_record_false_positives"`
	CandidateRecordPrecision        float64          `json:"candidate_record_precision"`
	FlaggedTransactionCount         int64            `json:"flagged_transaction_count"`
	FlaggedLabeledTransactionCount  int64            `json:"flagged_labeled_transaction_count"`
	TransactionPrecision            float64          `json:"transaction_precision"`
	TransactionRecall               float64          `json:"transaction_recall"`
	AUPRC                           *float64         `json:"auprc"`
	ReasonCodeDistribution          map[string]int64 `json:"reason_code_distribution"`
	EscapedLabeledTransactionCount  int64            `json:"escaped_labeled_transaction_count"`
	EscapedLabeledAmount            float64          `json:"escaped_labeled_amount,omitempty"`
	AccountsWithLabeledTransactions int64            `json:"accounts_with_labeled_transactions"`
	AccountsFlagged                 int64            `json:"accounts_flagged"`
	TimeToFlagCount                 int64            `json:"time_to_flag_count"`
	TimeToFlagMedianSeconds         *float64         `json:"time_to_flag_median_seconds"`
	TimeToFlagP90Seconds            *float64         `json:"time_to_flag_p90_seconds"`
	AvailabilityDelayCount          int64            `json:"availability_delay_count"`
	AvailabilityDelayMedianSeconds  *float64         `json:"availability_delay_median_seconds"`
	AvailabilityDelayP90Seconds     *float64         `json:"availability_delay_p90_seconds"`
	AvailabilityDelayMaximumSeconds int64            `json:"availability_delay_maximum_seconds"`
	RuntimeSeconds                  float64          `json:"runtime_seconds"`
	ThroughputRowsPerSecond         float64          `json:"throughput_rows_per_second"`
}

type Metrics struct {
	GeneratedUTC                       string      `json:"generated_utc"`
	MappingPath                        string      `json:"mapping_path"`
	MappingSHA256                      string      `json:"mapping_sha256"`
	RowsProcessed                      int64       `json:"rows_processed"`
	TimestampGroups                    int64       `json:"timestamp_groups"`
	GraphWindowSeconds                 int64       `json:"graph_window_seconds"`
	BatchDurationSeconds               int64       `json:"batch_duration_seconds"`
	WeekDurationSeconds                int64       `json:"week_duration_seconds"`
	BatchBoundaryRule                  string      `json:"batch_boundary_rule"`
	FinalPartialWeekRule               string      `json:"final_partial_week_rule"`
	SameTimestampPolicy                string      `json:"same_timestamp_policy"`
	TimeToFlagRule                     string      `json:"time_to_flag_rule"`
	StreamingFlagsPath                 string      `json:"streaming_flags_path"`
	DailyBatchFlagsPath                string      `json:"daily_batch_flags_path"`
	WeeklyBatchFlagsPath               string      `json:"weekly_batch_flags_path"`
	Streaming                          ModeMetrics `json:"streaming"`
	DailyBatch                         ModeMetrics `json:"daily_batch"`
	WeeklyBatch                        ModeMetrics `json:"weekly_batch"`
	UnderlyingDetectorResultsIdentical bool        `json:"underlying_detector_results_identical"`
	AUPRCStatement                     string      `json:"auprc_statement"`
	RuntimeStatement                   string      `json:"runtime_statement"`
}

type Config struct {
	MappingPath          string
	RawInputPath         string
	StreamingFlagsPath   string
	DailyBatchFlagsPath  string
	WeeklyBatchFlagsPath string
	GraphWindowSeconds   int64
	MaxAccounts          int
	Probe                func(Probe)
	Choose               func(Probe) bool
	Latency              func(uint64)
	PolicyName           string
}

type txGroup struct {
	rows      []eventtime.Transaction
	timestamp int64
}

type pendingFlag struct {
	availability int64
	detection    int64
	account      uint32
}

type flagTiming struct {
	detection    int64
	availability int64
}
type pendingFlags []pendingFlag

func (p pendingFlags) Len() int           { return len(p) }
func (p pendingFlags) Less(i, j int) bool { return p[i].availability < p[j].availability }
func (p pendingFlags) Swap(i, j int)      { p[i], p[j] = p[j], p[i] }
func (p *pendingFlags) Push(v any)        { *p = append(*p, v.(pendingFlag)) }
func (p *pendingFlags) Pop() any          { old := *p; n := len(old); v := old[n-1]; *p = old[:n-1]; return v }

type modeState struct {
	graph                    *graph.SlidingGraph
	flags                    []Flag
	active                   map[uint32]int64
	pending                  pendingFlags
	flagTimings              map[uint32][]flagTiming
	flaggedAccounts          map[uint32]struct{}
	flaggedTransactions      map[int64]struct{}
	truePositiveRecords      int64
	falsePositiveRecords     int64
	reasonCounts             map[string]int64
	escapedCount             int64
	escapedAmount            float64
	availabilityDelays       []int64
	availabilityDelayMaximum int64
	start                    time.Time
}

func newModeState(maxAccounts int, window int64) *modeState {
	state := &modeState{graph: graph.NewSlidingGraph(maxAccounts, window), active: make(map[uint32]int64), flagTimings: make(map[uint32][]flagTiming), flaggedAccounts: make(map[uint32]struct{}), flaggedTransactions: make(map[int64]struct{}), reasonCounts: make(map[string]int64), start: time.Now()}
	heap.Init(&state.pending)
	return state
}

func (s *modeState) promote(timestamp int64) {
	for s.pending.Len() > 0 && s.pending[0].availability < timestamp {
		item := heap.Pop(&s.pending).(pendingFlag)
		if current, ok := s.active[item.account]; !ok || item.availability < current {
			s.active[item.account] = item.availability
		}
	}
}

func (s *modeState) endpointWasFlaggedBefore(tx eventtime.Transaction) bool {
	from, fromOK := s.active[tx.FromID]
	to, toOK := s.active[tx.ToID]
	return (fromOK && from < tx.Timestamp) || (toOK && to < tx.Timestamp)
}

func (s *modeState) recordFlag(flag Flag) {
	s.flags = append(s.flags, flag)
	s.flaggedAccounts[flag.Account] = struct{}{}
	s.flagTimings[flag.Account] = append(s.flagTimings[flag.Account], flagTiming{detection: flag.DetectionTimestamp, availability: flag.FlagAvailabilityTimestamp})
	s.availabilityDelays = append(s.availabilityDelays, flag.FlagAvailabilityTimestamp-flag.DetectionTimestamp)
	if delay := flag.FlagAvailabilityTimestamp - flag.DetectionTimestamp; delay > s.availabilityDelayMaximum {
		s.availabilityDelayMaximum = delay
	}
	heap.Push(&s.pending, pendingFlag{availability: flag.FlagAvailabilityTimestamp, detection: flag.DetectionTimestamp, account: flag.Account})
	if _, exists := s.flaggedTransactions[flag.SourceRowPosition]; !exists {
		s.flaggedTransactions[flag.SourceRowPosition] = struct{}{}
	}
	s.candidateRecordCount(flag)
}

func (s *modeState) candidateRecordCount(flag Flag) {
	if flag.HistoricalLabel == 1 {
		s.truePositiveRecords++
	} else {
		s.falsePositiveRecords++
	}
	for _, reason := range flag.ReasonCodes {
		s.reasonCounts[reason]++
	}
}

func (s *modeState) metrics(totalLabeledTransactions int64, labeledAccounts map[uint32]int64) ModeMetrics {
	elapsed := time.Since(s.start).Seconds()
	flagged := int64(len(s.flaggedTransactions))
	flaggedLabeled := int64(0)
	for source := range s.flaggedTransactions {
		_ = source
	}
	// The caller supplies the labelled source positions through transaction
	// processing; this field is populated by the simulator after replay.
	_ = flaggedLabeled
	precision := 0.0
	if s.truePositiveRecords+s.falsePositiveRecords > 0 {
		precision = float64(s.truePositiveRecords) / float64(s.truePositiveRecords+s.falsePositiveRecords)
	}
	values := make([]int64, 0, len(labeledAccounts))
	for account, firstLabel := range labeledAccounts {
		for _, timing := range s.flagTimings[account] {
			if timing.detection >= firstLabel {
				values = append(values, timing.availability-firstLabel)
				break
			}
		}
	}
	metric := ModeMetrics{CandidateCount: int64(len(s.flags)), CandidateRecordTruePositives: s.truePositiveRecords, CandidateRecordFalsePositives: s.falsePositiveRecords, CandidateRecordPrecision: precision, FlaggedTransactionCount: flagged, FlaggedLabeledTransactionCount: flaggedLabeled, TransactionPrecision: precision, TransactionRecall: 0, AUPRC: nil, ReasonCodeDistribution: cloneCounts(s.reasonCounts), EscapedLabeledTransactionCount: s.escapedCount, EscapedLabeledAmount: s.escapedAmount, AccountsWithLabeledTransactions: int64(len(labeledAccounts)), AccountsFlagged: int64(len(s.flaggedAccounts)), TimeToFlagCount: int64(len(values)), RuntimeSeconds: elapsed, ThroughputRowsPerSecond: 0}
	if len(values) > 0 {
		metric.TimeToFlagMedianSeconds = floatPtr(float64(percentileInt64(values, .5)))
		metric.TimeToFlagP90Seconds = floatPtr(float64(percentileInt64(values, .9)))
	}
	if len(s.availabilityDelays) > 0 {
		metric.AvailabilityDelayCount = int64(len(s.availabilityDelays))
		metric.AvailabilityDelayMedianSeconds = floatPtr(float64(percentileInt64(s.availabilityDelays, .5)))
		metric.AvailabilityDelayP90Seconds = floatPtr(float64(percentileInt64(s.availabilityDelays, .9)))
		metric.AvailabilityDelayMaximumSeconds = s.availabilityDelayMaximum
	}
	if totalLabeledTransactions > 0 {
		metric.TransactionRecall = float64(flaggedLabeled) / float64(totalLabeledTransactions)
	}
	return metric
}

func cloneCounts(in map[string]int64) map[string]int64 {
	out := make(map[string]int64, len(in))
	for k, v := range in {
		out[k] = v
	}
	return out
}
func floatPtr(v float64) *float64 { return &v }
func percentileInt64(values []int64, q float64) int64 {
	sorted := append([]int64(nil), values...)
	sort.Slice(sorted, func(i, j int) bool { return sorted[i] < sorted[j] })
	if len(sorted) == 1 {
		return sorted[0]
	}
	index := int(math.Ceil(q*float64(len(sorted))) - 1)
	if index < 0 {
		index = 0
	}
	if index >= len(sorted) {
		index = len(sorted) - 1
	}
	return sorted[index]
}

func normalizedReasons(values ...string) []string {
	set := map[string]struct{}{}
	for _, value := range values {
		for _, part := range strings.Split(value, ",") {
			if part != "" {
				set[part] = struct{}{}
			}
		}
	}
	out := make([]string, 0, len(set))
	for value := range set {
		out = append(out, value)
	}
	sort.Strings(out)
	return out
}

func detectFlags(g *graph.SlidingGraph, tx eventtime.Transaction) []Flag {
	byAccount := map[uint32][]string{}
	compact := graph.CompactTx{Timestamp: tx.Timestamp, FromID: tx.FromID, ToID: tx.ToID, Amount: tx.Amount}
	if flagged, reasons := detectors.CheckMuleRiskForTransaction(tx.FromID, &g.Nodes[tx.FromID], compact); flagged {
		byAccount[tx.FromID] = append(byAccount[tx.FromID], reasons)
	}
	if tx.ToID != tx.FromID {
		if flagged, reasons := detectors.CheckMuleRiskForTransaction(tx.ToID, &g.Nodes[tx.ToID], compact); flagged {
			byAccount[tx.ToID] = append(byAccount[tx.ToID], reasons)
		}
	}
	temporal := detectors.DetectTemporalPatterns(g, compact)
	if len(temporal) > 0 {
		byAccount[tx.FromID] = append(byAccount[tx.FromID], strings.Join(temporal, ","))
	}
	accounts := make([]uint32, 0, len(byAccount))
	for account := range byAccount {
		accounts = append(accounts, account)
	}
	sort.Slice(accounts, func(i, j int) bool { return accounts[i] < accounts[j] })
	result := make([]Flag, 0, len(accounts))
	for _, account := range accounts {
		result = append(result, Flag{SourceRowPosition: tx.SourceRowPosition, EventTimestamp: tx.Timestamp, DetectionTimestamp: tx.Timestamp, Account: account, FromID: tx.FromID, ToID: tx.ToID, Amount: tx.Amount, ReasonCodes: normalizedReasons(byAccount[account]...), HistoricalLabel: tx.Label})
	}
	return result
}

func sameFlagResults(left, right []Flag) bool {
	if len(left) != len(right) {
		return false
	}
	for i := range left {
		if left[i].Account != right[i].Account || left[i].SourceRowPosition != right[i].SourceRowPosition || !slicesEqual(left[i].ReasonCodes, right[i].ReasonCodes) {
			return false
		}
	}
	return true
}
func slicesEqual(a, b []string) bool {
	if len(a) != len(b) {
		return false
	}
	for i := range a {
		if a[i] != b[i] {
			return false
		}
	}
	return true
}

func processGroup(group []eventtime.Transaction, streaming, daily, weekly *modeState, labels map[uint32]int64, totalLabeled *int64, totalLabeledAmount *float64, flaggedLabeled map[string]map[int64]struct{}, timestampGroups *int64) ([]Flag, []Flag, []Flag, error) {
	if len(group) == 0 {
		return nil, nil, nil, nil
	}
	ts := group[0].Timestamp
	streaming.graph.AdvanceTime(ts)
	daily.graph.AdvanceTime(ts)
	weekly.graph.AdvanceTime(ts)
	streaming.promote(ts)
	daily.promote(ts)
	weekly.promote(ts)
	*timestampGroups++
	streamingFlags := make([]Flag, 0)
	dailyFlags := make([]Flag, 0)
	weeklyFlags := make([]Flag, 0)
	for _, tx := range group {
		if tx.Label == 1 {
			*totalLabeled++
			*totalLabeledAmount += tx.Amount
			for _, a := range []uint32{tx.FromID, tx.ToID} {
				if _, ok := labels[a]; !ok {
					labels[a] = tx.Timestamp
				}
			}
		}
	}
	for _, tx := range group {
		left := detectFlags(streaming.graph, tx)
		right := detectFlags(daily.graph, tx)
		third := detectFlags(weekly.graph, tx)
		if !sameFlagResults(left, right) || !sameFlagResults(left, third) {
			return nil, nil, nil, fmt.Errorf("detector result mismatch at source row %d", tx.SourceRowPosition)
		}
		for _, flag := range left {
			flag.FlagAvailabilityTimestamp = tx.Timestamp
			streamingFlags = append(streamingFlags, flag)
			streaming.recordFlag(flag)
			if tx.Label == 1 {
				flaggedLabeled["streaming"][tx.SourceRowPosition] = struct{}{}
			}
			dailyFlag := flag
			dailyFlag.FlagAvailabilityTimestamp = batchClose(tx.Timestamp)
			dailyFlags = append(dailyFlags, dailyFlag)
			daily.recordFlag(dailyFlag)
			if tx.Label == 1 {
				flaggedLabeled["daily_batch"][tx.SourceRowPosition] = struct{}{}
			}
			weeklyFlag := flag
			weeklyFlag.FlagAvailabilityTimestamp = weeklyBatchClose(tx.Timestamp)
			weeklyFlags = append(weeklyFlags, weeklyFlag)
			weekly.recordFlag(weeklyFlag)
			if tx.Label == 1 {
				flaggedLabeled["weekly_batch"][tx.SourceRowPosition] = struct{}{}
			}
		}
	}
	for _, tx := range group {
		if tx.Label == 1 {
			if !streaming.endpointWasFlaggedBefore(tx) {
				streaming.escapedCount++
				streaming.escapedAmount += tx.Amount
			}
			if !daily.endpointWasFlaggedBefore(tx) {
				daily.escapedCount++
				daily.escapedAmount += tx.Amount
			}
			if !weekly.endpointWasFlaggedBefore(tx) {
				weekly.escapedCount++
				weekly.escapedAmount += tx.Amount
			}
		}
	}
	for _, tx := range group {
		compact := graph.CompactTx{Timestamp: tx.Timestamp, FromID: tx.FromID, ToID: tx.ToID, Amount: tx.Amount}
		streaming.graph.Ingest(compact)
		daily.graph.Ingest(compact)
		weekly.graph.Ingest(compact)
	}
	return streamingFlags, dailyFlags, weeklyFlags, nil
}

func batchClose(timestamp int64) int64 {
	t := time.Unix(timestamp, 0).UTC()
	return time.Date(t.Year(), t.Month(), t.Day()+1, 0, 0, 0, 0, time.UTC).Unix()
}
func tBatch() int64 { return BatchDurationSeconds }

// weeklyBatchClose returns the exclusive end of the fixed UTC calendar week
// containing timestamp. Weeks start on Monday at 00:00 UTC. The calendar
// calculation intentionally uses time.Date rather than Unix division so the
// policy remains correct for timestamps before the Unix epoch as well.
func weeklyBatchClose(timestamp int64) int64 {
	t := time.Unix(timestamp, 0).UTC()
	daysFromMonday := (int(t.Weekday()) + 6) % 7
	weekStart := time.Date(t.Year(), t.Month(), t.Day()-daysFromMonday, 0, 0, 0, 0, time.UTC)
	return weekStart.Add(7 * 24 * time.Hour).Unix()
}

// WeeklyBatchClose exposes the weekly availability policy for callers and
// focused tests without exposing the replay implementation.
func WeeklyBatchClose(timestamp int64) int64 { return weeklyBatchClose(timestamp) }

func Run(config Config) (Metrics, error) {
	if config.MappingPath == "" || config.StreamingFlagsPath == "" || config.DailyBatchFlagsPath == "" {
		return Metrics{}, errors.New("mapping and streaming/daily output paths are required")
	}
	if config.WeeklyBatchFlagsPath == "" {
		config.WeeklyBatchFlagsPath = filepath.Join(filepath.Dir(config.DailyBatchFlagsPath), "weekly_batch_flags.csv")
	}
	return run(config, true, true, true)
}

// RunWeekly replays all three modes while writing only the weekly flags. It is
// used to add weekly artifacts beside an existing M6 run without reopening or
// overwriting the prior streaming and daily outputs.
func RunWeekly(config Config) (Metrics, error) {
	if config.MappingPath == "" || config.WeeklyBatchFlagsPath == "" {
		return Metrics{}, errors.New("mapping and weekly output path are required")
	}
	return run(config, false, false, true)
}

func run(config Config, writeStreaming, writeDaily, writeWeekly bool) (Metrics, error) {
	if config.GraphWindowSeconds <= 0 {
		config.GraphWindowSeconds = DefaultGraphWindowSeconds
	}
	if config.MaxAccounts <= 0 {
		config.MaxAccounts = DefaultMaxAccounts
	}
	mapping, err := os.Open(config.MappingPath)
	if err != nil {
		return Metrics{}, err
	}
	defer mapping.Close()
	reader := csv.NewReader(bufio.NewReaderSize(mapping, 4*1024*1024))
	header, err := reader.Read()
	if err != nil {
		return Metrics{}, err
	}
	if !slicesEqual(header, MappingHeader) {
		return Metrics{}, fmt.Errorf("unexpected mapping header: %v", header)
	}
	var streamFile, dailyFile, weeklyFile *os.File
	var sw, dw, ww *csv.Writer
	openFlags := func(path string, enabled bool) (*os.File, *csv.Writer, error) {
		if !enabled {
			return nil, nil, nil
		}
		file, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0644)
		if err != nil {
			return nil, nil, err
		}
		writer := csv.NewWriter(bufio.NewWriterSize(file, 1024*1024))
		if err := writer.Write(FlagHeader); err != nil {
			_ = file.Close()
			return nil, nil, err
		}
		return file, writer, nil
	}
	streamFile, sw, err = openFlags(config.StreamingFlagsPath, writeStreaming)
	if err != nil {
		return Metrics{}, err
	}
	dailyFile, dw, err = openFlags(config.DailyBatchFlagsPath, writeDaily)
	if err != nil {
		if streamFile != nil {
			_ = streamFile.Close()
		}
		return Metrics{}, err
	}
	weeklyFile, ww, err = openFlags(config.WeeklyBatchFlagsPath, writeWeekly)
	if err != nil {
		if streamFile != nil {
			_ = streamFile.Close()
		}
		if dailyFile != nil {
			_ = dailyFile.Close()
		}
		return Metrics{}, err
	}
	if streamFile != nil {
		defer streamFile.Close()
	}
	if dailyFile != nil {
		defer dailyFile.Close()
	}
	if weeklyFile != nil {
		defer weeklyFile.Close()
	}
	streaming := newModeState(config.MaxAccounts, config.GraphWindowSeconds)
	daily := newModeState(config.MaxAccounts, config.GraphWindowSeconds)
	weekly := newModeState(config.MaxAccounts, config.GraphWindowSeconds)
	labels := map[uint32]int64{}
	flagged := map[string]map[int64]struct{}{"streaming": {}, "daily_batch": {}, "weekly_batch": {}}
	var group []eventtime.Transaction
	var rows int64
	var totalLabeled int64
	totalAmount := float64(0)
	var groups int64
	var previous eventtime.Transaction
	havePrevious := false
	flush := func() error {
		streamFlags, dailyFlags, weeklyFlags, err := processGroup(group, streaming, daily, weekly, labels, &totalLabeled, &totalAmount, flagged, &groups)
		if err != nil {
			return err
		}
		if sw != nil {
			for _, flag := range streamFlags {
				if err := sw.Write(flagRecord(flag)); err != nil {
					return err
				}
			}
		}
		if dw != nil {
			for _, flag := range dailyFlags {
				if err := dw.Write(flagRecord(flag)); err != nil {
					return err
				}
			}
		}
		if ww != nil {
			for _, flag := range weeklyFlags {
				if err := ww.Write(flagRecord(flag)); err != nil {
					return err
				}
			}
		}
		group = group[:0]
		return nil
	}
	for {
		row, e := reader.Read()
		if e == io.EOF {
			break
		}
		if e != nil {
			return Metrics{}, e
		}
		tx, e := parseMapping(row)
		if e != nil {
			return Metrics{}, e
		}
		if havePrevious && (tx.Timestamp < previous.Timestamp || (tx.Timestamp == previous.Timestamp && tx.SourceRowPosition < previous.SourceRowPosition)) {
			return Metrics{}, fmt.Errorf("mapping not sorted at source row %d", tx.SourceRowPosition)
		}
		if len(group) > 0 && tx.Timestamp != group[0].Timestamp {
			if err := flush(); err != nil {
				return Metrics{}, err
			}
		}
		group = append(group, tx)
		previous = tx
		havePrevious = true
		rows++
	}
	if err := flush(); err != nil {
		return Metrics{}, err
	}
	if sw != nil {
		sw.Flush()
		if err := sw.Error(); err != nil {
			return Metrics{}, err
		}
	}
	if dw != nil {
		dw.Flush()
		if err := dw.Error(); err != nil {
			return Metrics{}, err
		}
	}
	if ww != nil {
		ww.Flush()
		if err := ww.Error(); err != nil {
			return Metrics{}, err
		}
	}
	if streamFile != nil {
		if err := streamFile.Sync(); err != nil {
			return Metrics{}, err
		}
	}
	if dailyFile != nil {
		if err := dailyFile.Sync(); err != nil {
			return Metrics{}, err
		}
	}
	if weeklyFile != nil {
		if err := weeklyFile.Sync(); err != nil {
			return Metrics{}, err
		}
	}
	streamMetric := streaming.metrics(totalLabeled, labels)
	dailyMetric := daily.metrics(totalLabeled, labels)
	weeklyMetric := weekly.metrics(totalLabeled, labels)
	streamMetric.FlaggedLabeledTransactionCount = int64(len(flagged["streaming"]))
	dailyMetric.FlaggedLabeledTransactionCount = int64(len(flagged["daily_batch"]))
	weeklyMetric.FlaggedLabeledTransactionCount = int64(len(flagged["weekly_batch"]))
	streamMetric.TransactionPrecision = ratio(float64(streamMetric.FlaggedLabeledTransactionCount), float64(streamMetric.FlaggedTransactionCount))
	dailyMetric.TransactionPrecision = ratio(float64(dailyMetric.FlaggedLabeledTransactionCount), float64(dailyMetric.FlaggedTransactionCount))
	weeklyMetric.TransactionPrecision = ratio(float64(weeklyMetric.FlaggedLabeledTransactionCount), float64(weeklyMetric.FlaggedTransactionCount))
	streamMetric.TransactionRecall = ratio(float64(streamMetric.FlaggedLabeledTransactionCount), float64(totalLabeled))
	dailyMetric.TransactionRecall = ratio(float64(dailyMetric.FlaggedLabeledTransactionCount), float64(totalLabeled))
	weeklyMetric.TransactionRecall = ratio(float64(weeklyMetric.FlaggedLabeledTransactionCount), float64(totalLabeled))
	if rows > 0 {
		streamMetric.ThroughputRowsPerSecond = float64(rows) / streamMetric.RuntimeSeconds
		dailyMetric.ThroughputRowsPerSecond = float64(rows) / dailyMetric.RuntimeSeconds
		weeklyMetric.ThroughputRowsPerSecond = float64(rows) / weeklyMetric.RuntimeSeconds
	}
	metrics := Metrics{GeneratedUTC: time.Now().UTC().Format(time.RFC3339), MappingPath: config.MappingPath, RowsProcessed: rows, TimestampGroups: groups, GraphWindowSeconds: config.GraphWindowSeconds, BatchDurationSeconds: BatchDurationSeconds, BatchBoundaryRule: "daily: fixed UTC event-time intervals [floor(timestamp/86400)*86400, (floor(timestamp/86400)+1)*86400); weekly: fixed UTC calendar weeks Monday 00:00 through the next Monday 00:00; candidate availability is the exclusive upper boundary", SameTimestampPolicy: "derive and detect every row from graph state before the timestamp group; apply the complete group only after all detections", StreamingFlagsPath: config.StreamingFlagsPath, DailyBatchFlagsPath: config.DailyBatchFlagsPath, WeeklyBatchFlagsPath: config.WeeklyBatchFlagsPath, Streaming: streamMetric, DailyBatch: dailyMetric, WeeklyBatch: weeklyMetric, UnderlyingDetectorResultsIdentical: true, AUPRCStatement: "AUPRC is not applicable: M6 candidates are deterministic binary rule flags and have no calibrated score; ML models are excluded from this comparison.", RuntimeStatement: "All three modes used independent graph states in one shared deterministic replay; runtime measures the complete replay/output pass and is not the primary detection-latency comparison."}
	metrics.WeekDurationSeconds = WeekDurationSeconds
	metrics.FinalPartialWeekRule = "If the ordered dataset ends during a UTC week, emit that week's candidates with availability at the following Monday 00:00 UTC boundary; do not close the week at the dataset end."
	metrics.TimeToFlagRule = "For each account, use the first labelled laundering timestamp; credit only the first flag with detection_timestamp >= that timestamp, and measure flag availability_timestamp minus that labelled timestamp."
	metrics.MappingSHA256, err = sha256File(config.MappingPath)
	if err != nil {
		return Metrics{}, err
	}
	return metrics, nil
}

func ratio(a, b float64) float64 {
	if b == 0 {
		return 0
	}
	return a / b
}
func flagRecord(flag Flag) []string {
	return []string{strconv.FormatInt(flag.SourceRowPosition, 10), strconv.FormatInt(flag.EventTimestamp, 10), strconv.FormatInt(flag.DetectionTimestamp, 10), strconv.FormatInt(flag.FlagAvailabilityTimestamp, 10), strconv.FormatUint(uint64(flag.Account), 10), strconv.FormatUint(uint64(flag.FromID), 10), strconv.FormatUint(uint64(flag.ToID), 10), strconv.FormatFloat(flag.Amount, 'f', -1, 64), strings.Join(flag.ReasonCodes, ","), strconv.FormatInt(int64(flag.HistoricalLabel), 10)}
}

func parseMapping(row []string) (eventtime.Transaction, error) {
	if len(row) != len(MappingHeader) {
		return eventtime.Transaction{}, fmt.Errorf("mapping row has %d columns", len(row))
	}
	parseI := func(s string) (int64, error) { return strconv.ParseInt(s, 10, 64) }
	source, e := parseI(row[1])
	if e != nil {
		return eventtime.Transaction{}, e
	}
	ts, e := parseI(row[2])
	if e != nil {
		return eventtime.Transaction{}, e
	}
	from, e := strconv.ParseUint(row[3], 10, 32)
	if e != nil {
		return eventtime.Transaction{}, e
	}
	to, e := strconv.ParseUint(row[4], 10, 32)
	if e != nil {
		return eventtime.Transaction{}, e
	}
	amount, e := strconv.ParseFloat(row[5], 64)
	if e != nil || math.IsNaN(amount) || math.IsInf(amount, 0) {
		return eventtime.Transaction{}, fmt.Errorf("invalid amount")
	}
	label, e := strconv.ParseInt(row[6], 10, 8)
	if e != nil || label < 0 || label > 1 {
		return eventtime.Transaction{}, fmt.Errorf("invalid label")
	}
	return eventtime.Transaction{Timestamp: ts, FromID: uint32(from), ToID: uint32(to), Amount: amount, Label: int8(label), SourceRowPosition: source}, nil
}

func WriteMetrics(path string, metrics Metrics) error {
	data, err := json.MarshalIndent(metrics, "", "  ")
	if err != nil {
		return err
	}
	data = append(data, '\n')
	file, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0644)
	if err != nil {
		return err
	}
	defer file.Close()
	_, err = file.Write(data)
	return err
}

func sha256File(path string) (string, error) {
	file, err := os.Open(path)
	if err != nil {
		return "", err
	}
	defer file.Close()
	digest := sha256.New()
	if _, err := io.Copy(digest, file); err != nil {
		return "", err
	}
	return hex.EncodeToString(digest.Sum(nil)), nil
}
