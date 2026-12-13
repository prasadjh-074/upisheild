package main

import (
	"bufio"
	"encoding/csv"
	"fmt"
	"io"
	"math"
	"os"
	"strconv"

	"upishield/internal/detectors"
	"upishield/internal/eventtime"
)

var transactionHeader = []string{"timestamp", "from_id", "to_id", "amount", "is_laundering"}
var mappingHeader = []string{"EventTimePosition", "SourceRowPosition", "Timestamp", "FromID", "ToID", "Amount", "Is_Laundering"}

func featureHeaders(schema string) ([]string, error) {
	switch schema {
	case legacyFeatureSchema, "":
		return detectors.GetFeatureHeaders(), nil
	case correctedFeatureSchema:
		return detectors.GetEventTimeV3FeatureHeaders(), nil
	default:
		return nil, fmt.Errorf("unknown feature schema %q", schema)
	}
}

func openTransactionReader(path string) (*os.File, *csv.Reader, error) {
	file, err := os.Open(path)
	if err != nil {
		return nil, nil, fmt.Errorf("open transaction CSV %q: %w", path, err)
	}
	reader := csv.NewReader(bufio.NewReaderSize(file, 4*1024*1024))
	header, err := reader.Read()
	if err != nil {
		_ = file.Close()
		return nil, nil, fmt.Errorf("read transaction CSV header: %w", err)
	}
	if !sameStrings(header, transactionHeader) {
		_ = file.Close()
		return nil, nil, fmt.Errorf("unexpected transaction header: %v", header)
	}
	return file, reader, nil
}

func readTransactions(path string) ([]eventtime.Transaction, uint32, error) {
	file, reader, err := openTransactionReader(path)
	if err != nil {
		return nil, 0, err
	}
	defer file.Close()
	transactions := make([]eventtime.Transaction, 0, 5_100_000)
	var maxAccount uint32
	for sourceRow := int64(0); ; sourceRow++ {
		record, readErr := reader.Read()
		if readErr == io.EOF {
			break
		}
		if readErr != nil {
			return nil, 0, fmt.Errorf("read source row %d: %w", sourceRow, readErr)
		}
		tx, err := parseTransaction(record, sourceRow)
		if err != nil {
			return nil, 0, err
		}
		if tx.FromID > maxAccount {
			maxAccount = tx.FromID
		}
		if tx.ToID > maxAccount {
			maxAccount = tx.ToID
		}
		transactions = append(transactions, tx)
	}
	return transactions, maxAccount, nil
}

func parseTransaction(record []string, sourceRow int64) (eventtime.Transaction, error) {
	if len(record) != 5 {
		return eventtime.Transaction{}, fmt.Errorf("source row %d has %d columns, want 5", sourceRow, len(record))
	}
	timestamp, err := strconv.ParseInt(record[0], 10, 64)
	if err != nil {
		return eventtime.Transaction{}, fmt.Errorf("parse timestamp at source row %d: %w", sourceRow, err)
	}
	fromID, err := strconv.ParseUint(record[1], 10, 32)
	if err != nil {
		return eventtime.Transaction{}, fmt.Errorf("parse sender ID at source row %d: %w", sourceRow, err)
	}
	toID, err := strconv.ParseUint(record[2], 10, 32)
	if err != nil {
		return eventtime.Transaction{}, fmt.Errorf("parse receiver ID at source row %d: %w", sourceRow, err)
	}
	amount, err := strconv.ParseFloat(record[3], 64)
	if err != nil || math.IsInf(amount, 0) || math.IsNaN(amount) {
		return eventtime.Transaction{}, fmt.Errorf("invalid amount at source row %d: %q", sourceRow, record[3])
	}
	label, err := strconv.ParseInt(record[4], 10, 8)
	if err != nil || (label != 0 && label != 1) {
		return eventtime.Transaction{}, fmt.Errorf("invalid label at source row %d: %q", sourceRow, record[4])
	}
	return eventtime.Transaction{
		Timestamp:         timestamp,
		FromID:            uint32(fromID),
		ToID:              uint32(toID),
		Amount:            amount,
		Label:             int8(label),
		SourceRowPosition: sourceRow,
	}, nil
}

type scoredTransaction struct {
	tx             eventtime.Transaction
	modelFeatures  []float64
	eventTimeIndex int64
}

func parseAlignedRow(mappingRow, featureRow []string, eventPosition int64, dst []float64) (scoredTransaction, error) {
	if len(mappingRow) != len(mappingHeader) || len(featureRow) != len(detectors.GetFeatureHeaders()) {
		return scoredTransaction{}, fmt.Errorf("event-time position %d has mapping/feature widths %d/%d", eventPosition, len(mappingRow), len(featureRow))
	}
	parseInt := func(value, field string) (int64, error) {
		parsed, err := strconv.ParseInt(value, 10, 64)
		if err != nil {
			return 0, fmt.Errorf("parse %s at event-time position %d: %w", field, eventPosition, err)
		}
		return parsed, nil
	}
	mappingPosition, err := parseInt(mappingRow[0], "EventTimePosition")
	if err != nil || mappingPosition != eventPosition {
		return scoredTransaction{}, fmt.Errorf("mapping position %q does not match expected %d", mappingRow[0], eventPosition)
	}
	sourcePosition, err := parseInt(mappingRow[1], "SourceRowPosition")
	if err != nil {
		return scoredTransaction{}, err
	}
	timestamp, err := parseInt(mappingRow[2], "Timestamp")
	if err != nil {
		return scoredTransaction{}, err
	}
	featureTimestamp, err := parseInt(featureRow[0], "feature Timestamp")
	if err != nil || timestamp != featureTimestamp {
		return scoredTransaction{}, fmt.Errorf("timestamp mismatch at event-time position %d: mapping=%d feature=%q", eventPosition, timestamp, featureRow[0])
	}
	from, err := strconv.ParseUint(mappingRow[3], 10, 32)
	if err != nil {
		return scoredTransaction{}, fmt.Errorf("parse sender at event-time position %d: %w", eventPosition, err)
	}
	to, err := strconv.ParseUint(mappingRow[4], 10, 32)
	if err != nil {
		return scoredTransaction{}, fmt.Errorf("parse receiver at event-time position %d: %w", eventPosition, err)
	}
	amount, err := strconv.ParseFloat(mappingRow[5], 64)
	if err != nil || math.IsNaN(amount) || math.IsInf(amount, 0) {
		return scoredTransaction{}, fmt.Errorf("invalid amount at event-time position %d", eventPosition)
	}
	label, err := strconv.ParseInt(mappingRow[6], 10, 8)
	if err != nil || (label != 0 && label != 1) || featureRow[len(featureRow)-1] != strconv.FormatInt(label, 10) {
		return scoredTransaction{}, fmt.Errorf("label mismatch at event-time position %d", eventPosition)
	}
	if featureRow[1] != strconv.FormatFloat(amount, 'f', 2, 64) {
		return scoredTransaction{}, fmt.Errorf("amount mismatch at event-time position %d", eventPosition)
	}
	if len(dst) != modelFeatureCount {
		return scoredTransaction{}, fmt.Errorf("model feature buffer has %d values, want %d", len(dst), modelFeatureCount)
	}
	for i := 0; i < modelFeatureCount; i++ {
		value, err := strconv.ParseFloat(featureRow[i+1], 64)
		if err != nil || math.IsNaN(value) || math.IsInf(value, 0) {
			return scoredTransaction{}, fmt.Errorf("invalid feature %d at event-time position %d", i, eventPosition)
		}
		dst[i] = value
	}
	tx := eventtime.Transaction{Timestamp: timestamp, FromID: uint32(from), ToID: uint32(to), Amount: amount, Label: int8(label), SourceRowPosition: sourcePosition}
	return scoredTransaction{tx: tx, eventTimeIndex: eventPosition}, nil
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
