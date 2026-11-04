package main

import (
	"bufio"
	"crypto/sha256"
	"encoding/csv"
	"encoding/hex"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"

	"upishield/internal/detectors"
	"upishield/internal/graph"
)

const (
	defaultWindowSeconds          int64 = 7 * 24 * 60 * 60
	legitimateTemporalSampleEvery int64 = 1000
)

var allowOverwrite bool

type tx struct {
	position, source, timestamp int64
	from, to                    uint32
	amount                      float64
	label                       int8
}
type history struct {
	txCount, inboundCount, outboundCount int64
	inboundAmount                        float64
	lastTimestamp                        int64
	firstTimestamp                       int64
	inPeers, outPeers                    map[uint32]struct{}
}

type coverageRow struct {
	AccountID                              uint32  `json:"account_id"`
	EventPosition                          int64   `json:"event_time_position"`
	SourceRow                              int64   `json:"source_row_position"`
	Timestamp                              int64   `json:"timestamp"`
	PriorTransactionCount                  int64   `json:"prior_transaction_count"`
	PriorInboundCount                      int64   `json:"prior_inbound_transaction_count"`
	PriorOutboundCount                     int64   `json:"prior_outbound_transaction_count"`
	PriorDistinctSenders                   int     `json:"prior_distinct_senders"`
	PriorDistinctReceivers                 int     `json:"prior_distinct_receivers"`
	PriorInboundAmount                     float64 `json:"prior_inbound_amount"`
	SecondsSincePreviousTransaction        *int64  `json:"seconds_since_previous_transaction"`
	SecondsSinceFirstObserved              *int64  `json:"seconds_since_first_observed_activity"`
	PriorTransactionCountFromFirstObserved int64   `json:"transactions_between_first_observed_and_first_label"`
	NoPriorActivity                        bool    `json:"no_prior_account_activity"`
	NoPriorInbound                         bool    `json:"no_prior_inbound_activity"`
	FewerThanTwoPriorTransactions          bool    `json:"fewer_than_two_prior_transactions"`
	RuleReasons                            string  `json:"rule_reasons"`
	FanInObservable                        bool    `json:"fan_in_observable"`
	FanOutObservable                       bool    `json:"fan_out_observable"`
	PassThroughObservable                  bool    `json:"pass_through_observable"`
	TemporalReasons                        string  `json:"temporal_reasons"`
	AnyObservableDetectorSignal            bool    `json:"any_observable_detector_signal"`
	NoObservableDetectorSignal             bool    `json:"no_observable_detector_signal"`
}

type aggregate struct {
	Count           int64 `json:"count"`
	NoPriorActivity int64 `json:"no_prior_account_activity"`
	NoPriorInbound  int64 `json:"no_prior_inbound_activity"`
	FewerThanTwo    int64 `json:"fewer_than_two_prior_transactions"`
	NoRuleSignal    int64 `json:"no_rule_signal"`
	RuleSignal      int64 `json:"rule_signal"`
}
type auditReport struct {
	ReadOnly                  bool                          `json:"read_only"`
	AccountAttribution        string                        `json:"account_attribution"`
	SourceRows                int64                         `json:"source_rows"`
	OrderedRows               int64                         `json:"ordered_rows"`
	LabelledTransactions      int64                         `json:"labelled_transactions"`
	LabelledAccounts          int64                         `json:"labelled_sender_accounts"`
	FirstLabelledCoverageRows int                           `json:"first_labelled_coverage_rows"`
	FirstLabelledSummary      map[string]int64              `json:"first_labelled_summary"`
	FirstLabelledRates        map[string]float64            `json:"first_labelled_rates"`
	Legitimate                aggregate                     `json:"legitimate_sender_transactions"`
	LegitimateRates           map[string]float64            `json:"legitimate_rates"`
	FirstActivityDistribution map[string]map[string]float64 `json:"first_activity_to_first_label_distribution"`
	TemporalLegitimateSample  map[string]any                `json:"legitimate_temporal_sample"`
	DetectorConfiguration     map[string]any                `json:"detector_configuration"`
	Hashes                    map[string]string             `json:"artifact_hashes"`
	Ordering                  string                        `json:"ordering"`
	SameTimestampPolicy       string                        `json:"same_timestamp_policy"`
	PatternAnalysis           map[string]any                `json:"pattern_analysis"`
	Interpretation            map[string]any                `json:"interpretation"`
}

func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, "observabilityaudit:", err)
		os.Exit(1)
	}
}

func hashFile(path string) (string, error) {
	f, e := os.Open(path)
	if e != nil {
		return "", e
	}
	defer f.Close()
	h := sha256.New()
	if _, e = io.Copy(h, f); e != nil {
		return "", e
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}
func exclusive(path string) (*os.File, error) {
	if e := os.MkdirAll(filepath.Dir(path), 0o755); e != nil {
		return nil, e
	}
	flags := os.O_CREATE | os.O_WRONLY
	if allowOverwrite {
		flags |= os.O_TRUNC
	} else {
		flags |= os.O_EXCL
	}
	return os.OpenFile(path, flags, 0o644)
}
func parse(row []string) (tx, error) {
	if len(row) != 7 {
		return tx{}, fmt.Errorf("want 7 columns, got %d", len(row))
	}
	p, e := strconv.ParseInt(row[0], 10, 64)
	if e != nil {
		return tx{}, e
	}
	s, e := strconv.ParseInt(row[1], 10, 64)
	if e != nil {
		return tx{}, e
	}
	ts, e := strconv.ParseInt(row[2], 10, 64)
	if e != nil {
		return tx{}, e
	}
	f, e := strconv.ParseUint(row[3], 10, 32)
	if e != nil {
		return tx{}, e
	}
	to, e := strconv.ParseUint(row[4], 10, 32)
	if e != nil {
		return tx{}, e
	}
	a, e := strconv.ParseFloat(row[5], 64)
	if e != nil {
		return tx{}, e
	}
	l, e := strconv.ParseInt(row[6], 10, 8)
	if e != nil {
		return tx{}, e
	}
	return tx{p, s, ts, uint32(f), uint32(to), a, int8(l)}, nil
}

func getHistory(all []*history, id uint32) *history {
	h := all[id]
	if h == nil {
		h = &history{inPeers: map[uint32]struct{}{}, outPeers: map[uint32]struct{}{}}
		all[id] = h
	}
	return h
}
func apply(all []*history, t tx) {
	h := getHistory(all, t.from)
	h.txCount++
	h.outboundCount++
	h.outPeers[t.to] = struct{}{}
	if h.firstTimestamp == 0 || t.timestamp < h.firstTimestamp {
		h.firstTimestamp = t.timestamp
	}
	h.lastTimestamp = t.timestamp
	if t.to != t.from {
		r := getHistory(all, t.to)
		r.txCount++
		r.inboundCount++
		r.inboundAmount += t.amount
		r.inPeers[t.from] = struct{}{}
		if r.firstTimestamp == 0 || t.timestamp < r.firstTimestamp {
			r.firstTimestamp = t.timestamp
		}
		r.lastTimestamp = t.timestamp
	}
}

func reasonFlags(reasons string) (bool, bool, bool) {
	var fi, fo, pt bool
	for _, r := range strings.Split(reasons, ",") {
		if strings.HasPrefix(r, "FANIN_") {
			fi = true
		}
		if strings.HasPrefix(r, "FANOUT_") {
			fo = true
		}
		if strings.HasPrefix(r, "PASSTHRU_") {
			pt = true
		}
	}
	return fi, fo, pt
}
func pct(n, d int64) float64 {
	if d == 0 {
		return 0
	}
	return float64(n) / float64(d)
}
func quantiles(values []float64) map[string]float64 {
	out := map[string]float64{}
	if len(values) == 0 {
		return out
	}
	sorted := append([]float64(nil), values...)
	sort.Float64s(sorted)
	out["count"] = float64(len(sorted))
	for _, q := range []float64{0, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99, 1} {
		idx := int(float64(len(sorted)-1) * q)
		out[strconv.FormatFloat(q*100, 'f', 0, 64)] = sorted[idx]
	}
	return out
}

func run() error {
	input := flag.String("mapping", "event_time/ordered_transactions.csv", "ordered event-time transaction mapping")
	features := flag.String("features", "event_time/ml_features.csv", "aligned event-time features")
	outDir := flag.String("out-dir", "event_time/observability_audit", "new audit output directory")
	maxAccounts := flag.Int("max-accounts", 520000, "account capacity")
	flag.BoolVar(&allowOverwrite, "overwrite-audit-output", false, "allow replacing only this audit's previously generated outputs")
	flag.Parse()
	if !allowOverwrite {
		if _, e := os.Stat(filepath.Join(*outDir, "report.json")); e == nil {
			return fmt.Errorf("audit outputs already exist; choose a new output directory")
		}
	}
	mh, e := hashFile(*input)
	if e != nil {
		return e
	}
	fh, e := hashFile(*features)
	if e != nil {
		return e
	}
	sourceHash, _ := hashFile("HI-Small_Clean.csv")
	mf, e := os.Open(*input)
	if e != nil {
		return e
	}
	defer mf.Close()
	ff, e := os.Open(*features)
	if e != nil {
		return e
	}
	defer ff.Close()
	mr, fr := csv.NewReader(bufio.NewReaderSize(mf, 4*1024*1024)), csv.NewReader(bufio.NewReaderSize(ff, 4*1024*1024))
	mapHeader, e := mr.Read()
	if e != nil || strings.Join(mapHeader, ",") != "EventTimePosition,SourceRowPosition,Timestamp,FromID,ToID,Amount,Is_Laundering" {
		return fmt.Errorf("unexpected mapping header")
	}
	featureHeader, e := fr.Read()
	if e != nil || len(featureHeader) < 14 {
		return fmt.Errorf("unexpected feature header")
	}
	all := make([]*history, *maxAccounts)
	graphState := graph.NewSlidingGraph(*maxAccounts, defaultWindowSeconds)
	coverage := []coverageRow{}
	firstAccounts := map[uint32]bool{}
	var labelled, sourceRows, legitTemporalSample int64
	legit := aggregate{}
	gapValues, countValues := []float64{}, []float64{}
	firstSummary := map[string]int64{"no_prior_account_activity": 0, "no_prior_inbound_activity": 0, "fewer_than_two_prior_transactions": 0, "no_observable_detector_signal": 0, "rule_signal": 0, "fan_in_signal": 0, "fan_out_signal": 0, "pass_through_signal": 0, "temporal_signal": 0}
	legitimateNoSignalRule := int64(0)
	var pending []tx
	var pendingFeatures [][]string
	processGroup := func() error {
		if len(pending) == 0 {
			return nil
		}
		for i, t := range pending {
			frow := pendingFeatures[i]
			if len(frow) < 14 {
				return fmt.Errorf("feature row too short at %d", t.position)
			}
			node := &graphState.Nodes[t.from]
			compact := graph.CompactTx{Timestamp: t.timestamp, FromID: t.from, ToID: t.to, Amount: t.amount}
			rule, ruleReasons := detectors.CheckMuleRiskForTransaction(t.from, node, compact)
			temporal := []string{}
			if t.label == 1 {
				temporal, _ = detectors.DetectTemporalPatternsWithStats(graphState, compact)
			}
			fi, fo, pt := reasonFlags(ruleReasons)
			any := rule || len(temporal) > 0
			h := getHistory(all, t.from)
			priorGap := (*int64)(nil)
			if h.lastTimestamp != 0 {
				v := t.timestamp - h.lastTimestamp
				priorGap = &v
			}
			firstGap := (*int64)(nil)
			if h.firstTimestamp != 0 {
				v := t.timestamp - h.firstTimestamp
				firstGap = &v
			}
			if t.label == 1 {
				labelled++
				if !firstAccounts[t.from] {
					firstAccounts[t.from] = true
					c := coverageRow{AccountID: t.from, EventPosition: t.position, SourceRow: t.source, Timestamp: t.timestamp, PriorTransactionCount: h.txCount, PriorInboundCount: h.inboundCount, PriorOutboundCount: h.outboundCount, PriorDistinctSenders: len(h.inPeers), PriorDistinctReceivers: len(h.outPeers), PriorInboundAmount: h.inboundAmount, SecondsSincePreviousTransaction: priorGap, SecondsSinceFirstObserved: firstGap, PriorTransactionCountFromFirstObserved: h.txCount, NoPriorActivity: h.txCount == 0, NoPriorInbound: h.inboundCount == 0, FewerThanTwoPriorTransactions: h.txCount < 2, RuleReasons: ruleReasons, FanInObservable: fi, FanOutObservable: fo, PassThroughObservable: pt, TemporalReasons: strings.Join(temporal, ","), AnyObservableDetectorSignal: any, NoObservableDetectorSignal: !any}
					coverage = append(coverage, c)
					if h.txCount == 0 {
						firstSummary["no_prior_account_activity"]++
					}
					if h.inboundCount == 0 {
						firstSummary["no_prior_inbound_activity"]++
					}
					if h.txCount < 2 {
						firstSummary["fewer_than_two_prior_transactions"]++
					}
					if !any {
						firstSummary["no_observable_detector_signal"]++
					}
					if rule {
						firstSummary["rule_signal"]++
					}
					if fi {
						firstSummary["fan_in_signal"]++
					}
					if fo {
						firstSummary["fan_out_signal"]++
					}
					if pt {
						firstSummary["pass_through_signal"]++
					}
					if len(temporal) > 0 {
						firstSummary["temporal_signal"]++
					}
					if firstGap != nil {
						gapValues = append(gapValues, float64(*firstGap))
					}
					countValues = append(countValues, float64(h.txCount))
				}
			} else {
				legit.Count++
				if h.txCount == 0 {
					legit.NoPriorActivity++
				}
				if h.inboundCount == 0 {
					legit.NoPriorInbound++
				}
				if h.txCount < 2 {
					legit.FewerThanTwo++
				}
				if !rule {
					legit.NoRuleSignal++
					legitimateNoSignalRule++
				} else {
					legit.RuleSignal++
				}
				if legit.Count%legitimateTemporalSampleEvery == 0 {
					legitTemporalSample++
				}
			}
			_ = frow
			_ = fi
			_ = fo
			_ = pt
		}
		for _, t := range pending {
			graphState.Ingest(graph.CompactTx{Timestamp: t.timestamp, FromID: t.from, ToID: t.to, Amount: t.amount})
			apply(all, t)
		}
		pending = nil
		pendingFeatures = nil
		return nil
	}
	for {
		mrow, me := mr.Read()
		frow, fe := fr.Read()
		if me == io.EOF && fe == io.EOF {
			break
		}
		if me != nil || fe != nil {
			return fmt.Errorf("read row %d: mapping=%v features=%v", sourceRows, me, fe)
		}
		t, e := parse(mrow)
		if e != nil {
			return e
		}
		if t.position != sourceRows {
			return fmt.Errorf("non-contiguous position %d at row %d", t.position, sourceRows)
		}
		if frow[0] != mrow[2] || frow[len(frow)-1] != mrow[6] {
			return fmt.Errorf("feature alignment mismatch at %d", sourceRows)
		}
		if len(pending) == 0 || pending[0].timestamp == t.timestamp {
			pending = append(pending, t)
			pendingFeatures = append(pendingFeatures, frow)
		} else {
			if e := processGroup(); e != nil {
				return e
			}
			pending = append(pending, t)
			pendingFeatures = append(pendingFeatures, frow)
		}
		sourceRows++
	}
	if e := processGroup(); e != nil {
		return e
	}
	if sourceRows == 0 {
		return fmt.Errorf("no rows")
	}
	coverageFile, e := exclusive(filepath.Join(*outDir, "account_history_coverage.csv"))
	if e != nil {
		return e
	}
	cw := csv.NewWriter(bufio.NewWriterSize(coverageFile, 256*1024))
	cols := []string{"AccountID", "EventTimePosition", "SourceRowPosition", "Timestamp", "PriorTransactionCount", "PriorInboundTransactionCount", "PriorOutboundTransactionCount", "PriorDistinctSenders", "PriorDistinctReceivers", "PriorInboundAmount", "SecondsSincePreviousTransaction", "SecondsSinceFirstObservedActivity", "TransactionsBetweenFirstObservedAndFirstLabel", "NoPriorActivity", "NoPriorInbound", "FewerThanTwoPriorTransactions", "RuleReasons", "FanInObservable", "FanOutObservable", "PassThroughObservable", "TemporalReasons", "AnyObservableDetectorSignal", "NoObservableDetectorSignal"}
	_ = cw.Write(cols)
	for _, r := range coverage {
		row := []string{fmt.Sprint(r.AccountID), fmt.Sprint(r.EventPosition), fmt.Sprint(r.SourceRow), fmt.Sprint(r.Timestamp), fmt.Sprint(r.PriorTransactionCount), fmt.Sprint(r.PriorInboundCount), fmt.Sprint(r.PriorOutboundCount), fmt.Sprint(r.PriorDistinctSenders), fmt.Sprint(r.PriorDistinctReceivers), strconv.FormatFloat(r.PriorInboundAmount, 'f', 2, 64), "", "", fmt.Sprint(r.PriorTransactionCountFromFirstObserved), strconv.FormatBool(r.NoPriorActivity), strconv.FormatBool(r.NoPriorInbound), strconv.FormatBool(r.FewerThanTwoPriorTransactions), r.RuleReasons, strconv.FormatBool(r.FanInObservable), strconv.FormatBool(r.FanOutObservable), strconv.FormatBool(r.PassThroughObservable), r.TemporalReasons, strconv.FormatBool(r.AnyObservableDetectorSignal), strconv.FormatBool(r.NoObservableDetectorSignal)}
		if r.SecondsSincePreviousTransaction != nil {
			row[10] = fmt.Sprint(*r.SecondsSincePreviousTransaction)
		}
		if r.SecondsSinceFirstObserved != nil {
			row[11] = fmt.Sprint(*r.SecondsSinceFirstObserved)
		}
		_ = cw.Write(row)
	}
	cw.Flush()
	if e := cw.Error(); e != nil {
		return e
	}
	if e := coverageFile.Close(); e != nil {
		return e
	}
	firstRates := map[string]float64{}
	for k, v := range firstSummary {
		firstRates[k] = pct(v, int64(len(coverage)))
	}
	legitRates := map[string]float64{"no_prior_account_activity": pct(legit.NoPriorActivity, legit.Count), "no_prior_inbound_activity": pct(legit.NoPriorInbound, legit.Count), "fewer_than_two_prior_transactions": pct(legit.FewerThanTwo, legit.Count), "no_rule_signal": pct(legit.NoRuleSignal, legit.Count)}
	pattern := map[string]any{"available": false, "reason": "Run ml/evaluate_pattern_recall.py to validate exact pattern transaction joins and compute retrospective detector overlap."}
	if _, statErr := os.Stat("event_time/pattern_evaluation/pattern_recall.json"); statErr == nil {
		pattern = map[string]any{"available": true, "reason": "Exact source-row joins and retrospective final-detector overlap are documented in event_time/pattern_evaluation/pattern_recall.json; recall applies to listed pattern transactions only."}
	}
	report := auditReport{ReadOnly: true, AccountAttribution: "sender (FromID), matching the existing sender graph features and ML score", SourceRows: sourceRows, OrderedRows: sourceRows, LabelledTransactions: labelled, LabelledAccounts: int64(len(coverage)), FirstLabelledCoverageRows: len(coverage), FirstLabelledSummary: firstSummary, FirstLabelledRates: firstRates, Legitimate: legit, LegitimateRates: legitRates, FirstActivityDistribution: map[string]map[string]float64{"seconds_since_first_observed_activity": quantiles(gapValues), "prior_transaction_count": quantiles(countValues)}, TemporalLegitimateSample: map[string]any{"sample_every_n_legitimate_rows": legitimateTemporalSampleEvery, "sampled_rows": legitTemporalSample, "available": false, "reason": "temporal traversal was intentionally limited to labelled rows; legitimate comparison uses exact rule-state signals over all legitimate rows"}, DetectorConfiguration: map[string]any{"graph_window_seconds": defaultWindowSeconds, "fan_in_threshold": detectors.FanInThreshold, "fan_out_threshold": detectors.FanOutThreshold, "pass_through_min_ratio": detectors.PassThruMinRatio, "pass_through_max_ratio": detectors.PassThruMaxRatio, "pass_through_min_volume": detectors.MinVolumeThreshold, "temporal_window_seconds": detectors.TemporalPatternWindowSecs, "max_path_hops": detectors.MaxTemporalPathHops, "branching_cap": detectors.MaxTemporalBranching}, Hashes: map[string]string{"source_transactions": sourceHash, "ordered_mapping": mh, "features": fh}, Ordering: "event_time ordered mapping: Timestamp ascending, then original zero-based SourceRowPosition ascending", SameTimestampPolicy: "derive every row in a timestamp group from graph/history state before the group, then apply all group transactions", PatternAnalysis: pattern, Interpretation: map[string]any{"coverage_limit_definition": "fraction of first labelled sender-account events with prior observable history for a history-dependent detector", "recommendation": "freeze classifier development and present UPIShield as a streaming manual-review prototype until label timing and observability are addressed on a separately reserved evaluation set", "most_events_before_first_label": "must be computed from first_labelled_rates; no mathematical accuracy ceiling is claimed"}}
	b, _ := json.MarshalIndent(report, "", "  ")
	rf, e := exclusive(filepath.Join(*outDir, "report.json"))
	if e != nil {
		return e
	}
	_, e = rf.Write(append(b, '\n'))
	_ = rf.Close()
	if e != nil {
		return e
	}
	md := buildMarkdown(report)
	mfout, e := exclusive(filepath.Join(*outDir, "report.md"))
	if e != nil {
		return e
	}
	_, e = mfout.Write([]byte(md))
	_ = mfout.Close()
	if e != nil {
		return e
	}
	fmt.Printf("audit complete: rows=%d labelled=%d sender_accounts=%d\n", sourceRows, labelled, len(coverage))
	return nil
}

func buildMarkdown(r auditReport) string {
	b := strings.Builder{}
	b.WriteString("# Event-time label-timing and observability audit\n\n")
	b.WriteString("This is a read-only audit. The account is the labelled transaction sender (`FromID`), matching the existing sender graph features and ML score. It uses the existing ordered mapping and aligned event-time features.\n\n")
	b.WriteString(fmt.Sprintf("- Rows: %d; labelled transactions: %d; first-labelled sender accounts: %d.\n- Source SHA-256: `%s`\n- Ordered mapping SHA-256: `%s`\n- Feature SHA-256: `%s`\n- Ordering: %s\n- Same-timestamp policy: %s\n\n", r.OrderedRows, r.LabelledTransactions, r.LabelledAccounts, r.Hashes["source_transactions"], r.Hashes["ordered_mapping"], r.Hashes["features"], r.Ordering, r.SameTimestampPolicy))
	b.WriteString("## Coverage before the first labelled event\n\n")
	for _, k := range []string{"no_prior_account_activity", "no_prior_inbound_activity", "fewer_than_two_prior_transactions", "no_observable_detector_signal", "rule_signal", "fan_in_signal", "fan_out_signal", "pass_through_signal", "temporal_signal"} {
		b.WriteString(fmt.Sprintf("- `%s`: %d (%.2f%%)\n", k, r.FirstLabelledSummary[k], 100*r.FirstLabelledRates[k]))
	}
	b.WriteString(fmt.Sprintf("\nLegitimate sender transactions: %d. No prior activity: %.2f%%; no prior inbound: %.2f%%; fewer than two prior transactions: %.2f%%; no existing rule signal: %.2f%%.\n\n", r.Legitimate.Count, 100*r.LegitimateRates["no_prior_account_activity"], 100*r.LegitimateRates["no_prior_inbound_activity"], 100*r.LegitimateRates["fewer_than_two_prior_transactions"], 100*r.LegitimateRates["no_rule_signal"]))
	b.WriteString("The detector-signal comparison for legitimate rows is exact for the existing fan-in/fan-out/pass-through rule state. Bounded cycle/chain traversal was run for labelled rows; it was not run over every legitimate row, so no full legitimate temporal-pattern rate is claimed.\n\n")
	b.WriteString("## Interpretation\n\n")
	b.WriteString(fmt.Sprintf("These results describe the coverage limit of history-dependent detection: the fraction of labelled events for which prior observable behaviour existed. They are not a mathematical accuracy ceiling. Prior activity existed before %.2f%% of first labelled events, prior inbound activity before %.2f%%, and at least two prior transactions before %.2f%%. However, %.2f%% had no existing detector signal in the pre-event state; only %.2f%% had an existing fan-in/fan-out/pass-through rule signal and %.2f%% completed a bounded cycle or chain.\n\n", 100*(1-r.FirstLabelledRates["no_prior_account_activity"]), 100*(1-r.FirstLabelledRates["no_prior_inbound_activity"]), 100*(1-r.FirstLabelledRates["fewer_than_two_prior_transactions"]), 100*r.FirstLabelledRates["no_observable_detector_signal"], 100*r.FirstLabelledRates["rule_signal"], 100*r.FirstLabelledRates["temporal_signal"]))
	b.WriteString("The system therefore cannot reasonably flag most events before their first labelled laundering transaction using the current history-dependent signals, even though it can inspect prior history for most accounts. The data supports account-risk assessment after several transactions, but not a claim that current rules or classifier work will cover most first labelled events. Recommendation: freeze classifier development for now and present UPIShield as a streaming manual-review prototype. Any future classifier work should first establish a separately labelled, causally timed evaluation window and a policy for events that are the account's first observable activity.\n\n")
	b.WriteString(fmt.Sprintf("Pattern-level analysis status: %v. %s\n\n", r.PatternAnalysis["available"], r.PatternAnalysis["reason"]))
	b.WriteString("## Limitations\n\n- Account attribution is sender-only; receiver-side first-labelled histories are not included.\n- Prior history counts are lifetime source-order history before the event; detector signals use the existing seven-day graph window.\n- Cycle/chain results use the existing bounded detector caps. Legitimate temporal-pattern comparison is not full-population.\n- Label timing is an observational property of this dataset and does not prove label noise or establish a production accuracy ceiling.\n")
	return b.String()
}
