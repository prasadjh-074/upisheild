package main

import (
	"bufio"
	"encoding/csv"
	"fmt"
	"io"
	"math"
	"os"
	"strconv"

	"upishield/internal/graph"
)

func openTransactionCSV(path string) (*os.File, *csv.Reader, error) {
	inFile, err := os.Open(path)
	if err != nil {
		return nil, nil, fmt.Errorf("open input CSV %q: %w", path, err)
	}
	reader := csv.NewReader(bufio.NewReaderSize(inFile, 4*1024*1024))
	if _, err := reader.Read(); err != nil {
		_ = inFile.Close()
		return nil, nil, fmt.Errorf("read input CSV header: %w", err)
	}
	return inFile, reader, nil
}

func readStreamTransaction(reader *csv.Reader, transactionNumber int64) (graph.CompactTx, string, error) {
	row, err := reader.Read()
	if err == io.EOF {
		return graph.CompactTx{}, "", io.EOF
	}
	if err != nil {
		return graph.CompactTx{}, "", fmt.Errorf("read transaction %d: %w", transactionNumber, err)
	}
	if len(row) < 5 {
		return graph.CompactTx{}, "", fmt.Errorf("transaction %d has %d columns, want at least 5", transactionNumber, len(row))
	}

	ts, err := strconv.ParseInt(row[0], 10, 64)
	if err != nil {
		return graph.CompactTx{}, "", fmt.Errorf("parse timestamp at transaction %d: %w", transactionNumber, err)
	}
	fromID, err := strconv.ParseUint(row[1], 10, 32)
	if err != nil {
		return graph.CompactTx{}, "", fmt.Errorf("parse sender ID at transaction %d: %w", transactionNumber, err)
	}
	toID, err := strconv.ParseUint(row[2], 10, 32)
	if err != nil {
		return graph.CompactTx{}, "", fmt.Errorf("parse receiver ID at transaction %d: %w", transactionNumber, err)
	}
	amount, err := strconv.ParseFloat(row[3], 64)
	if err != nil || math.IsNaN(amount) || math.IsInf(amount, 0) {
		return graph.CompactTx{}, "", fmt.Errorf("invalid amount at transaction %d: %q", transactionNumber, row[3])
	}

	tx := graph.CompactTx{Timestamp: ts, FromID: uint32(fromID), ToID: uint32(toID), Amount: amount}
	return tx, row[4], nil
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
