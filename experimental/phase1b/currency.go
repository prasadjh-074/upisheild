package phase1b

// This recorded-ledger adapter reuses the graph, rule and bounded-path engines.
// Cross-currency edges update their debit/credit sides independently; they are
// excluded from flow-conservation paths because no FX model is authorized.
import (
	"bufio"
	"container/heap"
	"encoding/csv"
	"encoding/json"
	"fmt"
	"io"
	"math"
	"math/big"
	"os"
	"sort"
	"strconv"
	"strings"
	"time"
	"upishield/internal/detectors"
	"upishield/internal/eventtime"
	"upishield/internal/graph"
)

const moneyScale int64 = 1000000
const fanInWindow int64 = 6 * 3600

type ledgerRow struct {
	Timestamp          int64
	From, To           uint32
	Paid, Received     int64
	Payment, Receiving string
	Label              int8
}

func parseMicros(s string) (int64, error) {
	if s == "" || strings.HasPrefix(s, "-") || strings.ContainsAny(s, "eE+") {
		return 0, fmt.Errorf("invalid monetary amount %q", s)
	}
	parts := strings.Split(s, ".")
	if len(parts) > 2 {
		return 0, fmt.Errorf("invalid amount")
	}
	a, e := strconv.ParseUint(parts[0], 10, 64)
	if e != nil || a > uint64(math.MaxInt64/moneyScale) {
		return 0, fmt.Errorf("amount overflow")
	}
	f := ""
	if len(parts) == 2 {
		f = parts[1]
	}
	if len(f) > 6 {
		if strings.Trim(f[6:], "0") != "" {
			return 0, fmt.Errorf("unsupported amount precision")
		}
		f = f[:6]
	}
	f += strings.Repeat("0", 6-len(f))
	b, e := strconv.ParseUint(f, 10, 64)
	if e != nil {
		return 0, e
	}
	n := a*uint64(moneyScale) + b
	if n > math.MaxInt64 {
		return 0, fmt.Errorf("amount overflow")
	}
	return int64(n), nil
}
func moneyString(n int64) string { return fmt.Sprintf("%d.%06d", n/moneyScale, n%moneyScale) }

func loadLedger(path string) ([]ledgerRow, error) {
	f, e := os.Open(path)
	if e != nil {
		return nil, e
	}
	defer f.Close()
	r := csv.NewReader(bufio.NewReaderSize(f, 4<<20))
	r.ReuseRecord = true
	h, e := r.Read()
	expected := []string{"Timestamp", "From Bank", "Account", "To Bank", "Account", "Amount Received", "Receiving Currency", "Amount Paid", "Payment Currency", "Payment Format", "Is Laundering"}
	if e != nil || !slicesEqual(h, expected) {
		return nil, fmt.Errorf("unexpected original ledger header")
	}
	ids := map[string]uint32{}
	interns := map[string]string{}
	intern := func(s string) string {
		if v, ok := interns[s]; ok {
			return v
		}
		interns[s] = s
		return s
	}
	id := func(b, a string) uint32 {
		k := b + ":" + a
		if n, ok := ids[k]; ok {
			return n
		}
		n := uint32(len(ids))
		ids[k] = n
		return n
	}
	var rows []ledgerRow
	for {
		v, e := r.Read()
		if e == io.EOF {
			break
		}
		if e != nil {
			return nil, e
		}
		if len(v) != 11 {
			return nil, fmt.Errorf("raw row arity")
		}
		t, e := time.Parse("2006/01/02 15:04", v[0])
		if e != nil {
			return nil, e
		}
		paid, e := parseMicros(v[7])
		if e != nil {
			return nil, e
		}
		received, e := parseMicros(v[5])
		if e != nil {
			return nil, e
		}
		label, e := strconv.ParseInt(v[10], 10, 8)
		if e != nil || label < 0 || label > 1 {
			return nil, fmt.Errorf("invalid label")
		}
		if v[8] == "" || v[6] == "" {
			return nil, fmt.Errorf("missing currency")
		}
		rows = append(rows, ledgerRow{t.Unix(), id(v[1], v[2]), id(v[3], v[4]), paid, received, intern(v[8]), intern(v[6]), int8(label)})
	}
	return rows, nil
}

type currencyLayer struct {
	g, six   *graph.SlidingGraph
	ids      map[uint32]uint32
	original []uint32
}
type currencyBook struct {
	layers        map[string]*currencyLayer
	keys          []string
	stats         detectors.TemporalSearchStats
	maxWork       uint64
	probe         func(Probe)
	choose        func(Probe) bool
	latency       func(uint64)
	policyName    string
	eventPosition int64
}

func newCurrencyBook() *currencyBook { return &currencyBook{layers: map[string]*currencyLayer{}} }
func (b *currencyBook) layer(currency string) *currencyLayer {
	l := b.layers[currency]
	if l == nil {
		l = &currencyLayer{graph.NewSlidingGraph(0, 86400), graph.NewSlidingGraph(0, fanInWindow), map[uint32]uint32{}, nil}
		b.layers[currency] = l
		b.keys = append(b.keys, currency)
		sort.Strings(b.keys)
	}
	return l
}
func (l *currencyLayer) id(account uint32) uint32 {
	if n, ok := l.ids[account]; ok {
		return n
	}
	n := uint32(len(l.original))
	l.ids[account] = n
	l.original = append(l.original, account)
	l.g.Nodes = append(l.g.Nodes, graph.AccountNode{})
	l.six.Nodes = append(l.six.Nodes, graph.AccountNode{})
	return n
}
func (b *currencyBook) advance(t int64) {
	for _, k := range b.keys {
		b.layers[k].g.AdvanceTime(t)
		b.layers[k].six.AdvanceTime(t)
	}
}
func (b *currencyBook) sides(r ledgerRow) map[string]graph.CompactTx {
	result := map[string]graph.CompactTx{}
	for _, c := range []string{r.Payment, r.Receiving} {
		if _, ok := result[c]; ok {
			continue
		}
		l := b.layer(c)
		result[c] = graph.CompactTx{Timestamp: r.Timestamp, FromID: l.id(r.From), ToID: l.id(r.To), Amount: float64(r.Paid) / float64(moneyScale), ReceivedAmount: float64(r.Received) / float64(moneyScale), SeparateReceivedAmount: true, OmitIncoming: c != r.Receiving, OmitOutgoing: c != r.Payment}
	}
	return result
}
func (b *currencyBook) detect(tx eventtime.Transaction, r ledgerRow) []Flag {
	if r.From == r.To {
		return nil
	}
	transactionStart := time.Now()
	sides := b.sides(r)
	var flags []Flag
	for _, account := range []uint32{r.From, r.To} {
		accountStart := time.Now()
		c := r.Payment
		if account == r.To {
			c = r.Receiving
		}
		l := b.layers[c]
		compact := sides[c]
		local := l.ids[account]
		projected := graph.ProjectAccountNode(&l.g.Nodes[local], local, compact)
		six := graph.ProjectAccountNode(&l.six.Nodes[local], local, compact)
		projected.InDegree = six.InDegree
		ok, reasons := detectors.CheckProjectedMuleRisk(&projected, r.Timestamp)
		codes := []string{}
		if ok {
			codes = normalizedReasons(reasons)
			if six.InDegree >= 3 {
				codes = append(codes, fmt.Sprintf("FANIN_%d_6H", six.InDegree))
			}
			if account == r.From && projected.InTxCount > 0 && projected.LastInTimestamp < r.Timestamp && r.Timestamp-projected.LastInTimestamp <= 3600 {
				codes = append(codes, "SHORT_HOLD_LE_60M")
			}
		}
		if account == r.From && r.Payment == r.Receiving {
			temporal, stats := detectors.DetectTemporalPatternsWithStats(l.g, compact)
			codes = append(codes, temporal...)
			b.stats.SearchesPerformed += stats.SearchesPerformed
			b.stats.EdgesExamined += stats.EdgesExamined
			b.stats.BranchingLimitHits += stats.BranchingLimitHits
			b.stats.WorkBudgetExhaustions += stats.WorkBudgetExhaustions
			b.stats.PathsRejectedByTimestamp += stats.PathsRejectedByTimestamp
			b.stats.PathsRejectedByAmount += stats.PathsRejectedByAmount
			b.stats.PathsRejectedByCurrency += stats.PathsRejectedByCurrency
			if stats.EdgesExamined > b.maxWork {
				b.maxWork = stats.EdgesExamined
			}
		}
		if b.probe != nil || b.choose != nil {
			p := Probe{Event: b.eventPosition, Source: tx.SourceRowPosition, Timestamp: r.Timestamp, Account: account, From: r.From, To: r.To, Label: uint8(r.Label), Currency: c, InAmount: projected.InAmountWindow, OutAmount: projected.OutAmountWindow, FanIn6: uint32(six.InDegree), FanOut24: uint32(projected.OutDegree), InCount6: uint32(six.InTxCount), OutCount6: uint32(six.OutTxCount), OutPeers6: uint32(six.OutDegree), InCount24: uint32(projected.InTxCount), OutCount24: uint32(projected.OutTxCount), AgeIn: -1, Role: 0, CurrentAmount: float64(r.Received) / float64(moneyScale)}
			if projected.InTxCount > 0 {
				p.AgeIn = r.Timestamp - projected.LastInTimestamp
			}
			if account == r.From {
				p.Role = 1
				p.CurrentAmount = float64(r.Paid) / float64(moneyScale)
			}
			incoming, truncated := l.g.RecentIncomingWithOverflow(compact.ToID, 16)
			if truncated {
				p.PairTruncated = 1
			}
			for _, previous := range incoming {
				if previous.FromID == compact.FromID {
					p.PairSample16++
				}
			}
			for _, code := range codes {
				var n int
				if _, err := fmt.Sscanf(code, "CYCLE_%d", &n); err == nil && n >= 2 && n <= 5 {
					p.CycleBits |= 1 << n
				}
				if _, err := fmt.Sscanf(code, "CHAIN_%d", &n); err == nil && n >= 3 && n <= 5 {
					p.ChainBits |= 1 << n
				}
			}
			if len(codes) > 0 {
				p.Baseline = 1
			}
			p.ProcessNs = uint64(time.Since(accountStart).Nanoseconds())
			if b.probe != nil {
				b.probe(p)
			}
			if b.choose != nil {
				if b.choose(p) {
					codes = experimentalCodes(p, b.policyName)
				} else {
					codes = nil
				}
			}
		}
		if len(codes) > 0 {
			flags = append(flags, Flag{SourceRowPosition: tx.SourceRowPosition, EventTimestamp: r.Timestamp, DetectionTimestamp: r.Timestamp, Account: account, FromID: r.From, ToID: r.To, Amount: tx.Amount, ReasonCodes: normalizedReasons(codes...), HistoricalLabel: r.Label})
			if b.latency != nil {
				b.latency(uint64(time.Since(transactionStart).Nanoseconds()))
			}
		}
	}
	return flags
}
func (b *currencyBook) ingest(r ledgerRow) {
	if r.From == r.To {
		return
	}
	sides := b.sides(r)
	for _, c := range b.keys {
		if tx, ok := sides[c]; ok {
			b.layers[c].g.Ingest(tx)
			b.layers[c].six.Ingest(tx)
		}
	}
}

type CurrencyExposure struct {
	AllMoneyBeforeEndpointFlag          map[string]string `json:"all_money_moved_before_any_endpoint_flag_by_payment_currency"`
	LabeledMoneyBeforeEndpointFlag      map[string]string `json:"labeled_money_moved_before_any_endpoint_flag_by_payment_currency"`
	MoneyFromOnsetToEligibleFlag        map[string]string `json:"all_money_from_first_labeled_activity_until_eligible_flag_by_payment_currency"`
	LabeledMoneyFromOnsetToEligibleFlag map[string]string `json:"labeled_money_from_first_labeled_activity_until_eligible_flag_by_payment_currency"`
}
type exposureState struct {
	all, labeled, onset, labeledOnset map[string]*big.Int
	eligible                          map[uint32]int64
}

func newExposure() *exposureState {
	return &exposureState{map[string]*big.Int{}, map[string]*big.Int{}, map[string]*big.Int{}, map[string]*big.Int{}, map[uint32]int64{}}
}
func (e *exposureState) accumulate(r ledgerRow, s *modeState, labels map[uint32]int64) error {
	put := func(m map[string]*big.Int) error {
		n := m[r.Payment]
		if n == nil {
			n = new(big.Int)
			m[r.Payment] = n
		}
		n.Add(n, big.NewInt(r.Paid))
		return nil
	}
	tx := eventtime.Transaction{Timestamp: r.Timestamp, FromID: r.From, ToID: r.To}
	if !s.endpointWasFlaggedBefore(tx) {
		if err := put(e.all); err != nil {
			return err
		}
		if r.Label == 1 {
			if err := put(e.labeled); err != nil {
				return err
			}
			s.escapedCount++
		}
	}
	hasOnset, eligible := false, false
	for _, a := range []uint32{r.From, r.To} {
		if onset, ok := labels[a]; ok && onset <= r.Timestamp {
			hasOnset = true
			if t, ok := e.eligible[a]; ok && t < r.Timestamp {
				eligible = true
			}
		}
	}
	if hasOnset && !eligible {
		if err := put(e.onset); err != nil {
			return err
		}
		if r.Label == 1 {
			return put(e.labeledOnset)
		}
	}
	return nil
}
func (e *exposureState) output() CurrencyExposure {
	convert := func(in map[string]*big.Int) map[string]string {
		out := map[string]string{}
		for c, n := range in {
			q, rem := new(big.Int), new(big.Int)
			q.QuoRem(n, big.NewInt(moneyScale), rem)
			out[c] = fmt.Sprintf("%s.%06d", q.String(), rem.Int64())
		}
		return out
	}
	return CurrencyExposure{convert(e.all), convert(e.labeled), convert(e.onset), convert(e.labeledOnset)}
}

type CurrencyMetrics struct {
	Metrics
	RawInputPath             string                        `json:"raw_input_path"`
	RawInputSHA256           string                        `json:"raw_input_sha256"`
	TotalLabeledTransactions int64                         `json:"total_labeled_transactions"`
	Exposure                 map[string]CurrencyExposure   `json:"simulated_exposure_proxy"`
	TemporalSearchCounters   detectors.TemporalSearchStats `json:"temporal_search_counters"`
	MaximumEdgesExamined     uint64                        `json:"maximum_edges_examined_per_transaction"`
	MonetaryPolicy           string                        `json:"monetary_policy"`
	DetectorPolicy           string                        `json:"detector_policy"`
	ObservationStart         int64                         `json:"observation_start_inclusive"`
	ObservationEnd           int64                         `json:"observation_last_event_inclusive"`
	ManualReviewOnly         bool                          `json:"manual_review_only"`
	AutomatedActionsAllowed  bool                          `json:"automated_actions_allowed"`
}

// RunCurrency is the verified 24h original-ledger mode. It refuses missing
// currency provenance and checks every mapped row against its original record.
// One canonical causal detector stream feeds all three availability policies.
func RunCurrency(config Config) (CurrencyMetrics, error) {
	if config.RawInputPath == "" {
		return CurrencyMetrics{}, fmt.Errorf("original raw ledger required")
	}
	if config.GraphWindowSeconds != 0 && config.GraphWindowSeconds != 86400 {
		return CurrencyMetrics{}, fmt.Errorf("verified currency mode requires 86400-second graph")
	}
	rawHash, e := sha256File(config.RawInputPath)
	if e != nil {
		return CurrencyMetrics{}, e
	}
	mappingHash, e := sha256File(config.MappingPath)
	if e != nil {
		return CurrencyMetrics{}, e
	}
	ledger, e := loadLedger(config.RawInputPath)
	if e != nil {
		return CurrencyMetrics{}, e
	}
	if len(ledger) == 0 {
		return CurrencyMetrics{}, fmt.Errorf("empty ledger")
	}
	files := []*os.File{}
	writers := []*csv.Writer{}
	for _, path := range []string{config.StreamingFlagsPath, config.DailyBatchFlagsPath, config.WeeklyBatchFlagsPath} {
		f, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0644)
		if err != nil {
			for _, f := range files {
				f.Close()
			}
			return CurrencyMetrics{}, err
		}
		files = append(files, f)
		defer f.Close()
		w := csv.NewWriter(f)
		writers = append(writers, w)
		if err = w.Write(append(append([]string{}, FlagHeader...), "PaymentCurrency", "AmountReceived", "ReceivingCurrency", "AccountStateCurrency")); err != nil {
			return CurrencyMetrics{}, err
		}
	}
	states := []*modeState{newModeState(0, 86400), newModeState(0, 86400), newModeState(0, 86400)}
	exposures := []*exposureState{newExposure(), newExposure(), newExposure()}
	book := newCurrencyBook()
	book.probe = config.Probe
	book.choose = config.Choose
	book.latency = config.Latency
	book.policyName = config.PolicyName
	labels := map[uint32]int64{}
	positiveSources := map[int64]bool{}
	seen := make([]bool, len(ledger))
	eventPositionBySource := make([]int64, len(ledger))
	var rows, groups, positives, start, end int64
	var previous eventtime.Transaction
	var group []eventtime.Transaction
	f, e := os.Open(config.MappingPath)
	if e != nil {
		return CurrencyMetrics{}, e
	}
	defer f.Close()
	reader := csv.NewReader(bufio.NewReaderSize(f, 4<<20))
	reader.ReuseRecord = true
	header, e := reader.Read()
	if e != nil || !slicesEqual(header, MappingHeader) {
		return CurrencyMetrics{}, fmt.Errorf("unexpected ordered mapping header")
	}
	flush := func() error {
		if len(group) == 0 {
			return nil
		}
		timestamp := group[0].Timestamp
		book.advance(timestamp)
		groups++
		for i, s := range states {
			// Availability is strictly before the current timestamp; current-group
			// flags never prevent transactions in the same group.
			for s.pending.Len() > 0 && s.pending[0].availability < timestamp {
				item := heap.Pop(&s.pending).(pendingFlag)
				if t, ok := s.active[item.account]; !ok || item.availability < t {
					s.active[item.account] = item.availability
				}
				if onset, ok := labels[item.account]; ok && item.detection >= onset {
					if _, set := exposures[i].eligible[item.account]; !set {
						exposures[i].eligible[item.account] = item.availability
					}
				}
			}
		}
		for _, tx := range group {
			if tx.Label == 1 {
				positives++
				positiveSources[tx.SourceRowPosition] = true
				for _, a := range []uint32{tx.FromID, tx.ToID} {
					if _, ok := labels[a]; !ok {
						labels[a] = tx.Timestamp
					}
				}
			}
		}
		for _, tx := range group {
			r := ledger[tx.SourceRowPosition]
			for i, s := range states {
				if err := exposures[i].accumulate(r, s, labels); err != nil {
					return err
				}
			}
			book.eventPosition = eventPositionBySource[tx.SourceRowPosition]
			flags := book.detect(tx, r)
			for _, flag := range flags {
				for i, s := range states {
					out := flag
					out.FlagAvailabilityTimestamp = timestamp
					if i == 1 {
						out.FlagAvailabilityTimestamp = batchClose(timestamp)
					}
					if i == 2 {
						out.FlagAvailabilityTimestamp = weeklyBatchClose(timestamp)
					}
					s.recordFlag(out)
					currency := r.Payment
					if flag.Account == r.To {
						currency = r.Receiving
					}
					record := append(flagRecord(out), r.Payment, moneyString(r.Received), r.Receiving, currency)
					if err := writers[i].Write(record); err != nil {
						return err
					}
				}
			}
		}
		for _, tx := range group {
			book.ingest(ledger[tx.SourceRowPosition])
		}
		group = group[:0]
		return nil
	}
	for {
		row, err := reader.Read()
		if err == io.EOF {
			break
		}
		if err != nil {
			return CurrencyMetrics{}, err
		}
		tx, err := parseMapping(row)
		if err != nil {
			return CurrencyMetrics{}, err
		}
		position, err := strconv.ParseInt(row[0], 10, 64)
		if err != nil || position != rows {
			return CurrencyMetrics{}, fmt.Errorf("non-contiguous event position")
		}
		if tx.SourceRowPosition < 0 || tx.SourceRowPosition >= int64(len(ledger)) || seen[tx.SourceRowPosition] {
			return CurrencyMetrics{}, fmt.Errorf("invalid or duplicate source row")
		}
		r := ledger[tx.SourceRowPosition]
		if tx.Timestamp != r.Timestamp || tx.FromID != r.From || tx.ToID != r.To || tx.Label != r.Label || mappingPaidMismatch(row[5], r.Paid) {
			return CurrencyMetrics{}, fmt.Errorf("raw/mapping mismatch at source row %d", tx.SourceRowPosition)
		}
		seen[tx.SourceRowPosition] = true
		eventPositionBySource[tx.SourceRowPosition] = rows
		if rows > 0 && (tx.Timestamp < previous.Timestamp || (tx.Timestamp == previous.Timestamp && tx.SourceRowPosition <= previous.SourceRowPosition)) {
			return CurrencyMetrics{}, fmt.Errorf("unordered mapping")
		}
		if len(group) > 0 && group[0].Timestamp != tx.Timestamp {
			if err := flush(); err != nil {
				return CurrencyMetrics{}, err
			}
		}
		if rows == 0 {
			start = tx.Timestamp
		}
		end = tx.Timestamp
		previous = tx
		rows++
		group = append(group, tx)
	}
	if rows != int64(len(ledger)) {
		return CurrencyMetrics{}, fmt.Errorf("raw/mapping row count mismatch")
	}
	if e = flush(); e != nil {
		return CurrencyMetrics{}, e
	}
	for i, w := range writers {
		w.Flush()
		if e = w.Error(); e != nil {
			return CurrencyMetrics{}, e
		}
		if e = files[i].Sync(); e != nil {
			return CurrencyMetrics{}, e
		}
	}
	// Hash again to detect modification during the read/replay.
	after, e := sha256File(config.RawInputPath)
	if e != nil || after != rawHash {
		return CurrencyMetrics{}, fmt.Errorf("raw input changed during replay")
	}
	after, e = sha256File(config.MappingPath)
	if e != nil || after != mappingHash {
		return CurrencyMetrics{}, fmt.Errorf("mapping changed during replay")
	}
	measured := make([]ModeMetrics, 3)
	exposure := map[string]CurrencyExposure{}
	for i, name := range []string{"streaming", "daily_batch", "weekly_batch"} {
		s := states[i]
		measured[i] = s.metrics(positives, labels)
		var trueRows int64
		for source := range s.flaggedTransactions {
			if positiveSources[source] {
				trueRows++
			}
		}
		measured[i].FlaggedLabeledTransactionCount = trueRows
		measured[i].TransactionPrecision = ratio(float64(trueRows), float64(len(s.flaggedTransactions)))
		measured[i].TransactionRecall = ratio(float64(trueRows), float64(positives))
		measured[i].ThroughputRowsPerSecond = float64(rows) / measured[i].RuntimeSeconds
		exposure[name] = exposures[i].output()
	}
	base := Metrics{GeneratedUTC: time.Now().UTC().Format(time.RFC3339), MappingPath: config.MappingPath, MappingSHA256: mappingHash, RowsProcessed: rows, TimestampGroups: groups, GraphWindowSeconds: 86400, BatchDurationSeconds: 86400, WeekDurationSeconds: 604800, BatchBoundaryRule: "fixed UTC day and Monday-based week, availability at exclusive close", FinalPartialWeekRule: "close at next Monday, even after last observed event", SameTimestampPolicy: "expire before group; project current row from strictly earlier state; commit entire group after all detections", TimeToFlagRule: "first label per endpoint; first flag with detection>=label; availability-label; undetected accounts censored", StreamingFlagsPath: config.StreamingFlagsPath, DailyBatchFlagsPath: config.DailyBatchFlagsPath, WeeklyBatchFlagsPath: config.WeeklyBatchFlagsPath, Streaming: measured[0], DailyBatch: measured[1], WeeklyBatch: measured[2], UnderlyingDetectorResultsIdentical: true, AUPRCStatement: "not applicable to unranked binary rule flags; frozen ML not evaluated", RuntimeStatement: "shared canonical causal replay plus three availability evaluators; runtime excludes raw loading, includes detection and flag CSV writing; not independent mode compute-speed measurements"}
	result := CurrencyMetrics{base, config.RawInputPath, rawHash, positives, exposure, book.stats, book.maxWork, "currency-separated recorded debit and credit; six-decimal arbitrary-precision integer exposure; no mixed-unit total or invented FX; legacy escaped_labeled_amount omitted", "24h amount/fan-out state, 6h unique-sender fan-in, existing two-signal gate; short hold <=60m annotation; 2-5 hop increasing-time cycles and 3-5 hop chains; 16 branches,4096 work cap; FX edges excluded from flow paths; self transfers excluded from detector state; native-unit minimum 5000 is uncalibrated by currency", start, end, true, false}
	if config.Choose != nil {
		result.DetectorPolicy = "isolated experimental profile " + config.PolicyName + "; frozen selected_rule.json supplies actual thresholds, signal combination and cooldown; no production replacement"
	}
	return result, nil
}
func WriteCurrencyMetrics(path string, m CurrencyMetrics) error {
	data, e := json.MarshalIndent(m, "", "  ")
	if e != nil {
		return e
	}
	f, e := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0644)
	if e != nil {
		return e
	}
	defer f.Close()
	_, e = f.Write(append(data, '\n'))
	return e
}

func mappingPaidMismatch(text string, expected int64) bool {
	value, err := parseMicros(text)
	return err != nil || value != expected
}
