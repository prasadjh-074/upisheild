// Package phase3 implements an isolated recorded-ledger feature experiment.
// It is not imported by any production application or model scorer.
package phase3

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"math"
	"strconv"
	"strings"
	"upishield/internal/eventtime"
)

const Version = "phase3-causal-currency-v1"
const Scale int64 = 1000000

var Windows = []int64{3600, 86400}

type Attr struct {
	Paid, Received             int64
	Payment, Receiving, Format string
}
type Input struct {
	Transactions []eventtime.Transaction
	Attributes   []Attr
}

// ParseMoney preserves six decimal places without binary-float accumulation.
// Unsupported precision/overflow is rejected, never silently rounded.
func ParseMoney(s string) (int64, error) {
	if strings.ContainsAny(s, "eE") {
		return 0, fmt.Errorf("scientific notation unsupported: %q", s)
	}
	p := strings.Split(s, ".")
	if len(p) > 2 || strings.HasPrefix(s, "-") {
		return 0, fmt.Errorf("invalid amount %q", s)
	}
	whole, e := strconv.ParseUint(p[0], 10, 64)
	if e != nil || whole > uint64(math.MaxInt64/Scale) {
		return 0, fmt.Errorf("amount overflow/invalid: %q", s)
	}
	frac := ""
	if len(p) == 2 {
		frac = p[1]
	}
	if len(frac) > 6 {
		if strings.Trim(frac[6:], "0") != "" {
			return 0, fmt.Errorf("more than six decimal places: %q", s)
		}
		frac = frac[:6]
	}
	frac += strings.Repeat("0", 6-len(frac))
	f, e := strconv.ParseUint(frac, 10, 64)
	if e != nil {
		return 0, e
	}
	v := whole*uint64(Scale) + f
	if v > math.MaxInt64 {
		return 0, fmt.Errorf("amount overflow")
	}
	return int64(v), nil
}
func money(v int64) string { return fmt.Sprintf("%d.%06d", v/Scale, v%Scale) }

func ratio(a, b int64) string {
	if b == 0 {
		return ""
	}
	return strconv.FormatFloat(float64(a)/float64(b), 'g', 17, 64)
}
func number(v int64) string { return strconv.FormatInt(v, 10) }
func yes(b bool) string {
	if b {
		return "1"
	}
	return "0"
}

type node struct {
	In, Out         int64
	LastIn, LastOut int64
	Ins, Outs       map[uint32]int64
}
type currencyKey struct {
	ID       uint32
	Currency string
}
type amounts struct{ In, Out, InN, OutN, LastIn int64 }
type pairKey struct{ From, To uint32 }
type pairState struct{ N, Last int64 }
type window struct {
	Seconds int64
	Head    int
	Nodes   map[uint32]*node
	Money   map[currencyKey]*amounts
	Pairs   map[pairKey]*pairState
	Expired int64
}

func newWindow(s int64) *window {
	return &window{Seconds: s, Nodes: map[uint32]*node{}, Money: map[currencyKey]*amounts{}, Pairs: map[pairKey]*pairState{}}
}
func (w *window) n(id uint32) *node {
	n := w.Nodes[id]
	if n == nil {
		n = &node{Ins: map[uint32]int64{}, Outs: map[uint32]int64{}}
		w.Nodes[id] = n
	}
	return n
}
func (w *window) m(id uint32, c string) *amounts {
	k := currencyKey{id, c}
	m := w.Money[k]
	if m == nil {
		m = &amounts{}
		w.Money[k] = m
	}
	return m
}
func add(a, b int64) (int64, error) {
	if b > 0 && a > math.MaxInt64-b {
		return 0, fmt.Errorf("currency aggregate overflow")
	}
	if b < 0 && a < -b {
		return 0, fmt.Errorf("negative currency aggregate")
	}
	return a + b, nil
}
func ref(m map[uint32]int64, id uint32, d int64) {
	m[id] += d
	if m[id] == 0 {
		delete(m, id)
	}
}
func (w *window) apply(t eventtime.Transaction, a Attr, d int64) error {
	u, v := w.n(t.FromID), w.n(t.ToID)
	u.Out += d
	v.In += d
	ref(u.Outs, t.ToID, d)
	ref(v.Ins, t.FromID, d)
	um, vm := w.m(t.FromID, a.Payment), w.m(t.ToID, a.Receiving)
	var err error
	um.Out, err = add(um.Out, d*a.Paid)
	if err != nil {
		return err
	}
	vm.In, err = add(vm.In, d*a.Received)
	if err != nil {
		return err
	}
	um.OutN += d
	vm.InN += d
	key := pairKey{t.FromID, t.ToID}
	p := w.Pairs[key]
	if p == nil {
		p = &pairState{}
		w.Pairs[key] = p
	}
	p.N += d
	if d > 0 {
		u.LastOut = t.Timestamp
		v.LastIn = t.Timestamp
		vm.LastIn = t.Timestamp
		p.Last = t.Timestamp
	}
	if p.N == 0 {
		delete(w.Pairs, key)
	}
	for _, id := range []uint32{t.FromID, t.ToID} {
		n := w.Nodes[id]
		if n != nil && n.In == 0 && n.Out == 0 {
			delete(w.Nodes, id)
		}
	}
	for _, k := range []currencyKey{{t.FromID, a.Payment}, {t.ToID, a.Receiving}} {
		m := w.Money[k]
		if m != nil && m.InN == 0 && m.OutN == 0 {
			delete(w.Money, k)
		}
	}
	return nil
}
func (w *window) advance(ts int64, tx []eventtime.Transaction, attrs []Attr) error {
	for w.Head < len(tx) && tx[w.Head].Timestamp < ts-w.Seconds {
		t := tx[w.Head]
		if err := w.apply(t, attrs[t.SourceRowPosition], -1); err != nil {
			return err
		}
		w.Head++
		w.Expired++
	}
	return nil
}

var EndpointFields = []string{"InCount", "OutCount", "InPeers", "OutPeers", "SecondsSinceIn", "SecondsSinceOut", "HasPriorIn", "HasPriorOut", "InAmountInCurrency", "OutAmountInCurrency", "InMeanInCurrency", "OutMeanInCurrency", "PassRatioInCurrency", "NoInboundInCurrency", "OutInCountRatio", "FanIn3", "FanOut3"}

func FeatureNames() []string {
	h := []string{"PaymentCurrency", "ReceivingCurrency", "PaymentFormat", "LogPaidAmount", "LogReceivedAmount"}
	for _, s := range Windows {
		suffix := "_" + number(s) + "s"
		for _, ep := range []string{"Sender", "Receiver"} {
			for _, f := range EndpointFields {
				h = append(h, ep+"_"+f+suffix)
			}
		}
		for _, f := range []string{"PairPriorCount", "SecondsSincePair", "HasPriorPair", "Sender_RapidForwarding", "Sender_LogPaidVsPriorCurrencyMean"} {
			h = append(h, f+suffix)
		}
	}
	return h
}
func Headers() []string {
	return append([]string{"EventTimePosition", "SourceRowPosition", "Timestamp", "FromID", "ToID", "Is_Laundering"}, FeatureNames()...)
}

type Contract struct {
	Version  string   `json:"version"`
	Windows  []int64  `json:"windows_seconds"`
	Boundary string   `json:"window_boundary"`
	Timing   string   `json:"prediction_boundary"`
	Money    string   `json:"monetary_policy"`
	Scale    int64    `json:"integer_scale"`
	Missing  string   `json:"missing_policy"`
	Features []string `json:"feature_columns"`
	Metadata []string `json:"excluded_metadata_columns"`
}

func Schema() Contract {
	return Contract{Version: Version, Windows: Windows, Boundary: "[t-W,t); expire before group; all equal-time rows use pre-group state", Timing: "completed observed ledger transaction; not payment initiation", Money: "sender queried in current payment currency; receiver in current receiving currency; no FX or mixed-currency monetary sums", Scale: Scale, Missing: "empty numeric fields denote unavailable history or zero denominator; explicit history/denominator flags; never encode missing as 999999", Features: FeatureNames(), Metadata: Headers()[:6]}
}
func SchemaHash() string {
	b, _ := json.Marshal(Schema())
	h := sha256.Sum256(b)
	return hex.EncodeToString(h[:])
}
func ValidateContract(version, hash string, features []string) error {
	b, _ := json.Marshal(features)
	want, _ := json.Marshal(FeatureNames())
	if version != Version || hash != SchemaHash() || string(b) != string(want) {
		return fmt.Errorf("incompatible phase3 feature contract")
	}
	return nil
}
func since(ts, last, n int64) string {
	if n == 0 {
		return ""
	}
	return number(ts - last)
}
func mean(sum, n int64) string {
	if n == 0 {
		return ""
	}
	return strconv.FormatFloat(float64(sum)/float64(Scale)/float64(n), 'g', 17, 64)
}
func (w *window) endpoint(id uint32, c string, ts int64) []string {
	n := w.Nodes[id]
	if n == nil {
		n = &node{}
	}
	m := w.Money[currencyKey{id, c}]
	if m == nil {
		m = &amounts{}
	}
	return []string{number(n.In), number(n.Out), number(int64(len(n.Ins))), number(int64(len(n.Outs))), since(ts, n.LastIn, n.In), since(ts, n.LastOut, n.Out), yes(n.In > 0), yes(n.Out > 0), money(m.In), money(m.Out), mean(m.In, m.InN), mean(m.Out, m.OutN), ratio(m.Out, m.In), yes(m.In == 0), ratio(n.Out, n.In), yes(len(n.Ins) >= 3), yes(len(n.Outs) >= 3)}
}

type Summary struct {
	Rows       int64            `json:"rows_processed"`
	Groups     int64            `json:"timestamp_groups"`
	Expired    map[string]int64 `json:"expired_by_window"`
	Version    string           `json:"schema_version"`
	SchemaHash string           `json:"schema_sha256"`
}

// Walk follows the corrected v3 lifecycle. A currency-aware state is necessary
// because the production CompactTx graph has no currency identity.
func Walk(in Input, emit func(int64, eventtime.Transaction, []string) error) (Summary, error) {
	sum := Summary{Version: Version, SchemaHash: SchemaHash(), Expired: map[string]int64{}}
	tx, attrs := in.Transactions, in.Attributes
	if !eventtime.IsSorted(tx) {
		return sum, fmt.Errorf("input not event-time/source-row sorted")
	}
	seen := make(map[int64]bool, len(tx))
	for _, t := range tx {
		p := t.SourceRowPosition
		if p < 0 || p >= int64(len(attrs)) || seen[p] {
			return sum, fmt.Errorf("invalid/duplicate source position %d", p)
		}
		seen[p] = true
		a := attrs[p]
		if a.Payment == "" || a.Receiving == "" || a.Paid < 0 || a.Received < 0 || (t.Label != 0 && t.Label != 1) {
			return sum, fmt.Errorf("invalid input at %d", p)
		}
	}
	ws := []*window{}
	for _, s := range Windows {
		ws = append(ws, newWindow(s))
	}
	for begin := 0; begin < len(tx); {
		end := begin + 1
		ts := tx[begin].Timestamp
		for end < len(tx) && tx[end].Timestamp == ts {
			end++
		}
		for _, w := range ws {
			if err := w.advance(ts, tx[:begin], attrs); err != nil {
				return sum, err
			}
		}
		for i := begin; i < end; i++ {
			t := tx[i]
			a := attrs[t.SourceRowPosition]
			f := []string{a.Payment, a.Receiving, a.Format, strconv.FormatFloat(math.Log1p(float64(a.Paid)/float64(Scale)), 'g', 17, 64), strconv.FormatFloat(math.Log1p(float64(a.Received)/float64(Scale)), 'g', 17, 64)}
			for _, w := range ws {
				f = append(f, w.endpoint(t.FromID, a.Payment, ts)...)
				f = append(f, w.endpoint(t.ToID, a.Receiving, ts)...)
				p := w.Pairs[pairKey{t.FromID, t.ToID}]
				if p == nil {
					p = &pairState{}
				}
				m := w.Money[currencyKey{t.FromID, a.Payment}]
				if m == nil {
					m = &amounts{}
				}
				deviation := ""
				if m.OutN > 0 {
					deviation = strconv.FormatFloat(math.Log1p(float64(a.Paid)/float64(Scale))-math.Log1p(float64(m.Out)/float64(Scale)/float64(m.OutN)), 'g', 17, 64)
				}
				f = append(f, number(p.N), since(ts, p.Last, p.N), yes(p.N > 0), yes(m.In > 0 && ts-m.LastIn <= 3600 && a.Paid > 0 && a.Paid <= m.In), deviation)
			}
			if err := emit(int64(i), t, f); err != nil {
				return sum, err
			}
			sum.Rows++
		}
		for i := begin; i < end; i++ {
			for _, w := range ws {
				if err := w.apply(tx[i], attrs[tx[i].SourceRowPosition], 1); err != nil {
					return sum, err
				}
			}
		}
		begin = end
		sum.Groups++
	}
	for _, w := range ws {
		sum.Expired[number(w.Seconds)] = w.Expired
	}
	return sum, nil
}
