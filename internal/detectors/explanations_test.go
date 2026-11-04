package detectors

import (
	"reflect"
	"testing"

	"upishield/internal/graph"
)

func TestExplainMLCandidateUsesObservableConditionsAndStableCodes(t *testing.T) {
	features := []float64{250, 6000, 5400, 3, 4, 0.9, 30, 100, 50, 3, 3, 1}
	sender := &graph.AccountNode{InDegree: 3, OutDegree: 4}
	receiver := &graph.AccountNode{InDegree: 3, OutDegree: 3}
	got := ExplainMLCandidate(features, sender, receiver, []string{"CHAIN_3", "CYCLE_3", "CYCLE_3", "INVALID"})
	want := []string{"CHAIN_3", "CYCLE_3", "ML_HIGH_IN_DEGREE", "ML_HIGH_OUT_DEGREE", "ML_HIGH_PASSTHROUGH", "ML_RAPID_DRAIN", "ML_RULE_HIT"}
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("explanation codes=%v, want %v", got, want)
	}
	if !reflect.DeepEqual(got, ExplainMLCandidate(features, sender, receiver, []string{"CHAIN_3", "CYCLE_3", "CYCLE_3", "INVALID"})) {
		t.Fatal("same features and graph state did not produce deterministic explanations")
	}
}

func TestExplainMLCandidateRejectsWrongFeatureShape(t *testing.T) {
	if got := ExplainMLCandidate(make([]float64, 11), &graph.AccountNode{}, &graph.AccountNode{}, nil); len(got) != 0 {
		t.Fatalf("wrong feature shape produced explanations %v", got)
	}
}
