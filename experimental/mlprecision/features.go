// Package mlprecision is an isolated causal feature experiment. Production
// applications do not import it. It reuses the corrected83-feature walker.
package mlprecision

import (
	"fmt"
	"math"
	"strconv"
	"upishield/experimental/phase3"
	"upishield/internal/detectors"
	"upishield/internal/eventtime"
	"upishield/internal/graph"
)

const Version = "mlprecision-prior-motifs-v1"

var Names = []string{"SenderInboundHHI24h", "SenderOutboundHHI24h", "ReceiverInboundHHI24h", "ReceiverOutboundHHI24h", "PriorReciprocalPairCount24h", "SenderPairShare24h", "SenderInboundVelocityLift", "SenderOutboundVelocityLift", "ReceiverInboundVelocityLift", "ReceiverOutboundVelocityLift", "CycleMaxHops", "ChainMaxHops", "SenderForwardFractionPriorIn24h", "SenderPriorFlowBalance24h", "ReceiverPriorFlowBalance24h"}

type peer struct {
	refs       map[uint32]int64
	n, squares int64
}

func (p *peer) apply(id uint32, d int64) {
	old := p.refs[id]
	p.squares += (old+d)*(old+d) - old*old
	p.n += d
	p.refs[id] = old + d
	if p.refs[id] == 0 {
		delete(p.refs, id)
	}
}
func (p *peer) hhi() float64 {
	if p == nil || p.n == 0 {
		return 0
	}
	return float64(p.squares) / float64(p.n*p.n)
}

type key struct {
	id       uint32
	currency string
	out      bool
}
type pairkey struct {
	u, v     uint32
	currency string
}
type state struct {
	peers  map[key]*peer
	pairs  map[pairkey]int64
	graphs map[string]*graph.SlidingGraph
	ids    map[string]map[uint32]uint32
	head   int
}

func newState() *state {
	return &state{peers: map[key]*peer{}, pairs: map[pairkey]int64{}, graphs: map[string]*graph.SlidingGraph{}, ids: map[string]map[uint32]uint32{}}
}
func (s *state) ref(k key, other uint32, d int64) {
	p := s.peers[k]
	if p == nil {
		p = &peer{refs: map[uint32]int64{}}
		s.peers[k] = p
	}
	p.apply(other, d)
	if p.n == 0 {
		delete(s.peers, k)
	}
}
func (s *state) local(currency string, id uint32) (*graph.SlidingGraph, uint32) {
	g := s.graphs[currency]
	if g == nil {
		g = graph.NewSlidingGraph(0, 86400)
		s.graphs[currency] = g
		s.ids[currency] = map[uint32]uint32{}
	}
	n, ok := s.ids[currency][id]
	if !ok {
		n = uint32(len(g.Nodes))
		s.ids[currency][id] = n
		g.Nodes = append(g.Nodes, graph.AccountNode{})
	}
	return g, n
}
func (s *state) apply(t eventtime.Transaction, a phase3.Attr, d int64) {
	s.ref(key{t.FromID, a.Payment, true}, t.ToID, d)
	s.ref(key{t.ToID, a.Receiving, false}, t.FromID, d)
	if a.Payment == a.Receiving {
		k := pairkey{t.FromID, t.ToID, a.Payment}
		s.pairs[k] += d
		if s.pairs[k] == 0 {
			delete(s.pairs, k)
		}
	}
}
func (s *state) ingest(t eventtime.Transaction, a phase3.Attr) {
	s.apply(t, a, 1)
	g, u := s.local(a.Payment, t.FromID)
	_, v := s.local(a.Payment, t.ToID)
	edge := graph.CompactTx{Timestamp: t.Timestamp, FromID: u, ToID: v, Amount: float64(a.Paid) / float64(phase3.Scale), ReceivedAmount: float64(a.Received) / float64(phase3.Scale), SeparateReceivedAmount: true, OmitIncoming: a.Payment != a.Receiving}
	g.Ingest(edge)
	if a.Payment != a.Receiving {
		g, u = s.local(a.Receiving, t.FromID)
		_, v = s.local(a.Receiving, t.ToID)
		edge.FromID = u
		edge.ToID = v
		edge.OmitIncoming = false
		edge.OmitOutgoing = true
		g.Ingest(edge)
	}
}
func (s *state) advance(ts int64, previous []eventtime.Transaction, attrs []phase3.Attr) {
	for s.head < len(previous) && previous[s.head].Timestamp < ts-86400 {
		t := previous[s.head]
		s.apply(t, attrs[t.SourceRowPosition], -1)
		s.head++
	}
	for _, g := range s.graphs {
		g.AdvanceTime(ts)
	}
}
func num(s string) float64 { v, _ := strconv.ParseFloat(s, 64); return v }
func div(a, b float64) float64 {
	if b == 0 {
		return 0
	}
	return a / b
}

// Enhance emits additional numerical columns in event-time row order. The
// completed current transfer is known; no other equal-time transfer is known.
func Enhance(in phase3.Input, emit func(int64, eventtime.Transaction, []float32) error) (phase3.Summary, error) {
	s := newState()
	headers := phase3.FeatureNames()
	idx := map[string]int{}
	for i, n := range headers {
		idx[n] = i
	}
	begin := 0
	last := int64(-1)
	return phase3.Walk(in, func(pos int64, t eventtime.Transaction, base []string) error {
		if t.Timestamp != last {
			for i := begin; i < int(pos); i++ {
				old := in.Transactions[i]
				s.ingest(old, in.Attributes[old.SourceRowPosition])
			}
			begin = int(pos)
			s.advance(t.Timestamp, in.Transactions[:pos], in.Attributes)
			last = t.Timestamp
		}
		a := in.Attributes[t.SourceRowPosition]
		get := func(name string) float64 { return num(base[idx[name]]) }
		values := []float64{s.peers[key{t.FromID, a.Payment, false}].hhi(), s.peers[key{t.FromID, a.Payment, true}].hhi(), s.peers[key{t.ToID, a.Receiving, false}].hhi(), s.peers[key{t.ToID, a.Receiving, true}].hhi(), float64(s.pairs[pairkey{t.ToID, t.FromID, a.Payment}]), 0}
		if p := s.peers[key{t.FromID, a.Payment, true}]; p != nil {
			values[5] = div(float64(p.refs[t.ToID]), float64(p.n))
		}
		for _, ep := range []string{"Sender", "Receiver"} {
			for _, d := range []string{"In", "Out"} {
				values = append(values, 24*div(get(ep+"_"+d+"Count_3600s"), get(ep+"_"+d+"Count_86400s")))
			}
		}
		var cycle, chain float64
		if a.Payment == a.Receiving {
			g, u := s.local(a.Payment, t.FromID)
			_, v := s.local(a.Payment, t.ToID)
			codes := detectors.DetectTemporalPatterns(g, graph.CompactTx{Timestamp: t.Timestamp, FromID: u, ToID: v, Amount: float64(a.Paid) / float64(phase3.Scale), ReceivedAmount: float64(a.Received) / float64(phase3.Scale), SeparateReceivedAmount: true})
			for _, code := range codes {
				var n int
				if _, e := fmt.Sscanf(code, "CYCLE_%d", &n); e == nil && float64(n) > cycle {
					cycle = float64(n)
				}
				if _, e := fmt.Sscanf(code, "CHAIN_%d", &n); e == nil && float64(n) > chain {
					chain = float64(n)
				}
			}
		}
		values = append(values, cycle, chain, math.Min(1, div(float64(a.Paid)/float64(phase3.Scale), get("Sender_InAmountInCurrency_86400s"))))
		for _, ep := range []string{"Sender", "Receiver"} {
			i, o := get(ep+"_InAmountInCurrency_86400s"), get(ep+"_OutAmountInCurrency_86400s")
			values = append(values, div(i-o, i+o))
		}
		out := make([]float32, len(values))
		for i, v := range values {
			if math.IsNaN(v) || math.IsInf(v, 0) {
				return fmt.Errorf("nonfinite feature")
			}
			out[i] = float32(v)
		}
		if len(out) != len(Names) {
			return fmt.Errorf("schema mismatch")
		}
		return emit(pos, t, out)
	})
}
