package detectors

import (
	"reflect"
	"testing"

	"upishield/internal/graph"
)

func temporalCodes(t *testing.T, earlier []graph.CompactTx, current graph.CompactTx) []string {
	t.Helper()
	g := graph.NewSlidingGraph(128, 7*24*60*60)
	for _, tx := range earlier {
		g.Ingest(tx)
	}
	g.Ingest(current)
	return DetectTemporalPatterns(g, current)
}

func hasCode(codes []string, expected string) bool {
	for _, code := range codes {
		if code == expected {
			return true
		}
	}
	return false
}

func TestDetectThreeHopCycle(t *testing.T) {
	codes := temporalCodes(t, []graph.CompactTx{
		{Timestamp: 100, FromID: 1, ToID: 2, Amount: 100},
		{Timestamp: 110, FromID: 2, ToID: 3, Amount: 100.5},
	}, graph.CompactTx{Timestamp: 120, FromID: 3, ToID: 1, Amount: 100})
	if !hasCode(codes, "CYCLE_3") {
		t.Fatalf("codes=%v, want CYCLE_3", codes)
	}
}

func TestDetectFiveHopCycle(t *testing.T) {
	codes := temporalCodes(t, []graph.CompactTx{
		{Timestamp: 100, FromID: 1, ToID: 2, Amount: 50},
		{Timestamp: 110, FromID: 2, ToID: 3, Amount: 50},
		{Timestamp: 120, FromID: 3, ToID: 4, Amount: 50},
		{Timestamp: 130, FromID: 4, ToID: 5, Amount: 50},
	}, graph.CompactTx{Timestamp: 140, FromID: 5, ToID: 1, Amount: 50})
	if !hasCode(codes, "CYCLE_5") {
		t.Fatalf("codes=%v, want CYCLE_5", codes)
	}
}

func TestDetectForwardingChain(t *testing.T) {
	codes := temporalCodes(t, []graph.CompactTx{
		{Timestamp: 100, FromID: 1, ToID: 2, Amount: 200},
		{Timestamp: 110, FromID: 2, ToID: 3, Amount: 201},
	}, graph.CompactTx{Timestamp: 120, FromID: 3, ToID: 4, Amount: 200})
	if !hasCode(codes, "CHAIN_3") {
		t.Fatalf("codes=%v, want CHAIN_3", codes)
	}
}

func TestTemporalPatternsRejectNonIncreasingTimestamps(t *testing.T) {
	codes := temporalCodes(t, []graph.CompactTx{
		{Timestamp: 100, FromID: 1, ToID: 2, Amount: 100},
		{Timestamp: 90, FromID: 2, ToID: 3, Amount: 100},
	}, graph.CompactTx{Timestamp: 120, FromID: 3, ToID: 4, Amount: 100})
	if len(codes) != 0 {
		t.Fatalf("non-increasing timestamps produced codes %v", codes)
	}
}

func TestTemporalPatternsRejectPathsOutsideWindow(t *testing.T) {
	codes := temporalCodes(t, []graph.CompactTx{
		{Timestamp: 10, FromID: 1, ToID: 2, Amount: 100},
		{Timestamp: 20, FromID: 2, ToID: 3, Amount: 100},
	}, graph.CompactTx{Timestamp: TemporalPatternWindowSecs + 11, FromID: 3, ToID: 4, Amount: 100})
	if len(codes) != 0 {
		t.Fatalf("out-of-window path produced codes %v", codes)
	}
}

func TestConfigurableWindowFindsPathBetweenOneAndSevenDays(t *testing.T) {
	const day = int64(24 * 60 * 60)
	g := graph.NewSlidingGraph(16, 7*day)
	g.Ingest(graph.CompactTx{Timestamp: 100, FromID: 1, ToID: 2, Amount: 100})
	g.Ingest(graph.CompactTx{Timestamp: 100 + 2*day, FromID: 2, ToID: 3, Amount: 100})
	current := graph.CompactTx{Timestamp: 100 + 3*day, FromID: 3, ToID: 4, Amount: 100}

	defaultCodes := DetectTemporalPatterns(g, current)
	dayCodes := DetectTemporalPatternsWithWindow(g, current, day)
	weekCodes := DetectTemporalPatternsWithWindow(g, current, 7*day)
	if len(defaultCodes) != 0 || len(dayCodes) != 0 {
		t.Fatalf("path outside 24h window produced codes: default=%v one_day=%v", defaultCodes, dayCodes)
	}
	if !hasCode(weekCodes, "CHAIN_3") {
		t.Fatalf("seven-day window missed valid three-hop chain: %v", weekCodes)
	}
}

func TestDefaultTemporalWindowMatchesExplicit24Hours(t *testing.T) {
	g := graph.NewSlidingGraph(16, 7*TemporalPatternWindowSecs)
	g.Ingest(graph.CompactTx{Timestamp: 100, FromID: 1, ToID: 2, Amount: 100})
	g.Ingest(graph.CompactTx{Timestamp: 110, FromID: 2, ToID: 3, Amount: 100})
	current := graph.CompactTx{Timestamp: 120, FromID: 3, ToID: 4, Amount: 100}
	defaultCodes := DetectTemporalPatterns(g, current)
	explicitCodes := DetectTemporalPatternsWithWindow(g, current, TemporalPatternWindowSecs)
	if !reflect.DeepEqual(defaultCodes, explicitCodes) {
		t.Fatalf("default 24h codes=%v differ from explicit 24h codes=%v", defaultCodes, explicitCodes)
	}
}

func TestTemporalPatternsRejectBrokenFlowConservation(t *testing.T) {
	codes := temporalCodes(t, []graph.CompactTx{
		{Timestamp: 100, FromID: 1, ToID: 2, Amount: 100},
		{Timestamp: 110, FromID: 2, ToID: 3, Amount: 200},
	}, graph.CompactTx{Timestamp: 120, FromID: 3, ToID: 1, Amount: 100})
	if len(codes) != 0 {
		t.Fatalf("broken flow conservation produced codes %v", codes)
	}
}

func TestTemporalPatternsDoNotReportChainsLongerThanFiveHops(t *testing.T) {
	earlier := []graph.CompactTx{
		{Timestamp: 10, FromID: 1, ToID: 2, Amount: 10},
		{Timestamp: 20, FromID: 2, ToID: 3, Amount: 10},
		{Timestamp: 30, FromID: 3, ToID: 4, Amount: 10},
		{Timestamp: 40, FromID: 4, ToID: 5, Amount: 10},
		{Timestamp: 50, FromID: 5, ToID: 6, Amount: 10},
	}
	codes := temporalCodes(t, earlier, graph.CompactTx{Timestamp: 60, FromID: 6, ToID: 7, Amount: 10})
	if len(codes) != 0 {
		t.Fatalf("six-hop forwarding chain produced codes %v", codes)
	}
}

func TestTemporalReasonCodesAreUniqueSortedAndDeterministic(t *testing.T) {
	earlier := []graph.CompactTx{
		{Timestamp: 10, FromID: 99, ToID: 1, Amount: 25},
		{Timestamp: 11, FromID: 1, ToID: 50, Amount: 25},
		{Timestamp: 12, FromID: 99, ToID: 2, Amount: 25},
		{Timestamp: 13, FromID: 2, ToID: 50, Amount: 25},
	}
	current := graph.CompactTx{Timestamp: 14, FromID: 50, ToID: 99, Amount: 25}
	first := temporalCodes(t, earlier, current)
	second := temporalCodes(t, earlier, current)
	if !reflect.DeepEqual(first, second) {
		t.Fatalf("nondeterministic codes: first=%v second=%v", first, second)
	}
	if len(first) != 1 || first[0] != "CYCLE_3" {
		t.Fatalf("duplicate or unexpected codes: %v", first)
	}
	for i := 1; i < len(first); i++ {
		if first[i-1] > first[i] {
			t.Fatalf("codes are not sorted: %v", first)
		}
	}
}

func TestTemporalSearchStatsCountTimestampAndAmountRejections(t *testing.T) {
	g := graph.NewSlidingGraph(16, 100000)
	g.Ingest(graph.CompactTx{Timestamp: 110, FromID: 1, ToID: 10, Amount: 100})
	g.Ingest(graph.CompactTx{Timestamp: 90, FromID: 2, ToID: 10, Amount: 200})
	_, stats := DetectTemporalPatternsWithStats(g, graph.CompactTx{Timestamp: 100, FromID: 10, ToID: 11, Amount: 100})
	if stats.SearchesPerformed != 2 {
		t.Fatalf("searches performed=%d, want cycle and chain searches", stats.SearchesPerformed)
	}
	if stats.EdgesExamined == 0 || stats.PathsRejectedByTimestamp == 0 || stats.PathsRejectedByAmount == 0 {
		t.Fatalf("expected measured edge and path rejections, got %+v", stats)
	}
}

func TestTemporalSearchStatsReportWorkBudgetExhaustion(t *testing.T) {
	const fan = 16
	const root = uint32(0)
	const pStart = uint32(1)
	const qStart = uint32(17)
	const rStart = uint32(273)
	g := graph.NewSlidingGraph(5000, 86400)
	// Build a layered 16-way predecessor graph. The bounded walk encounters
	// many more than 2,048 predecessor edges in each search kind.
	for q := 0; q < fan*fan; q++ {
		for r := 0; r < fan; r++ {
			g.Ingest(graph.CompactTx{Timestamp: 10, FromID: rStart + uint32(q*fan+r), ToID: qStart + uint32(q), Amount: 100})
		}
	}
	for p := 0; p < fan; p++ {
		for q := 0; q < fan; q++ {
			g.Ingest(graph.CompactTx{Timestamp: 20, FromID: qStart + uint32(p*fan+q), ToID: pStart + uint32(p), Amount: 100})
		}
		g.Ingest(graph.CompactTx{Timestamp: 30, FromID: pStart + uint32(p), ToID: root, Amount: 100})
	}
	_, stats := DetectTemporalPatternsWithStats(g, graph.CompactTx{Timestamp: 40, FromID: root, ToID: 4999, Amount: 100})
	if stats.WorkBudgetExhaustions == 0 {
		t.Fatalf("work budget did not report exhaustion: %+v", stats)
	}
	if stats.EdgesExamined > MaxTemporalSearchWorkPerTransaction {
		t.Fatalf("examined %d edges, exceeding cap %d", stats.EdgesExamined, MaxTemporalSearchWorkPerTransaction)
	}
}

func BenchmarkTemporalPatternSearchBounded(b *testing.B) {
	const fan = 16
	const root = uint32(0)
	const pStart = uint32(1)
	const qStart = uint32(17)
	const rStart = uint32(273)
	g := graph.NewSlidingGraph(5000, 86400)
	for q := 0; q < fan*fan; q++ {
		for r := 0; r < fan; r++ {
			g.Ingest(graph.CompactTx{Timestamp: 10, FromID: rStart + uint32(q*fan+r), ToID: qStart + uint32(q), Amount: 100})
		}
	}
	for p := 0; p < fan; p++ {
		for q := 0; q < fan; q++ {
			g.Ingest(graph.CompactTx{Timestamp: 20, FromID: qStart + uint32(p*fan+q), ToID: pStart + uint32(p), Amount: 100})
		}
		g.Ingest(graph.CompactTx{Timestamp: 30, FromID: pStart + uint32(p), ToID: root, Amount: 100})
	}
	current := graph.CompactTx{Timestamp: 40, FromID: root, ToID: 4999, Amount: 100}
	b.ReportAllocs()
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		_, stats := DetectTemporalPatternsWithStats(g, current)
		if stats.EdgesExamined > MaxTemporalSearchWorkPerTransaction {
			b.Fatalf("search examined %d edges, over cap %d", stats.EdgesExamined, MaxTemporalSearchWorkPerTransaction)
		}
	}
}
