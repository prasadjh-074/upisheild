package phase1b

import (
	"strconv"
	"strings"
)

type RuleConfig struct {
	Name            string  `json:"name"`
	Kind            string  `json:"kind"`
	Degree          uint32  `json:"degree"`
	MinVolume       float64 `json:"min_volume"`
	RatioLow        float64 `json:"ratio_low"`
	RatioHigh       float64 `json:"ratio_high"`
	HoldSeconds     int64   `json:"hold_seconds"`
	CycleMin        uint8   `json:"cycle_min"`
	SenderOnly      bool    `json:"sender_only"`
	UnionMotifs     bool    `json:"union_motifs"`
	Repeat          string  `json:"repeat"`
	Diverse         bool    `json:"diverse"`
	CooldownSeconds int64   `json:"cooldown_seconds"`
}

// RuleMatch depends only on current causal snapshot fields; Label, IDs and
// payment format never influence the predicate.
func RuleMatch(p Probe, c RuleConfig) bool {
	if c.Kind == "baseline" {
		return p.Baseline == 1
	}
	fan, out := p.FanIn6 >= c.Degree, p.FanOut24 >= c.Degree
	ratio := 0.
	if p.InAmount > 0 {
		ratio = p.OutAmount / p.InAmount
	}
	pass := p.InAmount >= c.MinVolume && ratio >= c.RatioLow && ratio <= c.RatioHigh
	hold := c.HoldSeconds == 0 || (p.Role == 1 && p.AgeIn > 0 && p.AgeIn <= c.HoldSeconds)
	var cycleMask uint8
	for k := c.CycleMin; k <= 5; k++ {
		cycleMask |= 1 << k
	}
	motif := p.CycleBits&cycleMask != 0 || p.ChainBits != 0
	matched := false
	switch c.Kind {
	case "pass_fan":
		matched = pass && (fan || out)
	case "all_three":
		matched = pass && fan && out
	case "fan_pair":
		matched = fan && out
	case "rapid_flow":
		matched = pass && p.InCount6 >= 2 && p.OutCount6 >= 2
	case "velocity":
		matched = (fan || out) && p.InCount6 >= 3 && p.OutCount6 >= 2
	case "motifs":
		matched = motif
	case "single_signal":
		matched = fan || out || pass || motif
	}
	if c.Kind != "motifs" && c.Kind != "single_signal" {
		matched = matched && hold
	}
	if c.SenderOnly {
		matched = matched && p.Role == 1
	}
	if c.Repeat == "low" {
		matched = matched && p.PairSample16 <= 1
	}
	if c.Repeat == "high" {
		matched = matched && p.PairSample16 >= 2
	}
	if c.Diverse {
		matched = matched && p.OutPeers6 >= 2 && uint64(p.OutCount6) <= 2*uint64(p.OutPeers6)
	}
	if c.UnionMotifs {
		matched = matched || motif
	}
	return matched
}

type policyKey struct {
	account  uint32
	currency string
}
type RulePolicy struct {
	Config RuleConfig
	last   map[policyKey]int64
}

func NewRulePolicy(c RuleConfig) *RulePolicy { return &RulePolicy{c, map[policyKey]int64{}} }
func (s *RulePolicy) Accept(p Probe) bool {
	if !RuleMatch(p, s.Config) {
		return false
	}
	key := policyKey{p.Account, p.Currency}
	if last, ok := s.last[key]; ok && s.Config.CooldownSeconds > 0 && p.Timestamp-last < s.Config.CooldownSeconds {
		return false
	}
	s.last[key] = p.Timestamp
	return true
}
func experimentalCodes(p Probe, name string) []string {
	codes := []string{"EXPERIMENTAL_RULE_" + strings.ToUpper(name)}
	for k := 2; k <= 5; k++ {
		if p.CycleBits&(1<<k) != 0 {
			codes = append(codes, "CYCLE_"+number(k))
		}
	}
	for k := 3; k <= 5; k++ {
		if p.ChainBits&(1<<k) != 0 {
			codes = append(codes, "CHAIN_"+number(k))
		}
	}
	if p.FanIn6 >= 2 {
		codes = append(codes, "FANIN6_"+number(int(p.FanIn6)))
	}
	if p.FanOut24 >= 2 {
		codes = append(codes, "FANOUT24_"+number(int(p.FanOut24)))
	}
	if p.InAmount > 0 {
		codes = append(codes, "FLOW_PRESENT")
	}
	if p.Role == 1 && p.AgeIn > 0 {
		codes = append(codes, "PRIOR_CREDIT_RECENCY")
	}
	return normalizedReasons(codes...)
}

func number(n int) string { return strconv.Itoa(n) }
