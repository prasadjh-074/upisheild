package detectors

import (
	"fmt"
	"sort"

	"upishield/internal/graph"
)

const (
	// TemporalPatternWindowSecs bounds a detected structure to one day ending
	// at the newly ingested transaction.
	TemporalPatternWindowSecs int64 = 24 * 60 * 60
	// MaxTemporalPathHops caps reported cycles and forwarding chains at five
	// transactions, including the newly ingested transaction.
	MaxTemporalPathHops = 5
	// MaxTemporalBranching examines at most the 16 newest source-order incoming
	// edges at each account. This deliberately bounds high-fan-in traversal.
	MaxTemporalBranching = 16
	// MaxTemporalSearchWorkPerTransaction caps examined predecessor edges across
	// cycle and chain searches; half the budget is reserved for each search.
	MaxTemporalSearchWorkPerTransaction = 4096
	// FlowAmountAbsoluteTolerance permits a one-cent difference for rounding.
	FlowAmountAbsoluteTolerance = 0.01
	// FlowAmountRelativeTolerance permits up to 2% flow variation for fees or
	// small transfer adjustments; the larger absolute/relative allowance applies.
	FlowAmountRelativeTolerance = 0.02
)

const temporalSearchWorkPerKind = MaxTemporalSearchWorkPerTransaction / 2

// TemporalSearchStats measures bounded traversal work. Rejection counts are
// failed predecessor-edge extensions, each of which prunes a candidate path.
type TemporalSearchStats struct {
	SearchesPerformed        uint64 `json:"searches_performed"`
	EdgesExamined            uint64 `json:"edges_examined"`
	BranchingLimitHits       uint64 `json:"branching_limit_hits"`
	WorkBudgetExhaustions    uint64 `json:"work_budget_exhaustions"`
	PathsRejectedByTimestamp uint64 `json:"paths_rejected_by_timestamp"`
	PathsRejectedByAmount    uint64 `json:"paths_rejected_by_amount_conservation"`
	PathsRejectedByCurrency  uint64 `json:"paths_rejected_by_incomplete_currency_side"`
}

type temporalSearchBudget struct {
	remaining int
	stats     *TemporalSearchStats
	exhausted bool
	window    int64
}

// DetectTemporalPatterns searches backward from the newly ingested transaction
// for bounded, time-increasing cycles and forwarding chains. The graph provides
// only active-window edges in reverse source order. Codes are unique and sorted
// lexicographically for stable output.
func DetectTemporalPatterns(g *graph.SlidingGraph, tx graph.CompactTx) []string {
	codes, _ := DetectTemporalPatternsWithStats(g, tx)
	return codes
}

// DetectTemporalPatternsWithStats is DetectTemporalPatterns with per-event
// bounded-search counters for replay summaries.
func DetectTemporalPatternsWithStats(g *graph.SlidingGraph, tx graph.CompactTx) ([]string, TemporalSearchStats) {
	return DetectTemporalPatternsWithWindowAndStats(g, tx, TemporalPatternWindowSecs)
}

// DetectTemporalPatternsWithWindow searches using an explicit time window.
// It is intended for offline sensitivity studies; production callers should
// continue to use DetectTemporalPatterns and retain the 24-hour default.
func DetectTemporalPatternsWithWindow(g *graph.SlidingGraph, tx graph.CompactTx, windowSeconds int64) []string {
	codes, _ := DetectTemporalPatternsWithWindowAndStats(g, tx, windowSeconds)
	return codes
}

// DetectTemporalPatternsWithWindowAndStats is the configurable-window variant
// of DetectTemporalPatternsWithStats. Search limits, branching cap, and flow
// tolerances remain unchanged.
func DetectTemporalPatternsWithWindowAndStats(g *graph.SlidingGraph, tx graph.CompactTx, windowSeconds int64) ([]string, TemporalSearchStats) {
	if g == nil || tx.OmitIncoming || tx.OmitOutgoing || tx.Amount <= 0 || tx.IncomingAmount() <= 0 {
		return nil, TemporalSearchStats{}
	}
	if windowSeconds <= 0 {
		return nil, TemporalSearchStats{}
	}
	stats := TemporalSearchStats{SearchesPerformed: 2}
	cycleBudget := temporalSearchBudget{remaining: temporalSearchWorkPerKind, stats: &stats, window: windowSeconds}
	chainBudget := temporalSearchBudget{remaining: temporalSearchWorkPerKind, stats: &stats, window: windowSeconds}
	codes := make(map[string]struct{})
	for _, code := range detectCycles(g, tx, &cycleBudget) {
		codes[code] = struct{}{}
	}
	for _, code := range detectChains(g, tx, &chainBudget) {
		codes[code] = struct{}{}
	}
	result := make([]string, 0, len(codes))
	for code := range codes {
		result = append(result, code)
	}
	sort.Strings(result)
	return result, stats
}

func (budget *temporalSearchBudget) markExhausted() {
	if !budget.exhausted {
		budget.exhausted = true
		budget.stats.WorkBudgetExhaustions++
	}
}

func (budget *temporalSearchBudget) fits(previous graph.CompactTx, nextTimestamp int64, nextAmount float64, newestTimestamp int64) bool {
	budget.stats.EdgesExamined++
	windowStart := newestTimestamp - budget.window
	if previous.OmitIncoming || previous.OmitOutgoing {
		budget.stats.PathsRejectedByCurrency++
		return false
	}
	if previous.Timestamp >= nextTimestamp || previous.Timestamp < windowStart {
		budget.stats.PathsRejectedByTimestamp++
		return false
	}
	if previous.Amount <= 0 || previous.IncomingAmount() <= 0 || !flowAmountsMatch(previous.IncomingAmount(), nextAmount) {
		budget.stats.PathsRejectedByAmount++
		return false
	}
	return true
}

func (budget *temporalSearchBudget) beforeWork(current uint32, g *graph.SlidingGraph) []graph.CompactTx {
	candidates, overflow := g.RecentIncomingWithOverflow(current, MaxTemporalBranching)
	if overflow {
		budget.stats.BranchingLimitHits++
	}
	if budget.remaining <= 0 {
		if len(candidates) > 0 {
			budget.markExhausted()
		}
		return nil
	}
	return candidates
}

func detectCycles(g *graph.SlidingGraph, tx graph.CompactTx, budget *temporalSearchBudget) []string {
	found := make(map[string]struct{})
	visited := map[uint32]struct{}{tx.FromID: {}}
	var walk func(current uint32, nextTimestamp int64, nextAmount float64, predecessorHops int)
	walk = func(current uint32, nextTimestamp int64, nextAmount float64, predecessorHops int) {
		if predecessorHops >= MaxTemporalPathHops-1 {
			return
		}
		candidates := budget.beforeWork(current, g)
		for _, previous := range candidates {
			if budget.remaining <= 0 {
				budget.markExhausted()
				return
			}
			budget.remaining--
			if !budget.fits(previous, nextTimestamp, nextAmount, tx.Timestamp) {
				continue
			}
			hops := predecessorHops + 1
			if previous.FromID == tx.ToID {
				if hops >= 1 {
					found[fmt.Sprintf("CYCLE_%d", hops+1)] = struct{}{}
				}
				continue
			}
			if _, exists := visited[previous.FromID]; exists {
				continue
			}
			visited[previous.FromID] = struct{}{}
			walk(previous.FromID, previous.Timestamp, previous.Amount, hops)
			delete(visited, previous.FromID)
		}
	}
	walk(tx.FromID, tx.Timestamp, tx.Amount, 0)
	return mapKeys(found)
}

func detectChains(g *graph.SlidingGraph, tx graph.CompactTx, budget *temporalSearchBudget) []string {
	found := make(map[string]struct{})
	visited := map[uint32]struct{}{tx.FromID: {}, tx.ToID: {}}
	var walk func(current uint32, nextTimestamp int64, nextAmount float64, predecessorHops int)
	walk = func(current uint32, nextTimestamp int64, nextAmount float64, predecessorHops int) {
		// One additional predecessor is searched to distinguish a maximal
		// five-hop chain from the tail of a longer chain. Longer chains are not
		// reported as shorter bounded chains.
		if predecessorHops >= MaxTemporalPathHops {
			return
		}
		candidates := budget.beforeWork(current, g)
		if budget.remaining <= 0 && len(candidates) == 0 {
			return
		}
		extended := false
		complete := true
		for _, previous := range candidates {
			if budget.remaining <= 0 {
				budget.markExhausted()
				complete = false
				break
			}
			budget.remaining--
			if !budget.fits(previous, nextTimestamp, nextAmount, tx.Timestamp) {
				continue
			}
			if _, exists := visited[previous.FromID]; exists {
				continue
			}
			extended = true
			visited[previous.FromID] = struct{}{}
			walk(previous.FromID, previous.Timestamp, previous.Amount, predecessorHops+1)
			delete(visited, previous.FromID)
		}
		if complete && !extended && predecessorHops >= 2 {
			found[fmt.Sprintf("CHAIN_%d", predecessorHops+1)] = struct{}{}
		}
	}
	walk(tx.FromID, tx.Timestamp, tx.Amount, 0)
	return mapKeys(found)
}

func flowAmountsMatch(left, right float64) bool {
	difference := left - right
	if difference < 0 {
		difference = -difference
	}
	leftMagnitude, rightMagnitude := left, right
	if leftMagnitude < 0 {
		leftMagnitude = -leftMagnitude
	}
	if rightMagnitude < 0 {
		rightMagnitude = -rightMagnitude
	}
	if rightMagnitude > leftMagnitude {
		leftMagnitude = rightMagnitude
	}
	allowed := FlowAmountAbsoluteTolerance
	if relative := leftMagnitude * FlowAmountRelativeTolerance; relative > allowed {
		allowed = relative
	}
	return difference <= allowed
}

func mapKeys(values map[string]struct{}) []string {
	result := make([]string, 0, len(values))
	for value := range values {
		result = append(result, value)
	}
	return result
}
