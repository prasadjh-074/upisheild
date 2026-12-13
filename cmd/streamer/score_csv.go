package main

import (
	"bufio"
	"encoding/csv"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strconv"
	"time"

	"github.com/dmitryikh/leaves"
	"upishield/internal/detectors"
	"upishield/internal/lightgbm"
)

type PrecomputedScoreResult struct {
	RowsAligned       int64
	Alerts            int64
	FeatureHashBefore string
	FeatureHashAfter  string
}

func scorePrecomputedFeatureRow(model *leaves.Ensemble, feature []string, threshold float64, modelFeatures []float64) (float64, bool, error) {
	if len(feature) != modelFeatureCount+2 {
		return 0, false, fmt.Errorf("feature row has %d columns, want %d", len(feature), modelFeatureCount+2)
	}
	if err := parseModelFeatures(feature[:modelFeatureCount+1], modelFeatures); err != nil {
		return 0, false, err
	}
	probability, err := lightgbm.PredictProbability(model, modelFeatures)
	if err != nil {
		return 0, false, err
	}
	return probability, probability >= threshold, nil
}

// scorePrecomputedFiles reads complete transaction and feature files in lockstep.
// It never constructs graph state and never writes feature data.
func scorePrecomputedFiles(transactionPath, featurePath, alertsPath string, model *leaves.Ensemble, threshold float64, releaseStatus string) (result PrecomputedScoreResult, err error) {
	protected := []string{transactionPath, featurePath, "ml_alerts.csv"}
	for _, path := range protected {
		if absolutePath(alertsPath) == absolutePath(path) {
			return result, fmt.Errorf("refusing to overwrite protected file %q", path)
		}
	}
	result.FeatureHashBefore, err = sha256File(featurePath)
	if err != nil {
		return result, fmt.Errorf("hash feature file before scoring: %w", err)
	}

	transactionFile, err := os.Open(transactionPath)
	if err != nil {
		return result, fmt.Errorf("open transaction CSV %q: %w", transactionPath, err)
	}
	defer transactionFile.Close()
	featureFile, err := os.Open(featurePath)
	if err != nil {
		return result, fmt.Errorf("open feature CSV %q: %w", featurePath, err)
	}
	defer featureFile.Close()
	transactionReader := csv.NewReader(bufio.NewReaderSize(transactionFile, 4*1024*1024))
	featureReader := csv.NewReader(bufio.NewReaderSize(featureFile, 4*1024*1024))
	transactionHeader, err := transactionReader.Read()
	if err != nil {
		return result, fmt.Errorf("read transaction CSV header: %w", err)
	}
	if !sameStrings(transactionHeader, []string{"timestamp", "from_id", "to_id", "amount", "is_laundering"}) {
		return result, fmt.Errorf("unexpected transaction CSV header: %v", transactionHeader)
	}
	featureHeader, err := featureReader.Read()
	if err != nil {
		return result, fmt.Errorf("read feature CSV header: %w", err)
	}
	if !sameStrings(featureHeader, detectors.GetFeatureHeaders()) {
		return result, fmt.Errorf("unexpected feature CSV header: %v", featureHeader)
	}

	outputDir := filepath.Dir(alertsPath)
	if outputDir == "" {
		outputDir = "."
	}
	tempFile, err := os.CreateTemp(outputDir, ".ml-alerts-v4-source-order-*.tmp")
	if err != nil {
		return result, fmt.Errorf("create temporary alerts CSV: %w", err)
	}
	tempPath := tempFile.Name()
	committed := false
	defer func() {
		_ = tempFile.Close()
		if !committed {
			_ = os.Remove(tempPath)
		}
	}()
	outputBuffer := bufio.NewWriterSize(tempFile, 64*1024)
	outputWriter := csv.NewWriter(outputBuffer)
	if err := outputWriter.Write([]string{"SourceRowPosition", "Timestamp", "FromID", "ToID", "Amount", "Probability", "Reasons", "Decision", "ReleaseStatus"}); err != nil {
		return result, fmt.Errorf("write alerts CSV header: %w", err)
	}
	modelFeatures := make([]float64, modelFeatureCount)
	started := time.Now()
	for {
		transaction, transactionErr := transactionReader.Read()
		feature, featureErr := featureReader.Read()
		if transactionErr == io.EOF && featureErr == io.EOF {
			break
		}
		if transactionErr == io.EOF || featureErr == io.EOF {
			return result, fmt.Errorf("row count mismatch at source row %d: transactions processed=%d, features processed=%d", result.RowsAligned, result.RowsAligned+boolToInt64(transactionErr != io.EOF), result.RowsAligned+boolToInt64(featureErr != io.EOF))
		}
		if transactionErr != nil {
			return result, fmt.Errorf("read transaction row %d: %w", result.RowsAligned, transactionErr)
		}
		if featureErr != nil {
			return result, fmt.Errorf("read feature row %d: %w", result.RowsAligned, featureErr)
		}
		timestamp, fromID, toID, amount, err := alignTransactionAndFeatureRow(transaction, feature, result.RowsAligned)
		if err != nil {
			return result, err
		}
		probability, isAlert, err := scorePrecomputedFeatureRow(model, feature, threshold, modelFeatures)
		if err != nil {
			return result, fmt.Errorf("score features at source row %d: %w", result.RowsAligned, err)
		}
		result.RowsAligned++
		if isAlert {
			result.Alerts++
			reasons := ""
			if feature[modelFeatureCount] == "1" {
				reasons = "Rule_Hit=1"
			}
			decision := "manual_review_candidate"
			if releaseStatus == "high_precision" {
				decision = "high_precision_candidate"
			}
			record := []string{
				strconv.FormatInt(result.RowsAligned-1, 10),
				strconv.FormatInt(timestamp, 10),
				strconv.FormatUint(uint64(fromID), 10),
				strconv.FormatUint(uint64(toID), 10),
				strconv.FormatFloat(amount, 'f', -1, 64),
				strconv.FormatFloat(probability, 'g', -1, 64),
				reasons,
				decision,
				releaseStatus,
			}
			if err := outputWriter.Write(record); err != nil {
				return result, fmt.Errorf("write alert for source row %d: %w", result.RowsAligned-1, err)
			}
		}
		if result.RowsAligned%1_000_000 == 0 {
			elapsed := time.Since(started).Seconds()
			fmt.Printf("Aligned and scored %d rows | Alerts: %d | Speed: %.0f rows/s\n", result.RowsAligned, result.Alerts, float64(result.RowsAligned)/elapsed)
		}
	}
	if err := flushCSV(outputWriter, outputBuffer); err != nil {
		return result, fmt.Errorf("flush alerts CSV: %w", err)
	}
	if err := tempFile.Close(); err != nil {
		return result, fmt.Errorf("close alerts CSV: %w", err)
	}
	result.FeatureHashAfter, err = sha256File(featurePath)
	if err != nil {
		return result, fmt.Errorf("hash feature file after scoring: %w", err)
	}
	if result.FeatureHashBefore != result.FeatureHashAfter {
		return result, fmt.Errorf("feature file changed during scoring: before=%s after=%s", result.FeatureHashBefore, result.FeatureHashAfter)
	}
	if err := os.Rename(tempPath, alertsPath); err != nil {
		return result, fmt.Errorf("commit alerts CSV %q: %w", alertsPath, err)
	}
	committed = true
	return result, nil
}

func absolutePath(path string) string {
	resolved, err := filepath.Abs(path)
	if err != nil {
		return filepath.Clean(path)
	}
	return filepath.Clean(resolved)
}

func boolToInt64(value bool) int64 {
	if value {
		return 1
	}
	return 0
}
