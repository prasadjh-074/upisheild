package phase1b

import (
	"reflect"
	"testing"
	"upishield/internal/eventtime"
)

func conf() RuleConfig {
	return RuleConfig{Kind: "pass_fan", Degree: 3, MinVolume: 5000, RatioLow: .8, RatioHigh: 1.2, CycleMin: 3, Repeat: "none"}
}
func sample() Probe {
	return Probe{Account: 1, Currency: "USD", Timestamp: 100, Role: 1, InAmount: 10000, OutAmount: 9000, FanIn6: 3, AgeIn: 60}
}
func TestRulePassAndOneFanSuffice(t *testing.T) {
	p, c := sample(), conf()
	if !RuleMatch(p, c) {
		t.Fatal("unexpected simultaneous-all gate")
	}
	p.FanIn6 = 0
	p.FanOut24 = 3
	if !RuleMatch(p, c) {
		t.Fatal("fan-out alternative rejected")
	}
	p.FanOut24 = 0
	if RuleMatch(p, c) {
		t.Fatal("missing fan accepted")
	}
}
func TestRuleThresholdAndRecencyBoundaries(t *testing.T) {
	p, c := sample(), conf()
	for _, v := range []struct {
		out  float64
		want bool
	}{{8000, true}, {12000, true}, {7999, false}, {12001, false}} {
		p.OutAmount = v.out
		if RuleMatch(p, c) != v.want {
			t.Fatal(v)
		}
	}
	p = sample()
	c.HoldSeconds = 900
	for _, age := range []int64{0, 1, 900, 901} {
		p.AgeIn = age
		if RuleMatch(p, c) != (age > 0 && age <= 900) {
			t.Fatal(age)
		}
	}
	p = sample()
	p.InAmount = 4999
	if RuleMatch(p, c) {
		t.Fatal("minimum ignored")
	}
}
func TestRuleIgnoresLabelsAndIdentifiers(t *testing.T) {
	p, c := sample(), conf()
	q := p
	q.Label = 1
	q.From = 999
	q.To = 1000
	q.Account = 55
	if RuleMatch(p, c) != RuleMatch(q, c) {
		t.Fatal("label/ID-dependent predicate")
	}
}
func TestRuleMotifUnionNotAllSignals(t *testing.T) {
	p, c := Probe{CycleBits: 1 << 3}, conf()
	c.UnionMotifs = true
	c.HoldSeconds = 900
	if !RuleMatch(p, c) {
		t.Fatal("motif union required all features")
	}
	p.CycleBits = 1 << 2
	if RuleMatch(p, c) {
		t.Fatal("excluded two-hop cycle")
	}
}
func TestRuleRepeatedSampleAndDiversity(t *testing.T) {
	p, c := sample(), conf()
	c.Repeat = "high"
	p.PairSample16 = 1
	if RuleMatch(p, c) {
		t.Fatal("repeat floor")
	}
	p.PairSample16 = 2
	if !RuleMatch(p, c) {
		t.Fatal("repeat missing")
	}
	c.Diverse = true
	p.OutPeers6 = 2
	p.OutCount6 = 5
	if RuleMatch(p, c) {
		t.Fatal("concentration ignored")
	}
	p.OutCount6 = 4
	if !RuleMatch(p, c) {
		t.Fatal("diversity boundary")
	}
}
func TestCooldownCausalAndCurrencySeparated(t *testing.T) {
	c := conf()
	c.CooldownSeconds = 3600
	s := NewRulePolicy(c)
	p := sample()
	if !s.Accept(p) {
		t.Fatal("first")
	}
	p.Timestamp = 3699
	if s.Accept(p) {
		t.Fatal("early")
	}
	q := p
	q.Currency = "INR"
	if !s.Accept(q) {
		t.Fatal("currency cooldown collision")
	}
	p.Timestamp = 3700
	if !s.Accept(p) {
		t.Fatal("boundary or rejected-event refresh")
	}
}
func TestInstrumentationPreservesTimestampIsolation(t *testing.T) {
	b := newCurrencyBook()
	var probes []Probe
	b.probe = func(p Probe) { p.ProcessNs = 0; probes = append(probes, p) }
	r := ledgerRow{Timestamp: 100, From: 1, To: 2, Paid: 100 * moneyScale, Received: 100 * moneyScale, Payment: "USD", Receiving: "USD"}
	b.advance(100)
	b.detect(eventtime.Transaction{SourceRowPosition: 0}, r)
	r.From = 2
	r.To = 3
	b.detect(eventtime.Transaction{SourceRowPosition: 1}, r)
	for _, p := range probes {
		if p.Account == 2 && p.Role == 1 && p.InCount24 != 0 {
			t.Fatal("same-group future state")
		}
	}
}
func TestProbeFutureAndLabelIndependence(t *testing.T) {
	run := func(label int8, extra bool) []Probe {
		b := newCurrencyBook()
		var rows []Probe
		b.probe = func(p Probe) { p.ProcessNs = 0; p.Label = 0; rows = append(rows, p) }
		r := ledgerRow{Timestamp: 100, From: 1, To: 2, Paid: 100 * moneyScale, Received: 100 * moneyScale, Payment: "USD", Receiving: "USD", Label: label}
		b.advance(100)
		b.detect(eventtime.Transaction{}, r)
		b.ingest(r)
		if extra {
			r.Timestamp = 999
			b.advance(999)
			b.detect(eventtime.Transaction{}, r)
		}
		return rows[:2]
	}
	if !reflect.DeepEqual(run(0, false), run(1, true)) {
		t.Fatal("future/label contamination")
	}
}
