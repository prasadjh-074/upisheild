package main

import (
	"bytes"
	"encoding/csv"
	"encoding/json"
	"math"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"

	"github.com/dmitryikh/leaves"
	"upishield/internal/lightgbm"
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
		got, err := lightgbm.PredictProbability(model, sample.Features)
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

// Exercise the CSV scoring path with a committed model and independently
// recorded predictions, including an alert exactly at the cutoff.
func TestEventTimeAlertDecisionsMatchPythonFixture(t *testing.T) {
	const tolerance = 1e-12
	model, err := leaves.LGEnsembleFromFile("../streamer/testdata/lgbm_v4_parity.txt", true)
	if err != nil {
		t.Fatal(err)
	}
	data, err := os.ReadFile("../streamer/testdata/lgbm_v4_python_predictions.json")
	if err != nil {
		t.Fatal(err)
	}
	var fixture eventTimeParityFixture
	if err := json.Unmarshal(data, &fixture); err != nil {
		t.Fatal(err)
	}
	header, err := featureHeaders(legacyFeatureSchema)
	if err != nil {
		t.Fatal(err)
	}
	featureRows := [][]string{header}
	mappingRows := [][]string{mappingHeader}
	var expectedRows []int
	var highestProbability float64
	for i, sample := range fixture.Samples {
		index := strconv.Itoa(i)
		timestamp := strconv.Itoa(1_700_000_000 + i)
		amount := strconv.FormatFloat(sample.Features[0], 'f', 2, 64)
		row := []string{timestamp, amount}
		for _, value := range sample.Features[1:] {
			row = append(row, strconv.FormatFloat(value, 'g', -1, 64))
		}
		featureRows = append(featureRows, append(row, "0"))
		mappingRows = append(mappingRows, []string{index, index, timestamp, "1", "2", amount, "0"})
		if sample.PythonProbability >= 0.5 {
			expectedRows = append(expectedRows, i)
		}
		highestProbability = max(highestProbability, sample.PythonProbability)
	}
	if len(expectedRows) != 1 || len(fixture.Samples) <= len(expectedRows) {
		t.Fatal("fixture must contain one alert and at least one below-cutoff row")
	}
	dir := t.TempDir()
	features, mapping := filepath.Join(dir, "features.csv"), filepath.Join(dir, "mapping.csv")
	writeTransactions(t, features, featureRows)
	writeTransactions(t, mapping, mappingRows)

	score := func(threshold float64) [][]string {
		t.Helper()
		var output bytes.Buffer
		writer := csv.NewWriter(&output)
		rows, alerts, _, _, err := scoreAlignedFiles(features, mapping, writer, model, threshold, 86400, 3, manualReviewOnly, legacyFeatureSchema)
		if err != nil {
			t.Fatal(err)
		}
		writer.Flush()
		if err := writer.Error(); err != nil {
			t.Fatal(err)
		}
		records, err := csv.NewReader(&output).ReadAll()
		if err != nil {
			t.Fatal(err)
		}
		if rows != int64(len(fixture.Samples)) || alerts != int64(len(records)) {
			t.Fatalf("rows=%d alerts=%d records=%d", rows, alerts, len(records))
		}
		return records
	}

	records := score(0.5)
	if len(records) != 1 {
		t.Fatalf("got %d alert records, want 1", len(records))
	}
	alert := records[0]
	wantPosition := strconv.Itoa(expectedRows[0])
	if alert[0] != wantPosition || alert[1] != wantPosition {
		t.Fatalf("alert positions=%s/%s, want %s", alert[0], alert[1], wantPosition)
	}
	probability, err := strconv.ParseFloat(alert[6], 64)
	if err != nil || math.Abs(probability-highestProbability) > tolerance {
		t.Fatalf("alert probability=%q, want %.17g", alert[6], highestProbability)
	}
	if alert[8] != "manual_review_candidate" || alert[9] != manualReviewOnly {
		t.Fatalf("unexpected decision or release status: %v", alert[8:])
	}
	if tied := score(probability); len(tied) != 1 || tied[0][1] != wantPosition {
		t.Fatalf("score equal to cutoff must alert, got %v", tied)
	}
	if above := score(math.Nextafter(probability, 1)); len(above) != 0 {
		t.Fatalf("raised cutoff must exclude the highest score, got %v", above)
	}
	t.Logf("source row %s emitted at %.17g and suppressed one ULP above the score", wantPosition, probability)
}
