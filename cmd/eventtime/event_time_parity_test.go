package main

import (
	"encoding/json"
	"math"
	"os"
	"strings"
	"testing"

	"github.com/dmitryikh/leaves"
)

type eventTimeParityFixture struct {
	LightGBMVersion   string  `json:"lightgbm_version"`
	ModelFormat       string  `json:"model_format"`
	AbsoluteTolerance float64 `json:"absolute_tolerance"`
	Samples           []struct {
		Features          []float64 `json:"features"`
		PythonProbability float64   `json:"python_probability"`
	} `json:"samples"`
}

func TestEventTimeModelMatchesPythonPredictions(t *testing.T) {
	modelPath := "../../event_time/lgbm_model.txt"
	fixturePath := "../../event_time/prediction_parity.json"
	modelBytes, err := os.ReadFile(modelPath)
	if os.IsNotExist(err) {
		t.Skip("event-time model has not been generated yet")
	}
	if err != nil {
		t.Fatalf("read event-time model: %v", err)
	}
	if !strings.Contains(string(modelBytes[:min(len(modelBytes), 128)]), "version=v4") {
		t.Fatal("event-time model is not LightGBM v4 format")
	}
	data, err := os.ReadFile(fixturePath)
	if err != nil {
		t.Fatalf("read event-time Python parity fixture: %v", err)
	}
	var fixture eventTimeParityFixture
	if err := json.Unmarshal(data, &fixture); err != nil {
		t.Fatalf("decode parity fixture: %v", err)
	}
	if fixture.LightGBMVersion != "4.7.0" || fixture.ModelFormat != "v4" {
		t.Fatalf("fixture version/format is %q/%q, want 4.7.0/v4", fixture.LightGBMVersion, fixture.ModelFormat)
	}
	if fixture.AbsoluteTolerance != 1e-12 {
		t.Fatalf("fixture tolerance=%g, want 1e-12", fixture.AbsoluteTolerance)
	}
	model, err := leaves.LGEnsembleFromFile(modelPath, true)
	if err != nil {
		t.Fatalf("load event-time model through Go leaves inference: %v", err)
	}
	if model.NFeatures() != modelFeatureCount || model.NOutputGroups() != 1 {
		t.Fatalf("event-time model shape features=%d groups=%d", model.NFeatures(), model.NOutputGroups())
	}
	maxDelta := 0.0
	for i, sample := range fixture.Samples {
		got, err := predictEventProbability(model, sample.Features)
		if err != nil {
			t.Fatalf("Go prediction for parity sample %d: %v", i, err)
		}
		delta := math.Abs(got - sample.PythonProbability)
		if delta > maxDelta {
			maxDelta = delta
		}
		if delta > fixture.AbsoluteTolerance {
			t.Errorf("sample %d Go %.17g vs Python %.17g, delta %.3g exceeds %.1e", i, got, sample.PythonProbability, delta, fixture.AbsoluteTolerance)
		}
	}
	if len(fixture.Samples) == 0 {
		t.Fatal("parity fixture has no fixed samples")
	}
	t.Logf("compared %d event-time samples; max absolute error %.3g (tolerance %.1e)", len(fixture.Samples), maxDelta, fixture.AbsoluteTolerance)
}
