package main

import (
	"bufio"
	"crypto/sha256"
	"encoding/csv"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"math"
	"os"
	"path/filepath"
	"strconv"
	"strings"

	"upishield/internal/detectors"
	"upishield/internal/eventtime"
	"upishield/internal/graph"
	"upishield/internal/lightgbm"

	"github.com/dmitryikh/leaves"
)

const (
	modelFeatureCount      = lightgbm.FeatureCount
	manualReviewOnly       = "manual_review_only"
	defaultGraphWindowSecs = int64(7 * 24 * 60 * 60)
	correctedV3GraphWindow = int64(24 * 60 * 60)
	legacyFeatureSchema    = "legacy-v1"
	correctedFeatureSchema = "event-time-v3"
	defaultMaxAccounts     = 520000
	defaultLatenessSeconds = int64(300)
	defaultBufferEvents    = 250000
)

type replaySummary struct {
	Pipeline             string                `json:"pipeline"`
	Mode                 string                `json:"mode"`
	SourcePath           string                `json:"source_path"`
	SourceSHA256         string                `json:"source_sha256"`
	SourceSHA256After    string                `json:"source_sha256_after"`
	SourceRows           int64                 `json:"source_rows"`
	ProcessedRows        int64                 `json:"processed_rows"`
	LateRows             int64                 `json:"late_rows"`
	OrderedMappingPath   string                `json:"ordered_mapping_path"`
	OrderedMappingSHA256 string                `json:"ordered_mapping_sha256"`
	FeaturePath          string                `json:"feature_path"`
	FeatureSchema        string                `json:"feature_schema,omitempty"`
	FeatureSHA256        string                `json:"feature_sha256"`
	LateEventsPath       string                `json:"late_events_path"`
	LateEventsSHA256     string                `json:"late_events_sha256"`
	GraphWindowSeconds   int64                 `json:"graph_window_seconds"`
	GraphAccountCount    int                   `json:"graph_account_count"`
	LatenessPolicy       latenessPolicySummary `json:"lateness_policy"`
	TimestampGroupPolicy string                `json:"timestamp_group_policy"`
	EventOrdering        string                `json:"event_ordering"`
	Scoring              *scoringSummary       `json:"scoring,omitempty"`
}

type latenessPolicySummary struct {
	AllowedLatenessSeconds int64  `json:"allowed_lateness_seconds"`
	MaximumBufferedEvents  int    `json:"maximum_buffered_events"`
	WatermarkRule          string `json:"watermark_rule"`
	LateEventRule          string `json:"late_event_rule"`
	FinalReplayWatermark   *int64 `json:"final_watermark,omitempty"`
}

type scoringSummary struct {
	ModelPath                    string                        `json:"model_path"`
	ModelSHA256                  string                        `json:"model_sha256"`
	ModelFormat                  string                        `json:"model_format"`
	LightGBMVersion              string                        `json:"lightgbm_version"`
	ThresholdPath                string                        `json:"threshold_path"`
	ThresholdSHA256              string                        `json:"threshold_sha256"`
	Threshold                    float64                       `json:"threshold"`
	AlertsPath                   string                        `json:"alerts_path"`
	AlertsSHA256                 string                        `json:"alerts_sha256"`
	RowsScored                   int64                         `json:"rows_scored"`
	AlertCount                   int64                         `json:"alert_count"`
	ReleaseStatus                string                        `json:"release_status"`
	TemporalSearchCounters       detectors.TemporalSearchStats `json:"temporal_search_counters"`
	MaximumEdgesExaminedPerEvent uint64                        `json:"maximum_edges_examined_per_event"`
	ConfiguredWorkBudgetPerEvent int                           `json:"configured_work_budget_per_event"`
	ConfiguredBranchingCap       int                           `json:"configured_branching_cap"`
	WorkBudgetLimitReached       bool                          `json:"work_budget_limit_reached"`
	BranchingLimitReached        bool                          `json:"branching_limit_reached"`
}

type eventTimeReleaseEvaluation struct {
	Passed                bool    `json:"passed"`
	EvaluationStart       int64   `json:"evaluation_start"`
	ThresholdSelectionEnd int64   `json:"threshold_selection_end_exclusive"`
	AlertCount            int64   `json:"alert_count"`
	Precision             float64 `json:"precision"`
	WilsonLower           float64 `json:"wilson_95_lower"`
}

type eventTimeReleaseDocument struct {
	ReleaseStatus           string                     `json:"release_status"`
	ModelSHA256             string                     `json:"model_sha256"`
	ThresholdFileSHA256     string                     `json:"threshold_file_sha256"`
	AutomatedActionsAllowed bool                       `json:"automated_actions_allowed"`
	LatestEvaluation        eventTimeReleaseEvaluation `json:"latest_evaluation"`
}

type csvOutputs struct {
	mappingFile   *os.File
	featureFile   *os.File
	lateFile      *os.File
	mappingBuffer *bufio.Writer
	featureBuffer *bufio.Writer
	lateBuffer    *bufio.Writer
	mappingWriter *csv.Writer
	featureWriter *csv.Writer
	lateWriter    *csv.Writer
}

func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, "eventtime:", err)
		os.Exit(1)
	}
}

func run() error {
	mode := flag.String("mode", "batch", "batch builds globally sorted event-time features; watermark uses bounded live lateness; score scores event-time artifacts")
	inputPath := flag.String("input", "HI-Small_Clean.csv", "source transaction CSV")
	outDir := flag.String("out-dir", "event_time", "directory for all event-time artifacts")
	graphWindow := flag.Int64("graph-window-seconds", defaultGraphWindowSecs, "rolling graph feature window")
	featureSchema := flag.String("feature-schema", legacyFeatureSchema, "legacy-v1 or corrected event-time-v3")
	allowedLateness := flag.Int64("allowed-lateness-seconds", defaultLatenessSeconds, "live-mode maximum tolerated event-time disorder")
	maxBufferEvents := flag.Int("max-buffer-events", defaultBufferEvents, "live-mode maximum pending events before backpressure error")
	maxAccounts := flag.Int("max-accounts", defaultMaxAccounts, "live-mode graph account ID capacity")
	modelPath := flag.String("model", "", "event-time LightGBM model; defaults to <out-dir>/lgbm_model.txt")
	thresholdPath := flag.String("threshold-file", "", "event-time threshold file; defaults to <out-dir>/lgbm_threshold.txt")
	featuresPath := flag.String("features", "", "event-time feature CSV; defaults to <out-dir>/ml_features.csv")
	mappingPath := flag.String("mapping", "", "ordered transaction mapping; defaults to <out-dir>/ordered_transactions.csv")
	alertsPath := flag.String("alerts", "", "event-time alert CSV; defaults to <out-dir>/ml_alerts.csv")
	flag.Parse()
	if *graphWindow < 0 {
		return fmt.Errorf("graph window must be non-negative")
	}
	if *allowedLateness < 0 || *maxBufferEvents <= 0 || *maxAccounts <= 0 {
		return fmt.Errorf("lateness must be non-negative and buffer/account capacities must be positive")
	}
	if err := os.MkdirAll(*outDir, 0o755); err != nil {
		return fmt.Errorf("create event-time output directory: %w", err)
	}
	switch *mode {
	case "batch":
		if *featureSchema == correctedFeatureSchema && *graphWindow != correctedV3GraphWindow {
			return fmt.Errorf("%s requires -graph-window-seconds=%d for its 24-hour features", correctedFeatureSchema, correctedV3GraphWindow)
		}
		return buildBatchWithSchema(*inputPath, *outDir, *graphWindow, *allowedLateness, *maxBufferEvents, *featureSchema)
	case "watermark":
		if *featureSchema != legacyFeatureSchema {
			return fmt.Errorf("watermark mode currently supports only %s", legacyFeatureSchema)
		}
		return buildWatermark(*inputPath, *outDir, *graphWindow, *allowedLateness, *maxBufferEvents, *maxAccounts)
	case "score":
		if *featureSchema != legacyFeatureSchema {
			return fmt.Errorf("score mode selects its feature schema from the run summary; omit -feature-schema")
		}
		return scoreArtifacts(*outDir, resolvePath(*modelPath, filepath.Join(*outDir, "lgbm_model.txt")), resolvePath(*thresholdPath, filepath.Join(*outDir, "lgbm_threshold.txt")), resolvePath(*featuresPath, filepath.Join(*outDir, "ml_features.csv")), resolvePath(*mappingPath, filepath.Join(*outDir, "ordered_transactions.csv")), resolvePath(*alertsPath, filepath.Join(*outDir, "ml_alerts.csv")))
	default:
		return fmt.Errorf("unknown mode %q; choose batch, watermark, or score", *mode)
	}
}

func resolvePath(value, fallback string) string {
	if value == "" {
		return fallback
	}
	return value
}

func createExclusive(path string) (*os.File, error) {
	file, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o644)
	if err != nil {
		return nil, fmt.Errorf("create new artifact %q without overwriting: %w", path, err)
	}
	return file, nil
}

func createCSVOutputs(outDir string) (*csvOutputs, error) {
	return createCSVOutputsForSchema(outDir, legacyFeatureSchema)
}

func createCSVOutputsForSchema(outDir, schema string) (*csvOutputs, error) {
	paths := []string{
		filepath.Join(outDir, "ordered_transactions.csv"),
		filepath.Join(outDir, "ml_features.csv"),
		filepath.Join(outDir, "late_events.csv"),
	}
	files := make([]*os.File, 0, len(paths))
	for _, path := range paths {
		file, err := createExclusive(path)
		if err != nil {
			for _, opened := range files {
				_ = opened.Close()
			}
			return nil, err
		}
		files = append(files, file)
	}
	out := &csvOutputs{
		mappingFile:   files[0],
		featureFile:   files[1],
		lateFile:      files[2],
		mappingBuffer: bufio.NewWriterSize(files[0], 1024*1024),
		featureBuffer: bufio.NewWriterSize(files[1], 1024*1024),
		lateBuffer:    bufio.NewWriterSize(files[2], 256*1024),
	}
	out.mappingWriter = csv.NewWriter(out.mappingBuffer)
	out.featureWriter = csv.NewWriter(out.featureBuffer)
	out.lateWriter = csv.NewWriter(out.lateBuffer)
	if err := out.mappingWriter.Write(mappingHeader); err != nil {
		return nil, err
	}
	headers, err := featureHeaders(schema)
	if err != nil {
		return nil, err
	}
	if err := out.featureWriter.Write(headers); err != nil {
		return nil, err
	}
	if err := out.lateWriter.Write(mappingHeader); err != nil {
		return nil, err
	}
	return out, nil
}

func (out *csvOutputs) close() error {
	var firstErr error
	for _, pair := range []struct {
		writer *csv.Writer
		buffer *bufio.Writer
		file   *os.File
	}{
		{out.mappingWriter, out.mappingBuffer, out.mappingFile},
		{out.featureWriter, out.featureBuffer, out.featureFile},
		{out.lateWriter, out.lateBuffer, out.lateFile},
	} {
		pair.writer.Flush()
		if err := pair.writer.Error(); err != nil && firstErr == nil {
			firstErr = err
		}
		if err := pair.buffer.Flush(); err != nil && firstErr == nil {
			firstErr = err
		}
		if err := pair.file.Close(); err != nil && firstErr == nil {
			firstErr = err
		}
	}
	return firstErr
}

func buildBatch(inputPath, outDir string, graphWindow, allowedLateness int64, maxBufferEvents int) error {
	return buildBatchWithSchema(inputPath, outDir, graphWindow, allowedLateness, maxBufferEvents, legacyFeatureSchema)
}

func buildBatchWithSchema(inputPath, outDir string, graphWindow, allowedLateness int64, maxBufferEvents int, featureSchema string) error {
	if _, err := featureHeaders(featureSchema); err != nil {
		return err
	}
	if featureSchema == correctedFeatureSchema && graphWindow != correctedV3GraphWindow {
		return fmt.Errorf("%s requires a 24-hour graph window (%d seconds)", correctedFeatureSchema, correctedV3GraphWindow)
	}
	sourceHashBefore, err := sha256File(inputPath)
	if err != nil {
		return fmt.Errorf("hash source transactions: %w", err)
	}
	transactions, maxAccount, err := readTransactions(inputPath)
	if err != nil {
		return err
	}
	eventtime.SortTransactions(transactions)
	if !eventtime.IsSorted(transactions) {
		return fmt.Errorf("internal event-time sort verification failed")
	}
	outputs, err := createCSVOutputsForSchema(outDir, featureSchema)
	if err != nil {
		return err
	}
	g := graph.NewSlidingGraph(int(maxAccount)+1, graphWindow)
	var processed int64
	if err := emitFeatureBatchesWithSchema(transactions, g, 0, outputs, &processed, featureSchema); err != nil {
		_ = outputs.close()
		return err
	}
	if err := outputs.close(); err != nil {
		return fmt.Errorf("flush event-time CSV outputs: %w", err)
	}
	sourceHashAfter, err := sha256File(inputPath)
	if err != nil {
		return fmt.Errorf("hash source transactions after replay: %w", err)
	}
	if sourceHashBefore != sourceHashAfter {
		return fmt.Errorf("source transaction file changed during replay: before=%s after=%s", sourceHashBefore, sourceHashAfter)
	}
	mappingHash, err := sha256File(filepath.Join(outDir, "ordered_transactions.csv"))
	if err != nil {
		return err
	}
	featureHash, err := sha256File(filepath.Join(outDir, "ml_features.csv"))
	if err != nil {
		return err
	}
	lateHash, err := sha256File(filepath.Join(outDir, "late_events.csv"))
	if err != nil {
		return err
	}
	return writeFeatureSummary(outDir, replaySummary{
		Pipeline:             "event_time",
		Mode:                 "global_batch_sort",
		SourcePath:           inputPath,
		SourceSHA256:         sourceHashBefore,
		SourceSHA256After:    sourceHashAfter,
		SourceRows:           int64(len(transactions)),
		ProcessedRows:        processed,
		OrderedMappingPath:   filepath.Join(outDir, "ordered_transactions.csv"),
		OrderedMappingSHA256: mappingHash,
		FeaturePath:          filepath.Join(outDir, "ml_features.csv"),
		FeatureSchema:        featureSchema,
		FeatureSHA256:        featureHash,
		LateEventsPath:       filepath.Join(outDir, "late_events.csv"),
		LateEventsSHA256:     lateHash,
		GraphWindowSeconds:   graphWindow,
		GraphAccountCount:    int(maxAccount) + 1,
		LatenessPolicy: latenessPolicySummary{
			AllowedLatenessSeconds: allowedLateness,
			MaximumBufferedEvents:  maxBufferEvents,
			WatermarkRule:          "live mode uses max_seen_timestamp - allowed_lateness_seconds; batch replay globally sorts the complete source file",
			LateEventRule:          "timestamps at or behind the current watermark are counted and written to late_events.csv; they are not applied to graph state",
		},
		TimestampGroupPolicy: "derive every row from pre-group graph state; apply all group transactions after feature emission",
		EventOrdering:        "timestamp ascending, then zero-based original source-row position ascending",
	})
}

func buildWatermark(inputPath, outDir string, graphWindow, allowedLateness int64, maxBufferEvents, maxAccounts int) error {
	sourceHashBefore, err := sha256File(inputPath)
	if err != nil {
		return fmt.Errorf("hash source transactions: %w", err)
	}
	input, reader, err := openTransactionReader(inputPath)
	if err != nil {
		return err
	}
	defer input.Close()
	outputs, err := createCSVOutputs(outDir)
	if err != nil {
		return err
	}
	closed := false
	defer func() {
		if !closed {
			_ = outputs.close()
		}
	}()
	buffer, err := eventtime.NewWatermarkBuffer(allowedLateness, maxBufferEvents)
	if err != nil {
		return err
	}
	g := graph.NewSlidingGraph(maxAccounts, graphWindow)
	var sourceRows, processed int64
	for {
		record, readErr := reader.Read()
		if readErr == io.EOF {
			break
		}
		if readErr != nil {
			return fmt.Errorf("read source row %d: %w", sourceRows, readErr)
		}
		tx, err := parseTransaction(record, sourceRows)
		if err != nil {
			return err
		}
		sourceRows++
		ready, late, err := buffer.Add(tx)
		if err != nil {
			return fmt.Errorf("watermark buffer stopped at source row %d: %w", tx.SourceRowPosition, err)
		}
		if late {
			if err := writeMapping(outputs.lateWriter, int64(-1), tx); err != nil {
				return err
			}
			continue
		}
		if err := emitFeatureBatches(ready, g, processed, outputs, &processed); err != nil {
			return err
		}
	}
	if err := emitFeatureBatches(buffer.Flush(), g, processed, outputs, &processed); err != nil {
		return err
	}
	if err := outputs.close(); err != nil {
		return fmt.Errorf("flush watermark replay CSV outputs: %w", err)
	}
	closed = true
	sourceHashAfter, err := sha256File(inputPath)
	if err != nil {
		return fmt.Errorf("hash source transactions after replay: %w", err)
	}
	if sourceHashBefore != sourceHashAfter {
		return fmt.Errorf("source transaction file changed during replay: before=%s after=%s", sourceHashBefore, sourceHashAfter)
	}
	watermark, hasWatermark := buffer.CurrentWatermark()
	var watermarkPointer *int64
	if hasWatermark {
		watermarkPointer = &watermark
	}
	mappingHash, err := sha256File(filepath.Join(outDir, "ordered_transactions.csv"))
	if err != nil {
		return err
	}
	featureHash, err := sha256File(filepath.Join(outDir, "ml_features.csv"))
	if err != nil {
		return err
	}
	lateHash, err := sha256File(filepath.Join(outDir, "late_events.csv"))
	if err != nil {
		return err
	}
	return writeFeatureSummary(outDir, replaySummary{
		Pipeline:             "event_time",
		Mode:                 "bounded_lateness_watermark",
		SourcePath:           inputPath,
		SourceSHA256:         sourceHashBefore,
		SourceSHA256After:    sourceHashAfter,
		SourceRows:           sourceRows,
		ProcessedRows:        processed,
		LateRows:             int64(buffer.LateEvents()),
		OrderedMappingPath:   filepath.Join(outDir, "ordered_transactions.csv"),
		OrderedMappingSHA256: mappingHash,
		FeaturePath:          filepath.Join(outDir, "ml_features.csv"),
		FeatureSHA256:        featureHash,
		LateEventsPath:       filepath.Join(outDir, "late_events.csv"),
		LateEventsSHA256:     lateHash,
		GraphWindowSeconds:   graphWindow,
		GraphAccountCount:    maxAccounts,
		LatenessPolicy: latenessPolicySummary{
			AllowedLatenessSeconds: allowedLateness,
			MaximumBufferedEvents:  maxBufferEvents,
			WatermarkRule:          "watermark=max_seen_timestamp-allowed_lateness_seconds; release only timestamps strictly below the watermark",
			LateEventRule:          "timestamp at or behind watermark is counted and written to late_events.csv; it is never applied to graph state",
			FinalReplayWatermark:   watermarkPointer,
		},
		TimestampGroupPolicy: "derive every released equal-timestamp group from pre-group graph state; apply the group after feature emission",
		EventOrdering:        "timestamp ascending, then zero-based original source-row position ascending for accepted events",
	})
}

func emitFeatureBatches(transactions []eventtime.Transaction, g *graph.SlidingGraph, basePosition int64, outputs *csvOutputs, processed *int64) error {
	return emitFeatureBatchesWithSchema(transactions, g, basePosition, outputs, processed, legacyFeatureSchema)
}

func emitFeatureBatchesWithSchema(transactions []eventtime.Transaction, g *graph.SlidingGraph, basePosition int64, outputs *csvOutputs, processed *int64, schema string) error {
	emit := func(localPosition int64, tx eventtime.Transaction, features []string) error {
		if err := writeMapping(outputs.mappingWriter, basePosition+localPosition, tx); err != nil {
			return err
		}
		if err := outputs.featureWriter.Write(features); err != nil {
			return fmt.Errorf("write feature row for source row %d: %w", tx.SourceRowPosition, err)
		}
		return nil
	}
	var err error
	if schema == correctedFeatureSchema {
		err = eventtime.WalkEventTimeV3Features(transactions, g, emit)
	} else {
		err = eventtime.WalkFeatures(transactions, g, emit)
	}
	if err != nil {
		return err
	}
	*processed += int64(len(transactions))
	return nil
}

func writeMapping(writer *csv.Writer, eventTimePosition int64, tx eventtime.Transaction) error {
	return writer.Write([]string{
		strconv.FormatInt(eventTimePosition, 10),
		strconv.FormatInt(tx.SourceRowPosition, 10),
		strconv.FormatInt(tx.Timestamp, 10),
		strconv.FormatUint(uint64(tx.FromID), 10),
		strconv.FormatUint(uint64(tx.ToID), 10),
		strconv.FormatFloat(tx.Amount, 'f', -1, 64),
		strconv.FormatInt(int64(tx.Label), 10),
	})
}

func writeFeatureSummary(outDir string, summary replaySummary) error {
	path := filepath.Join(outDir, "run_summary.json")
	file, err := createExclusive(path)
	if err != nil {
		return err
	}
	encoder := json.NewEncoder(file)
	encoder.SetIndent("", "  ")
	if err := encoder.Encode(summary); err != nil {
		_ = file.Close()
		return err
	}
	return file.Close()
}

func scoreArtifacts(outDir, modelPath, thresholdPath, featurePath, mappingPath, alertsPath string) error {
	if !withinDirectory(outDir, modelPath) || !withinDirectory(outDir, thresholdPath) || !withinDirectory(outDir, featurePath) || !withinDirectory(outDir, mappingPath) || !withinDirectory(outDir, alertsPath) {
		return fmt.Errorf("event-time scoring artifacts must stay within %q", outDir)
	}
	modelHash, err := sha256File(modelPath)
	if err != nil {
		return fmt.Errorf("hash event-time model: %w", err)
	}
	thresholdHash, err := sha256File(thresholdPath)
	if err != nil {
		return fmt.Errorf("hash event-time threshold: %w", err)
	}
	summaryPath := filepath.Join(outDir, "run_summary.json")
	var summary replaySummary
	summaryBytes, err := os.ReadFile(summaryPath)
	if err != nil {
		return fmt.Errorf("read feature-generation summary: %w", err)
	}
	if err := json.Unmarshal(summaryBytes, &summary); err != nil {
		return fmt.Errorf("decode feature-generation summary: %w", err)
	}
	thresholdBytes, err := os.ReadFile(thresholdPath)
	if err != nil {
		return err
	}
	threshold, err := strconv.ParseFloat(strings.TrimSpace(string(thresholdBytes)), 64)
	if err != nil || threshold < 0 || threshold > 1 || math.IsNaN(threshold) || math.IsInf(threshold, 0) {
		return fmt.Errorf("event-time threshold must be a finite value in [0,1]")
	}
	model, err := leaves.LGEnsembleFromFile(modelPath, true)
	if err != nil {
		return fmt.Errorf("load event-time LightGBM model: %w", err)
	}
	if model.NFeatures() != modelFeatureCount || model.NOutputGroups() != 1 {
		return fmt.Errorf("event-time model shape is features=%d outputs=%d, want 12 and 1", model.NFeatures(), model.NOutputGroups())
	}
	featureHashBefore, err := sha256File(featurePath)
	if err != nil {
		return err
	}
	mappingHashBefore, err := sha256File(mappingPath)
	if err != nil {
		return err
	}
	if summary.FeatureSHA256 != featureHashBefore || summary.OrderedMappingSHA256 != mappingHashBefore {
		return fmt.Errorf("event-time feature or mapping hash does not match its generation summary")
	}
	if _, err := os.Stat(alertsPath); err == nil {
		return fmt.Errorf("refusing to overwrite existing event-time alert output %q", alertsPath)
	} else if !errors.Is(err, os.ErrNotExist) {
		return err
	}
	alertFile, err := createExclusive(alertsPath)
	if err != nil {
		return err
	}
	alertBuffer := bufio.NewWriterSize(alertFile, 256*1024)
	alertWriter := csv.NewWriter(alertBuffer)
	if err := alertWriter.Write([]string{"EventTimePosition", "SourceRowPosition", "Timestamp", "FromID", "ToID", "Amount", "Probability", "Reasons", "Decision", "ReleaseStatus"}); err != nil {
		_ = alertFile.Close()
		return err
	}
	releaseStatus := resolveEventTimeReleaseStatus(filepath.Join(outDir, "release_status.json"), modelHash, thresholdHash)
	graphWindow := summary.GraphWindowSeconds
	if graphWindow <= 0 {
		graphWindow = defaultGraphWindowSecs
	}
	graphAccountCount := summary.GraphAccountCount
	if graphAccountCount <= 0 {
		graphAccountCount = defaultMaxAccounts
	}
	featureSchema := summary.FeatureSchema
	if featureSchema == "" {
		featureSchema = legacyFeatureSchema
	}
	rowsScored, alertCount, searchStats, maxWork, err := scoreAlignedFiles(featurePath, mappingPath, alertWriter, model, threshold, graphWindow, graphAccountCount, releaseStatus, featureSchema)
	alertWriter.Flush()
	if flushErr := alertWriter.Error(); err == nil && flushErr != nil {
		err = flushErr
	}
	if flushErr := alertBuffer.Flush(); err == nil && flushErr != nil {
		err = flushErr
	}
	if closeErr := alertFile.Close(); err == nil && closeErr != nil {
		err = closeErr
	}
	if err != nil {
		return err
	}
	featureHashAfter, err := sha256File(featurePath)
	if err != nil {
		return err
	}
	mappingHashAfter, err := sha256File(mappingPath)
	if err != nil {
		return err
	}
	if featureHashBefore != featureHashAfter || mappingHashBefore != mappingHashAfter {
		return fmt.Errorf("event-time feature/mapping inputs changed during scoring")
	}
	alertsHash, err := sha256File(alertsPath)
	if err != nil {
		return err
	}
	summary.Scoring = &scoringSummary{
		ModelPath:                    modelPath,
		ModelSHA256:                  modelHash,
		ModelFormat:                  "v4",
		LightGBMVersion:              "4.7.0",
		ThresholdPath:                thresholdPath,
		ThresholdSHA256:              thresholdHash,
		Threshold:                    threshold,
		AlertsPath:                   alertsPath,
		AlertsSHA256:                 alertsHash,
		RowsScored:                   rowsScored,
		AlertCount:                   alertCount,
		ReleaseStatus:                releaseStatus,
		TemporalSearchCounters:       searchStats,
		MaximumEdgesExaminedPerEvent: maxWork,
		ConfiguredWorkBudgetPerEvent: detectors.MaxTemporalSearchWorkPerTransaction,
		ConfiguredBranchingCap:       detectors.MaxTemporalBranching,
		WorkBudgetLimitReached:       searchStats.WorkBudgetExhaustions > 0,
		BranchingLimitReached:        searchStats.BranchingLimitHits > 0,
	}
	if err := writeJSONReplace(summaryPath, summary); err != nil {
		return err
	}
	fmt.Printf("Event-time scoring complete: rows=%d alerts=%d threshold=%.17g\n", rowsScored, alertCount, threshold)
	fmt.Printf("Temporal search counters: %+v\n", searchStats)
	fmt.Printf("Work-budget limit reached=%t; branching cap reached=%t; max examined/event=%d\n",
		searchStats.WorkBudgetExhaustions > 0, searchStats.BranchingLimitHits > 0, maxWork)
	fmt.Printf("Alerts: %s\n", alertsPath)
	return nil
}

func resolveEventTimeReleaseStatus(path, modelHash, thresholdHash string) string {
	data, err := os.ReadFile(path)
	if err != nil {
		return manualReviewOnly
	}
	var document eventTimeReleaseDocument
	if json.Unmarshal(data, &document) != nil || document.ReleaseStatus != "high_precision" || document.AutomatedActionsAllowed {
		return manualReviewOnly
	}
	evaluation := document.LatestEvaluation
	if document.ModelSHA256 != modelHash || document.ThresholdFileSHA256 != thresholdHash ||
		!evaluation.Passed || evaluation.AlertCount < 25 || evaluation.Precision < 0.90 || evaluation.WilsonLower < 0.90 ||
		evaluation.ThresholdSelectionEnd > evaluation.EvaluationStart {
		return manualReviewOnly
	}
	return "high_precision"
}

func writeJSONReplace(path string, value any) error {
	data, err := json.MarshalIndent(value, "", "  ")
	if err != nil {
		return err
	}
	data = append(data, '\n')
	tmp := path + ".tmp"
	file, err := os.OpenFile(tmp, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o644)
	if err != nil {
		return err
	}
	if _, err := file.Write(data); err != nil {
		_ = file.Close()
		_ = os.Remove(tmp)
		return err
	}
	if err := file.Close(); err != nil {
		_ = os.Remove(tmp)
		return err
	}
	return os.Rename(tmp, path)
}

func sha256File(path string) (string, error) {
	file, err := os.Open(path)
	if err != nil {
		return "", err
	}
	defer file.Close()
	hasher := sha256.New()
	if _, err := io.Copy(hasher, file); err != nil {
		return "", err
	}
	return hex.EncodeToString(hasher.Sum(nil)), nil
}

func mustHash(path string) string {
	hash, _ := sha256File(path)
	return hash
}

func withinDirectory(directory, path string) bool {
	base, err := filepath.Abs(directory)
	if err != nil {
		return false
	}
	absolute, err := filepath.Abs(path)
	if err != nil {
		return false
	}
	relative, err := filepath.Rel(base, absolute)
	return err == nil && relative != ".." && !strings.HasPrefix(relative, ".."+string(os.PathSeparator))
}
