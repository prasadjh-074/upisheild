package main

import (
	"encoding/csv"
	"encoding/json"
	"math"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"

	"github.com/dmitryikh/leaves"
	"upishield/internal/detectors"
	"upishield/internal/lightgbm"
)

func writeTestCSV(t *testing.T, path string, rows [][]string) {
	t.Helper()
	file, err := os.Create(path)
	if err != nil {
		t.Fatalf("create test CSV %q: %v", path, err)
	}
	writer := csv.NewWriter(file)
	for _, row := range rows {
		if err := writer.Write(row); err != nil {
			_ = file.Close()
			t.Fatalf("write test CSV %q: %v", path, err)
		}
	}
	writer.Flush()
	if err := writer.Error(); err != nil {
		_ = file.Close()
		t.Fatalf("flush test CSV %q: %v", path, err)
	}
	if err := file.Close(); err != nil {
		t.Fatalf("close test CSV %q: %v", path, err)
	}
}

func TestPrecomputedScoringMatchesExistingInferencePath(t *testing.T) {
	model, err := leaves.LGEnsembleFromFile("testdata/lgbm_v4_parity.txt", true)
	if err != nil {
		t.Fatalf("load parity model: %v", err)
	}
	fixtureBytes, err := os.ReadFile("testdata/lgbm_v4_python_predictions.json")
	if err != nil {
		t.Fatalf("read fixed inference samples: %v", err)
	}
	var fixture pythonPredictionFixture
	if err := json.Unmarshal(fixtureBytes, &fixture); err != nil {
		t.Fatalf("decode fixed inference samples: %v", err)
	}

	dir := t.TempDir()
	transactionPath := filepath.Join(dir, "transactions.csv")
	featurePath := filepath.Join(dir, "features.csv")
	alertsPath := filepath.Join(dir, "alerts.csv")
	transactionRows := [][]string{{"timestamp", "from_id", "to_id", "amount", "is_laundering"}}
	featureRows := [][]string{detectors.GetFeatureHeaders()}
	baselineProbabilities := make([]float64, 0, len(fixture.Samples))
	modelFeatures := make([]float64, modelFeatureCount)
	minProbability, maxProbability := math.Inf(1), math.Inf(-1)

	for i, sample := range fixture.Samples {
		values := append([]float64(nil), sample.Features...)
		amountText := strconv.FormatFloat(values[0], 'f', 2, 64)
		amount, err := strconv.ParseFloat(amountText, 64)
		if err != nil {
			t.Fatalf("parse fixed transaction amount: %v", err)
		}
		values[0] = amount
		values[modelFeatureCount-1] = float64(i % 2) // Rule_Hit is a binary feature.
		timestamp := strconv.FormatInt(1_700_000_000+int64(i), 10)
		label := strconv.Itoa(i % 2)
		featureRow := []string{timestamp}
		for featureIndex, value := range values {
			if featureIndex == 0 {
				featureRow = append(featureRow, amountText)
			} else {
				featureRow = append(featureRow, strconv.FormatFloat(value, 'f', -1, 64))
			}
		}
		featureRow = append(featureRow, label)
		featureRows = append(featureRows, featureRow)
		transactionRows = append(transactionRows, []string{timestamp, strconv.Itoa(1000 + i), strconv.Itoa(2000 + i), amountText, label})

		if err := parseModelFeatures(featureRow[:modelFeatureCount+1], modelFeatures); err != nil {
			t.Fatalf("parse existing inference features for sample %d: %v", i, err)
		}
		probability, err := lightgbm.PredictProbability(model, modelFeatures)
		if err != nil {
			t.Fatalf("existing inference path for sample %d: %v", i, err)
		}
		baselineProbabilities = append(baselineProbabilities, probability)
		minProbability = math.Min(minProbability, probability)
		maxProbability = math.Max(maxProbability, probability)
	}
	if len(baselineProbabilities) < 2 || minProbability >= maxProbability {
		t.Fatal("fixed samples must cover more than one probability")
	}
	threshold := (minProbability + maxProbability) / 2
	writeTestCSV(t, transactionPath, transactionRows)
	writeTestCSV(t, featurePath, featureRows)

	result, err := scorePrecomputedFiles(transactionPath, featurePath, alertsPath, model, threshold, manualReviewOnly)
	if err != nil {
		t.Fatalf("score fixed precomputed rows: %v", err)
	}
	if result.RowsAligned != int64(len(fixture.Samples)) {
		t.Fatalf("aligned %d rows, want %d", result.RowsAligned, len(fixture.Samples))
	}
	if result.FeatureHashBefore == "" || result.FeatureHashBefore != result.FeatureHashAfter {
		t.Fatalf("feature hash changed during scoring: before=%q after=%q", result.FeatureHashBefore, result.FeatureHashAfter)
	}

	alertsFile, err := os.Open(alertsPath)
	if err != nil {
		t.Fatalf("open scoring-only alerts: %v", err)
	}
	defer alertsFile.Close()
	alertsReader := csv.NewReader(alertsFile)
	header, err := alertsReader.Read()
	if err != nil {
		t.Fatalf("read scoring-only alerts header: %v", err)
	}
	if !sameStrings(header, []string{"SourceRowPosition", "Timestamp", "FromID", "ToID", "Amount", "Probability", "Reasons", "Decision", "ReleaseStatus"}) {
		t.Fatalf("unexpected scoring-only alerts header: %v", header)
	}

	expectedAlerts := int64(0)
	for i := range fixture.Samples {
		featureRow := featureRows[i+1]
		probability, isAlert, err := scorePrecomputedFeatureRow(model, featureRow, threshold, modelFeatures)
		if err != nil {
			t.Fatalf("score-only feature row %d: %v", i, err)
		}
		if delta := math.Abs(probability - baselineProbabilities[i]); delta > lightGBMPredictionTolerance {
			t.Errorf("row %d: precomputed probability %.17g differs from existing path %.17g by %.3g", i, probability, baselineProbabilities[i], delta)
		}
		if isAlert != (baselineProbabilities[i] >= threshold) {
			t.Errorf("row %d: scoring-only alert=%t, existing inference alert=%t", i, isAlert, baselineProbabilities[i] >= threshold)
		}
		if isAlert {
			expectedAlerts++
			alertRow, err := alertsReader.Read()
			if err != nil {
				t.Fatalf("read alert for source row %d: %v", i, err)
			}
			if alertRow[0] != strconv.Itoa(i) {
				t.Errorf("alert source position=%q, want %d", alertRow[0], i)
			}
			alertProbability, err := strconv.ParseFloat(alertRow[5], 64)
			if err != nil || math.Abs(alertProbability-baselineProbabilities[i]) > lightGBMPredictionTolerance {
				t.Errorf("alert row %d probability=%q, want %.17g", i, alertRow[5], baselineProbabilities[i])
			}
			if alertRow[7] != "manual_review_candidate" || alertRow[8] != manualReviewOnly {
				t.Errorf("alert row %d was not marked manual review only: decision=%q status=%q", i, alertRow[7], alertRow[8])
			}
		}
	}
	if result.Alerts != expectedAlerts {
		t.Fatalf("scoring-only emitted %d alerts, want %d", result.Alerts, expectedAlerts)
	}
	if _, err := alertsReader.Read(); err == nil {
		t.Fatal("alerts output contains unexpected extra rows")
	}
}

func TestPrecomputedScoringRejectsRowCountMismatch(t *testing.T) {
	model, err := leaves.LGEnsembleFromFile("testdata/lgbm_v4_parity.txt", true)
	if err != nil {
		t.Fatalf("load parity model: %v", err)
	}
	dir := t.TempDir()
	transactionPath := filepath.Join(dir, "transactions.csv")
	featurePath := filepath.Join(dir, "features.csv")
	alertsPath := filepath.Join(dir, "alerts.csv")
	transactionRow := []string{"1661991600", "1", "2", "3697.34", "0"}
	featureRow := []string{"1661991600", "3697.34", "0", "0", "0", "0", "0", "999999", "0", "0", "0", "0", "0", "0"}
	writeTestCSV(t, transactionPath, [][]string{{"timestamp", "from_id", "to_id", "amount", "is_laundering"}, transactionRow})
	writeTestCSV(t, featurePath, [][]string{detectors.GetFeatureHeaders(), featureRow, featureRow})

	_, err = scorePrecomputedFiles(transactionPath, featurePath, alertsPath, model, 0.5, manualReviewOnly)
	if err == nil || !strings.Contains(err.Error(), "row count mismatch") {
		t.Fatalf("expected row count mismatch error, got %v", err)
	}
	if _, statErr := os.Stat(alertsPath); !os.IsNotExist(statErr) {
		t.Fatalf("scoring failure should not commit a partial alerts file; stat error=%v", statErr)
	}
}
