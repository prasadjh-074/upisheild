package main

import (
	"bufio"
	"encoding/csv"
	"fmt"
	"io"
	"os"
	"strconv"
	"strings"

	"upishield/internal/detectors"
	"upishield/internal/eventtime"
	"upishield/internal/graph"
	"upishield/internal/lightgbm"

	"github.com/dmitryikh/leaves"
)

func scoreAlignedFiles(featurePath, mappingPath string, alertWriter *csv.Writer, model *leaves.Ensemble, threshold float64, graphWindow int64, graphAccountCount int, releaseStatus, featureSchema string) (int64, int64, detectors.TemporalSearchStats, uint64, error) {
	featureFile, err := os.Open(featurePath)
	if err != nil {
		return 0, 0, detectors.TemporalSearchStats{}, 0, err
	}
	defer featureFile.Close()
	mappingFile, err := os.Open(mappingPath)
	if err != nil {
		return 0, 0, detectors.TemporalSearchStats{}, 0, err
	}
	defer mappingFile.Close()
	featureReader := csv.NewReader(bufio.NewReaderSize(featureFile, 4*1024*1024))
	mappingReader := csv.NewReader(bufio.NewReaderSize(mappingFile, 4*1024*1024))
	featureColumns, err := featureReader.Read()
	wantFeatureColumns, schemaErr := featureHeaders(featureSchema)
	if schemaErr != nil {
		return 0, 0, detectors.TemporalSearchStats{}, 0, schemaErr
	}
	if err != nil || !sameStrings(featureColumns, wantFeatureColumns) {
		return 0, 0, detectors.TemporalSearchStats{}, 0, fmt.Errorf("unexpected event-time feature header: %v", featureColumns)
	}
	mappingColumns, err := mappingReader.Read()
	if err != nil || !sameStrings(mappingColumns, mappingHeader) {
		return 0, 0, detectors.TemporalSearchStats{}, 0, fmt.Errorf("unexpected ordered mapping header: %v", mappingColumns)
	}
	graphState := graph.NewSlidingGraph(graphAccountCount, graphWindow)
	modelInput := make([]float64, modelFeatureCount)
	group := make([]scoredTransaction, 0, 256)
	var rows, alerts int64
	var searchStats detectors.TemporalSearchStats
	var maxWork uint64
	var previousTimestamp int64
	var previousSourceRow int64
	havePrevious := false

	processGroup := func() error {
		if len(group) == 0 {
			return nil
		}
		if featureSchema == correctedFeatureSchema {
			graphState.AdvanceTime(group[0].tx.Timestamp)
		}
		for i := range group {
			item := &group[i]
			probability, err := lightgbm.PredictProbability(model, item.modelFeatures)
			if err != nil {
				return fmt.Errorf("predict event-time row %d: %w", item.eventTimeIndex, err)
			}
			if probability < threshold {
				continue
			}
			codes, stats := detectors.DetectTemporalPatternsWithStats(graphState, compact(item.tx))
			addSearchStats(&searchStats, stats)
			if stats.EdgesExamined > maxWork {
				maxWork = stats.EdgesExamined
			}
			reasons := detectors.ExplainMLCandidate(item.modelFeatures, &graphState.Nodes[item.tx.FromID], &graphState.Nodes[item.tx.ToID], codes)
			decision := "manual_review_candidate"
			if releaseStatus == "high_precision" {
				decision = "high_precision_candidate"
			}
			if err := alertWriter.Write([]string{
				strconv.FormatInt(item.eventTimeIndex, 10),
				strconv.FormatInt(item.tx.SourceRowPosition, 10),
				strconv.FormatInt(item.tx.Timestamp, 10),
				strconv.FormatUint(uint64(item.tx.FromID), 10),
				strconv.FormatUint(uint64(item.tx.ToID), 10),
				strconv.FormatFloat(item.tx.Amount, 'f', -1, 64),
				strconv.FormatFloat(probability, 'g', -1, 64),
				strings.Join(reasons, ","),
				decision,
				releaseStatus,
			}); err != nil {
				return fmt.Errorf("write event-time alert for position %d: %w", item.eventTimeIndex, err)
			}
			alerts++
		}
		for i := range group {
			graphState.Ingest(compact(group[i].tx))
		}
		group = group[:0]
		return nil
	}

	for {
		mappingRow, mappingErr := mappingReader.Read()
		featureRow, featureErr := featureReader.Read()
		if mappingErr == io.EOF && featureErr == io.EOF {
			break
		}
		if mappingErr == io.EOF || featureErr == io.EOF {
			return rows, alerts, searchStats, maxWork, fmt.Errorf("event-time mapping/feature row count mismatch at position %d", rows)
		}
		if mappingErr != nil || featureErr != nil {
			return rows, alerts, searchStats, maxWork, fmt.Errorf("read aligned event-time row %d: mapping=%v feature=%v", rows, mappingErr, featureErr)
		}
		item, err := parseAlignedRow(mappingRow, featureRow, rows, modelInput)
		if err != nil {
			return rows, alerts, searchStats, maxWork, err
		}
		if havePrevious && (item.tx.Timestamp < previousTimestamp || (item.tx.Timestamp == previousTimestamp && item.tx.SourceRowPosition < previousSourceRow)) {
			return rows, alerts, searchStats, maxWork, fmt.Errorf("ordered mapping is not timestamp/source-row sorted at event-time position %d", rows)
		}
		if len(group) > 0 && item.tx.Timestamp != group[0].tx.Timestamp {
			if err := processGroup(); err != nil {
				return rows, alerts, searchStats, maxWork, err
			}
		}
		item.modelFeatures = append([]float64(nil), modelInput...)
		group = append(group, item)
		previousTimestamp, previousSourceRow, havePrevious = item.tx.Timestamp, item.tx.SourceRowPosition, true
		rows++
	}
	if err := processGroup(); err != nil {
		return rows, alerts, searchStats, maxWork, err
	}
	return rows, alerts, searchStats, maxWork, nil
}

func compact(tx eventtime.Transaction) graph.CompactTx {
	return graph.CompactTx{Timestamp: tx.Timestamp, FromID: tx.FromID, ToID: tx.ToID, Amount: tx.Amount}
}

func addSearchStats(dst *detectors.TemporalSearchStats, value detectors.TemporalSearchStats) {
	dst.SearchesPerformed += value.SearchesPerformed
	dst.EdgesExamined += value.EdgesExamined
	dst.BranchingLimitHits += value.BranchingLimitHits
	dst.WorkBudgetExhaustions += value.WorkBudgetExhaustions
	dst.PathsRejectedByTimestamp += value.PathsRejectedByTimestamp
	dst.PathsRejectedByAmount += value.PathsRejectedByAmount
}
