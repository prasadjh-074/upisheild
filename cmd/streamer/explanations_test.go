package main

import (
	"reflect"
	"strings"
	"testing"

	"upishield/internal/graph"
)

func TestMLPositiveCandidateGetsDeterministicBehaviorReasons(t *testing.T) {
	g := graph.NewSlidingGraph(32, 86400)
	g.Ingest(graph.CompactTx{Timestamp: 100, FromID: 1, ToID: 2, Amount: 100})
	g.Ingest(graph.CompactTx{Timestamp: 110, FromID: 2, ToID: 3, Amount: 100})
	tx := graph.CompactTx{Timestamp: 120, FromID: 3, ToID: 4, Amount: 100}
	g.Ingest(tx)
	features := []float64{100, 6000, 5400, 3, 3, 0.9, 30, 100, 50, 3, 3, 1}
	sender := &graph.AccountNode{InDegree: 3, OutDegree: 3}
	receiver := &graph.AccountNode{InDegree: 3, OutDegree: 3}

	first, candidate := buildMLAlert(tx, 0.95, 0.90, features, sender, receiver, g, manualReviewOnly)
	if !candidate {
		t.Fatal("ML-positive transaction was not emitted as a candidate")
	}
	second, _ := buildMLAlert(tx, 0.95, 0.90, features, sender, receiver, g, manualReviewOnly)
	if !reflect.DeepEqual(first, second) {
		t.Fatalf("candidate explanations were nondeterministic: first=%+v second=%+v", first, second)
	}
	for _, code := range []string{"CHAIN_3", "ML_HIGH_IN_DEGREE", "ML_HIGH_OUT_DEGREE", "ML_HIGH_PASSTHROUGH", "ML_RAPID_DRAIN", "ML_RULE_HIT"} {
		if !strings.Contains(first.Reasons, code) {
			t.Errorf("candidate reasons %q do not include %q", first.Reasons, code)
		}
	}
	if first.Decision != "manual_review_candidate" || first.ReleaseStatus != manualReviewOnly {
		t.Fatalf("candidate did not preserve the manual-review release guard: %+v", first)
	}
	parts := strings.Split(first.Reasons, ",")
	for i := 1; i < len(parts); i++ {
		if parts[i-1] > parts[i] {
			t.Fatalf("reason codes are not sorted: %v", parts)
		}
	}
}

func TestRulePatternAloneBelowThresholdDoesNotCreateAlert(t *testing.T) {
	g := graph.NewSlidingGraph(16, 86400)
	g.Ingest(graph.CompactTx{Timestamp: 100, FromID: 1, ToID: 2, Amount: 100})
	tx := graph.CompactTx{Timestamp: 110, FromID: 2, ToID: 3, Amount: 100}
	g.Ingest(tx)
	features := []float64{100, 6000, 5400, 3, 3, 0.9, 30, 100, 50, 3, 3, 1}
	sender := &graph.AccountNode{InDegree: 3, OutDegree: 3}
	receiver := &graph.AccountNode{InDegree: 3, OutDegree: 3}

	alert, candidate := buildMLAlert(tx, 0.89, 0.90, features, sender, receiver, g, manualReviewOnly)
	if candidate {
		t.Fatalf("rule hit produced an alert below the ML threshold: %+v", alert)
	}
}
