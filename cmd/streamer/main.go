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
	"strconv"
	"strings"
	"sync"
	"time"

	"upishield/internal/detectors"
	"upishield/internal/graph"
	"upishield/internal/lightgbm"

	"github.com/dmitryikh/leaves"
)

const (
	defaultMLAlertThreshold = 0.90
	manualReviewOnly        = "manual_review_only"
	featureQueueSize        = 50000
	alertQueueSize          = 50000
	modelFeatureCount       = lightgbm.FeatureCount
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

	inFile, reader, err := openTransactionCSV(*inputPath)
	if err != nil {
		return err
	}
	defer inFile.Close()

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
		tx, label, err := readStreamTransaction(reader, count+1)
		if err == io.EOF {
			break
		}
		if err != nil {
			return err
		}
		g.Ingest(tx)
		count++

		senderNode := &g.Nodes[tx.FromID]
		receiverNode := &g.Nodes[tx.ToID]
		features := detectors.ExtractFeatures(tx, senderNode, receiverNode)
		if err := parseModelFeatures(features, modelFeatures); err != nil {
			return fmt.Errorf("extract inference features at transaction %d: %w", count, err)
		}
		probability, err := lightgbm.PredictProbability(model, modelFeatures)
		if err != nil {
			return fmt.Errorf("predict at transaction %d: %w", count, err)
		}

		featureChan <- FeatureJob{Features: append(features, label)}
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
