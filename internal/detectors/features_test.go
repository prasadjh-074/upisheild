package detectors

import (
	"testing"

	"upishield/internal/graph"
)

func TestExtractFeaturesPreservesModelEdgeCountMeaning(t *testing.T) {
	g := graph.NewSlidingGraph(8, 86400)
	g.Ingest(graph.CompactTx{Timestamp: 100, FromID: 1, ToID: 2, Amount: 10})
	tx := graph.CompactTx{Timestamp: 110, FromID: 1, ToID: 2, Amount: 20}
	g.Ingest(tx)
	features := ExtractFeatures(tx, &g.Nodes[1], &g.Nodes[2])
	if len(features) != 13 {
		t.Fatalf("extractor returned %d values, want timestamp + 12 model features", len(features))
	}
	if features[4] != "0" || features[5] != "2" || features[10] != "2" || features[11] != "0" {
		t.Fatalf("repeated edges changed the historical model degree fields: %v", features)
	}
	if g.Nodes[1].OutDegree != 1 || g.Nodes[2].InDegree != 1 {
		t.Fatalf("unique graph degrees sender=%d receiver=%d, want 1 each", g.Nodes[1].OutDegree, g.Nodes[2].InDegree)
	}
}
