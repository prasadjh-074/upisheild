package main

import (
	"bufio"
	"crypto/sha256"
	"encoding/csv"
	"encoding/hex"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"math"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"time"

	"upishield/internal/detectors"
	"upishield/internal/graph"

	"github.com/dmitryikh/leaves"
)

const (
	defaultMLAlertThreshold = 0.90
	manualReviewOnly        = "manual_review_only"
	featureQueueSize        = 50000
	alertQueueSize          = 50000
	modelFeatureCount       = 12
)

type FeatureJob struct {
	Features []string
}

type MLAlert struct {
	FromID        uint32
	ToID          uint32
	Timestamp     int64
	Amount        float64
	Probability   float64
	Reasons       string
	Decision      string
	ReleaseStatus string
}

type PrecomputedScoreResult struct {
	RowsAligned       int64
	Alerts            int64
	FeatureHashBefore string
	FeatureHashAfter  string
}

type releaseEvaluation struct {
	Passed                bool    `json:"passed"`
	EvaluationStart       int64   `json:"evaluation_row_start_inclusive"`
	ThresholdSelectionEnd int64   `json:"threshold_selection_row_end_exclusive"`
	AlertCount            int64   `json:"alert_count"`
	Precision             float64 `json:"precision"`
	WilsonLower           float64 `json:"wilson_95_lower"`
}

type releaseStatusDocument struct {
	ReleaseStatus           string            `json:"release_status"`
	ModelSHA256             string            `json:"model_sha256"`
	ThresholdFileSHA256     string            `json:"threshold_file_sha256"`
	AutomatedActionsAllowed bool              `json:"automated_actions_allowed"`
	LatestEvaluation        releaseEvaluation `json:"latest_evaluation"`
}

// parseModelFeatures converts ExtractFeatures output (Timestamp followed by the
// 12 trained features) into the exact order used by ml/train_lgbm.py.
func parseModelFeatures(extracted []string, dst []float64) error {
	if len(extracted) != modelFeatureCount+1 {
		return fmt.Errorf("extractor returned %d values, want timestamp + %d model features", len(extracted), modelFeatureCount)
	}
	if len(dst) != modelFeatureCount {
		return fmt.Errorf("model input buffer has %d values, want %d", len(dst), modelFeatureCount)
	}
	for i, raw := range extracted[1:] { // Timestamp is not a model feature.
		value, err := strconv.ParseFloat(raw, 64)
		if err != nil {
			return fmt.Errorf("parse model feature %d (%q): %w", i, raw, err)
		}
		if math.IsNaN(value) || math.IsInf(value, 0) {
			return fmt.Errorf("model feature %d is not finite", i)
		}
		dst[i] = value
	}
	return nil
}

func flushCSV(writer *csv.Writer, buffer *bufio.Writer) error {
	writer.Flush()
	if err := writer.Error(); err != nil {
		return err
	}
	return buffer.Flush()
}

func resolveThreshold(override float64, thresholdPath string) (float64, error) {
	if override != -1 {
		if math.IsNaN(override) || math.IsInf(override, 0) || override < 0 || override > 1 {
			return 0, fmt.Errorf("threshold must be in [0, 1], got %v", override)
		}
		return override, nil
	}
	data, err := os.ReadFile(thresholdPath)
	if err != nil {
		if os.IsNotExist(err) {
			return defaultMLAlertThreshold, nil
		}
		return 0, fmt.Errorf("read threshold file %q: %w", thresholdPath, err)
	}
	value, err := strconv.ParseFloat(strings.TrimSpace(string(data)), 64)
	if err != nil || math.IsNaN(value) || math.IsInf(value, 0) || value < 0 || value > 1 {
		return 0, fmt.Errorf("threshold file %q must contain a number in [0, 1]", thresholdPath)
	}
	return value, nil
}

func predictProbability(model *leaves.Ensemble, features []float64) (float64, error) {
	if len(features) != modelFeatureCount {
		return 0, fmt.Errorf("got %d model features, want %d", len(features), modelFeatureCount)
	}
	// Training casts every feature column to Float32. Quantize at inference too,
	// so Go and LightGBM Python compare values at the same precision.
	modelInput := make([]float64, len(features))
	for i, feature := range features {
		if math.IsNaN(feature) || math.IsInf(feature, 0) {
			return 0, fmt.Errorf("model feature %d is not finite", i)
		}
		modelInput[i] = float64(float32(feature))
		if math.IsInf(modelInput[i], 0) {
			return 0, fmt.Errorf("model feature %d exceeds Float32 range", i)
		}
	}
	var prediction [1]float64
	if err := model.Predict(modelInput, 0, prediction[:]); err != nil {
		return 0, err
	}
	probability := prediction[0]
	if math.IsNaN(probability) || math.IsInf(probability, 0) || probability < 0 || probability > 1 {
		return 0, fmt.Errorf("invalid model probability %v", probability)
	}
	return probability, nil
}

func sha256File(path string) (string, error) {
	file, err := os.Open(path)
	if err != nil {
		return "", err
	}
	defer file.Close()

	hash := sha256.New()
	if _, err := io.Copy(hash, file); err != nil {
		return "", err
	}
	return hex.EncodeToString(hash.Sum(nil)), nil
}

func sameStrings(left, right []string) bool {
	if len(left) != len(right) {
		return false
	}
	for i := range left {
		if left[i] != right[i] {
			return false
		}
	}
	return true
}

func absolutePath(path string) string {
	resolved, err := filepath.Abs(path)
	if err != nil {
		return filepath.Clean(path)
	}
	return filepath.Clean(resolved)
}

func alignTransactionAndFeatureRow(transaction, feature []string, sourceRow int64) (int64, uint32, uint32, float64, error) {
	if len(transaction) != 5 {
		return 0, 0, 0, 0, fmt.Errorf("source row %d has %d transaction columns, want 5", sourceRow, len(transaction))
	}
	if len(feature) != modelFeatureCount+2 {
		return 0, 0, 0, 0, fmt.Errorf("source row %d has %d feature columns, want %d", sourceRow, len(feature), modelFeatureCount+2)
	}

	timestamp, err := strconv.ParseInt(transaction[0], 10, 64)
	if err != nil {
		return 0, 0, 0, 0, fmt.Errorf("parse transaction timestamp at source row %d: %w", sourceRow, err)
	}
	featureTimestamp, err := strconv.ParseInt(feature[0], 10, 64)
	if err != nil || featureTimestamp != timestamp {
		return 0, 0, 0, 0, fmt.Errorf("timestamp mismatch at source row %d: transaction=%q features=%q", sourceRow, transaction[0], feature[0])
	}

	fromID, err := strconv.ParseUint(transaction[1], 10, 32)
	if err != nil {
		return 0, 0, 0, 0, fmt.Errorf("parse sender ID at source row %d: %w", sourceRow, err)
	}
	toID, err := strconv.ParseUint(transaction[2], 10, 32)
	if err != nil {
		return 0, 0, 0, 0, fmt.Errorf("parse receiver ID at source row %d: %w", sourceRow, err)
	}
	amount, err := strconv.ParseFloat(transaction[3], 64)
	if err != nil || math.IsNaN(amount) || math.IsInf(amount, 0) {
		return 0, 0, 0, 0, fmt.Errorf("invalid transaction amount at source row %d: %q", sourceRow, transaction[3])
	}
	expectedAmount := strconv.FormatFloat(amount, 'f', 2, 64)
	if feature[1] != expectedAmount {
		return 0, 0, 0, 0, fmt.Errorf("amount mismatch at source row %d: transaction formats to %q but features contain %q", sourceRow, expectedAmount, feature[1])
	}
	transactionLabel, err := strconv.ParseInt(transaction[4], 10, 8)
	if err != nil || (transactionLabel != 0 && transactionLabel != 1) || feature[modelFeatureCount+1] != strconv.FormatInt(transactionLabel, 10) {
		return 0, 0, 0, 0, fmt.Errorf("label mismatch at source row %d: transaction=%q features=%q", sourceRow, transaction[4], feature[modelFeatureCount+1])
	}
	return timestamp, uint32(fromID), uint32(toID), amount, nil
}

func scorePrecomputedFeatureRow(model *leaves.Ensemble, feature []string, threshold float64, modelFeatures []float64) (float64, bool, error) {
	if len(feature) != modelFeatureCount+2 {
		return 0, false, fmt.Errorf("feature row has %d columns, want %d", len(feature), modelFeatureCount+2)
	}
	if err := parseModelFeatures(feature[:modelFeatureCount+1], modelFeatures); err != nil {
		return 0, false, err
	}
	probability, err := predictProbability(model, modelFeatures)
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

func resolveReleaseStatus(statusPath, modelPath, thresholdPath string) (string, string) {
	data, err := os.ReadFile(statusPath)
	if err != nil {
		return manualReviewOnly, "release status unavailable; fail closed"
	}
	var status releaseStatusDocument
	if err := json.Unmarshal(data, &status); err != nil {
		return manualReviewOnly, "release status malformed; fail closed"
	}
	if status.ReleaseStatus != "high_precision" {
		return manualReviewOnly, "release status is manual_review_only"
	}
	if status.AutomatedActionsAllowed {
		return manualReviewOnly, "automated actions are prohibited; fail closed"
	}
	modelHash, err := sha256File(modelPath)
	if err != nil || modelHash != status.ModelSHA256 {
		return manualReviewOnly, "release model hash mismatch; fail closed"
	}
	thresholdHash, err := sha256File(thresholdPath)
	if err != nil || thresholdHash != status.ThresholdFileSHA256 {
		return manualReviewOnly, "release threshold hash mismatch; fail closed"
	}
	evaluation := status.LatestEvaluation
	if !evaluation.Passed || evaluation.AlertCount < 25 || evaluation.Precision < 0.90 || evaluation.WilsonLower < 0.90 || evaluation.ThresholdSelectionEnd > evaluation.EvaluationStart {
		return manualReviewOnly, "latest labelled-window evaluation did not pass the promotion gate"
	}
	return "high_precision", "prior-selected threshold passed the labelled-window promotion gate"
}

func boolToInt64(value bool) int64 {
	if value {
		return 1
	}
	return 0
}

func buildMLAlert(tx graph.CompactTx, probability, threshold float64, features []float64, sender, receiver *graph.AccountNode, g *graph.SlidingGraph, releaseStatus string) (MLAlert, bool) {
	if probability < threshold {
		return MLAlert{}, false
	}
	reasons := detectors.ExplainMLCandidate(features, sender, receiver, detectors.DetectTemporalPatterns(g, tx))
	decision := "manual_review_candidate"
	if releaseStatus == "high_precision" {
		decision = "high_precision_candidate"
	}
	return MLAlert{
		FromID:        tx.FromID,
		ToID:          tx.ToID,
		Timestamp:     tx.Timestamp,
		Amount:        tx.Amount,
		Probability:   probability,
		Reasons:       strings.Join(reasons, ","),
		Decision:      decision,
		ReleaseStatus: releaseStatus,
	}, true
}

func run() error {
	inputPath := flag.String("input", "HI-Small_Clean.csv", "transaction CSV to process")
	modelPath := flag.String("model", "lgbm_model.txt", "LightGBM v4 text model")
	scorePrecomputed := flag.Bool("score-precomputed", false, "score an existing feature CSV alongside transactions without building graph state")
	featuresInPath := flag.String("features-in", "ml_features.csv", "existing feature CSV used by -score-precomputed")
	featuresPath := flag.String("features-out", "ml_features.csv", "CSV path for exported training features")
	alertsPath := flag.String("alerts-out", "", "CSV path for scored alerts; defaults to ml_alerts.csv or ml_alerts_v4_source_order.csv in precomputed mode")
	thresholdPath := flag.String("threshold-file", "lgbm_threshold.txt", "file containing the validation-selected threshold")
	releaseStatusPath := flag.String("release-status-file", "ml/release_status.json", "status file controlling whether candidates are review-only or high-precision")
	thresholdOverride := flag.Float64("threshold", -1, "override the threshold file; -1 loads the file or defaults to 0.90")
	limit := flag.Int64("limit", 0, "maximum transactions to process; 0 processes the full input")
	flag.Parse()
	if *limit < 0 {
		return fmt.Errorf("limit must be non-negative")
	}
	if *alertsPath == "" {
		if *scorePrecomputed {
			*alertsPath = "ml_alerts_v4_source_order.csv"
		} else {
			*alertsPath = "ml_alerts.csv"
		}
	}
	if *scorePrecomputed && *limit != 0 {
		return fmt.Errorf("-score-precomputed requires a complete-file run; -limit must be 0")
	}
	if *scorePrecomputed && *thresholdOverride != -1 {
		return fmt.Errorf("-score-precomputed always loads the threshold file; do not pass -threshold")
	}
	if *scorePrecomputed {
		if _, err := os.Stat(*thresholdPath); err != nil {
			return fmt.Errorf("scoring-only mode requires threshold file %q: %w", *thresholdPath, err)
		}
	}

	alertThreshold, err := resolveThreshold(*thresholdOverride, *thresholdPath)
	if err != nil {
		return err
	}

	model, err := leaves.LGEnsembleFromFile(*modelPath, true)
	if err != nil {
		return fmt.Errorf("load LightGBM model: %w", err)
	}
	if model.NFeatures() != modelFeatureCount || model.NOutputGroups() != 1 {
		return fmt.Errorf("unexpected model shape: features=%d output-groups=%d; want %d and 1", model.NFeatures(), model.NOutputGroups(), modelFeatureCount)
	}
	releaseStatus, releaseReason := resolveReleaseStatus(*releaseStatusPath, *modelPath, *thresholdPath)
	fmt.Printf("Release gate: %s (%s)\n", releaseStatus, releaseReason)
	if *scorePrecomputed {
		fmt.Printf("Starting precomputed feature scoring (threshold %.8f)...\n", alertThreshold)
		started := time.Now()
		result, err := scorePrecomputedFiles(*inputPath, *featuresInPath, *alertsPath, model, alertThreshold, releaseStatus)
		if err != nil {
			return err
		}
		fmt.Printf("\nScoring-only run complete.\nRows aligned and scored: %d\nAlerts: %d\nFeature SHA-256 before: %s\nFeature SHA-256 after:  %s\nAlerts CSV: %s\nElapsed: %.2fs\n",
			result.RowsAligned, result.Alerts, result.FeatureHashBefore, result.FeatureHashAfter, *alertsPath, time.Since(started).Seconds())
		return nil
	}
	modelFeatures := make([]float64, modelFeatureCount)

	inFile, err := os.Open(*inputPath)
	if err != nil {
		return fmt.Errorf("open input CSV %q: %w", *inputPath, err)
	}
	defer inFile.Close()
	reader := csv.NewReader(bufio.NewReaderSize(inFile, 4*1024*1024))
	if _, err := reader.Read(); err != nil {
		return fmt.Errorf("read input CSV header: %w", err)
	}

	featuresFile, err := os.Create(*featuresPath)
	if err != nil {
		return fmt.Errorf("create features CSV %q: %w", *featuresPath, err)
	}
	defer featuresFile.Close()
	featuresBuffer := bufio.NewWriterSize(featuresFile, 4*1024*1024)
	featuresWriter := csv.NewWriter(featuresBuffer)
	if err := featuresWriter.Write(detectors.GetFeatureHeaders()); err != nil {
		return fmt.Errorf("write features CSV header: %w", err)
	}

	alertsFile, err := os.Create(*alertsPath)
	if err != nil {
		return fmt.Errorf("create alerts CSV %q: %w", *alertsPath, err)
	}
	defer alertsFile.Close()
	alertsBuffer := bufio.NewWriterSize(alertsFile, 64*1024)
	alertsWriter := csv.NewWriter(alertsBuffer)
	if err := alertsWriter.Write([]string{"Timestamp", "FromID", "ToID", "Amount", "Probability", "Reasons", "Decision", "ReleaseStatus"}); err != nil {
		return fmt.Errorf("write alerts CSV header: %w", err)
	}

	g := graph.NewSlidingGraph(520000, 604800)
	featureChan := make(chan FeatureJob, featureQueueSize)
	alertChan := make(chan MLAlert, alertQueueSize)
	var wg sync.WaitGroup
	var featureWriteErr, alertWriteErr error
	workersClosed := false
	stopWriters := func() {
		if workersClosed {
			return
		}
		workersClosed = true
		close(featureChan)
		close(alertChan)
		wg.Wait()
	}
	defer stopWriters()

	wg.Add(2)
	go func() {
		defer wg.Done()
		batchCount := 0
		for job := range featureChan {
			if featureWriteErr == nil {
				if err := featuresWriter.Write(job.Features); err != nil {
					featureWriteErr = err
				}
			}
			batchCount++
			if batchCount%10000 == 0 && featureWriteErr == nil {
				featureWriteErr = flushCSV(featuresWriter, featuresBuffer)
			}
		}
		if featureWriteErr == nil {
			featureWriteErr = flushCSV(featuresWriter, featuresBuffer)
		}
	}()
	go func() {
		defer wg.Done()
		for alert := range alertChan {
			if alertWriteErr != nil {
				continue
			}
			record := []string{
				strconv.FormatInt(alert.Timestamp, 10),
				strconv.FormatUint(uint64(alert.FromID), 10),
				strconv.FormatUint(uint64(alert.ToID), 10),
				strconv.FormatFloat(alert.Amount, 'f', -1, 64),
				strconv.FormatFloat(alert.Probability, 'g', -1, 64),
				alert.Reasons,
				alert.Decision,
				alert.ReleaseStatus,
			}
			if err := alertsWriter.Write(record); err != nil {
				alertWriteErr = err
			}
		}
		if err := flushCSV(alertsWriter, alertsBuffer); alertWriteErr == nil {
			alertWriteErr = err
		}
	}()

	fmt.Printf("Starting file-based graph pipeline (threshold %.8f)...\n", alertThreshold)
	startTime := time.Now()
	var count, alertCount int64
	for {
		if *limit > 0 && count >= *limit {
			break
		}
		row, err := reader.Read()
		if err == io.EOF {
			break
		}
		if err != nil {
			return fmt.Errorf("read transaction %d: %w", count+1, err)
		}
		if len(row) < 5 {
			return fmt.Errorf("transaction %d has %d columns, want at least 5", count+1, len(row))
		}

		ts, err := strconv.ParseInt(row[0], 10, 64)
		if err != nil {
			return fmt.Errorf("parse timestamp at transaction %d: %w", count+1, err)
		}
		fromID, err := strconv.ParseUint(row[1], 10, 32)
		if err != nil {
			return fmt.Errorf("parse sender ID at transaction %d: %w", count+1, err)
		}
		toID, err := strconv.ParseUint(row[2], 10, 32)
		if err != nil {
			return fmt.Errorf("parse receiver ID at transaction %d: %w", count+1, err)
		}
		amount, err := strconv.ParseFloat(row[3], 64)
		if err != nil || math.IsNaN(amount) || math.IsInf(amount, 0) {
			return fmt.Errorf("invalid amount at transaction %d: %q", count+1, row[3])
		}

		tx := graph.CompactTx{Timestamp: ts, FromID: uint32(fromID), ToID: uint32(toID), Amount: amount}
		g.Ingest(tx)
		count++

		senderNode := &g.Nodes[tx.FromID]
		receiverNode := &g.Nodes[tx.ToID]
		features := detectors.ExtractFeatures(tx, senderNode, receiverNode)
		if err := parseModelFeatures(features, modelFeatures); err != nil {
			return fmt.Errorf("extract inference features at transaction %d: %w", count, err)
		}
		probability, err := predictProbability(model, modelFeatures)
		if err != nil {
			return fmt.Errorf("predict at transaction %d: %w", count, err)
		}

		featureChan <- FeatureJob{Features: append(features, row[4])}
		if alert, isCandidate := buildMLAlert(tx, probability, alertThreshold, modelFeatures, senderNode, receiverNode, g, releaseStatus); isCandidate {
			alertCount++
			alertChan <- alert
		}

		if count%1000000 == 0 {
			elapsed := time.Since(startTime).Seconds()
			fmt.Printf("Processed %d rows | Alerts: %d | Speed: %.0f tx/s\n", count, alertCount, float64(count)/elapsed)
		}
	}

	stopWriters()
	if featureWriteErr != nil {
		return fmt.Errorf("write features CSV: %w", featureWriteErr)
	}
	if alertWriteErr != nil {
		return fmt.Errorf("write alerts CSV: %w", alertWriteErr)
	}

	elapsed := time.Since(startTime).Seconds()
	fmt.Printf("\nPipeline complete.\nTransactions: %d\nAlerts: %d\nFeatures: %s\nAlerts CSV: %s\nElapsed: %.2fs\n", count, alertCount, *featuresPath, *alertsPath, elapsed)
	return nil
}

func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, "streamer:", err)
		os.Exit(1)
	}
}
