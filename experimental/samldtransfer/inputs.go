package samldtransfer

import (
	"archive/zip"
	"crypto/sha256"
	"encoding/csv"
	"encoding/hex"
	"fmt"
	"io"
	"os"
	"slices"
	"strings"
	"time"
)

const IBM = "ibm-hi-small"
const SAMLD = "saml-d-v2"

var ibmHeader = []string{"Timestamp", "From Bank", "Account", "To Bank", "Account", "Amount Received", "Receiving Currency", "Amount Paid", "Payment Currency", "Payment Format", "Is Laundering"}
var samldHeader = []string{"Time", "Date", "Sender_account", "Receiver_account", "Amount", "Payment_currency", "Received_currency", "Sender_bank_location", "Receiver_bank_location", "Payment_type", "Is_laundering", "Laundering_type"}

type InputConfig struct {
	Dataset      string
	Path         string
	CSVHash      string
	ArchiveHash  string
	ExpectedRows int
}

type Input struct {
	Events []Event
	Stats  InputStats
}

type InputStats struct {
	Dataset              string         `json:"dataset"`
	CSVHash              string         `json:"source_csv_sha256"`
	ArchiveHash          string         `json:"source_archive_sha256,omitempty"`
	Accounts             int            `json:"unique_accounts"`
	SourceTimeInversions int            `json:"source_adjacent_timestamp_inversions"`
	PaymentFormats       map[string]int `json:"payment_format_counts"`
	FirstTimestamp       int64          `json:"first_timestamp"`
	LastTimestamp        int64          `json:"last_timestamp"`
}

type accountKey struct{ Bank, Account string }

func formatCode(s string) (uint8, bool) {
	for code, label := range formatNames {
		if strings.EqualFold(s, label) {
			return uint8(code), true
		}
	}
	return 0, false
}

func readCSV(dataset string, input io.Reader, expectedRows int) (Input, error) {
	header := ibmHeader
	if dataset == SAMLD {
		header = samldHeader
	}
	reader := csv.NewReader(input)
	reader.ReuseRecord = true
	fields, err := reader.Read()
	if err != nil {
		return Input{}, fmt.Errorf("read input header: %w", err)
	}
	if len(fields) > 0 {
		fields[0] = strings.TrimPrefix(fields[0], "\ufeff")
	}
	if !slices.Equal(fields, header) {
		return Input{}, fmt.Errorf("unexpected CSV header for %s", dataset)
	}
	ids := make(map[accountKey]uint32)
	accountID := func(key accountKey) uint32 {
		if id, ok := ids[key]; ok {
			return id
		}
		// Keep only key bytes. CSV fields can share the full raw record buffer.
		id := uint32(len(ids))
		ids[accountKey{strings.Clone(key.Bank), strings.Clone(key.Account)}] = id
		return id
	}
	stats := InputStats{Dataset: dataset, PaymentFormats: make(map[string]int)}
	events := make([]Event, 0, expectedRows)
	for {
		row, err := reader.Read()
		if err == io.EOF {
			break
		}
		if err != nil {
			return Input{}, fmt.Errorf("read source row %d: %w", len(events), err)
		}
		var ts time.Time
		var left, right accountKey
		var payment string
		if dataset == IBM {
			ts, err = time.Parse("2006/01/02 15:04", row[0])
			left, right = accountKey{row[1], row[2]}, accountKey{row[3], row[4]}
			payment = row[9]
			if left.Bank == "" || right.Bank == "" {
				return Input{}, fmt.Errorf("missing bank key at source row %d", len(events))
			}
		} else {
			ts, err = time.Parse("2006-01-02 15:04:05", row[1]+" "+row[0])
			left, right = accountKey{Account: row[2]}, accountKey{Account: row[3]}
			payment = row[9]
		}
		if err != nil || strings.TrimSpace(left.Account) == "" || strings.TrimSpace(right.Account) == "" {
			return Input{}, fmt.Errorf("invalid time or account key at source row %d", len(events))
		}
		code, ok := formatCode(payment)
		if !ok {
			return Input{}, fmt.Errorf("unmapped payment format at source row %d", len(events))
		}
		if len(events) == 1<<24 {
			return Input{}, fmt.Errorf("dataset exceeds exact float32 count range")
		}
		stamp := ts.Unix()
		if len(events) > 0 && stamp < events[len(events)-1].Timestamp {
			stats.SourceTimeInversions++
		}
		events = append(events, Event{Timestamp: stamp, Sender: accountID(left), Receiver: accountID(right), SourceRow: uint32(len(events)), Format: code})
		stats.PaymentFormats[formatNames[code]]++
	}
	if len(events) == 0 || (expectedRows > 0 && len(events) != expectedRows) {
		return Input{}, fmt.Errorf("input row count %d differs from expected %d", len(events), expectedRows)
	}
	if stats.SourceTimeInversions > 0 {
		slices.SortFunc(events, eventCompare)
	}
	stats.Accounts = len(ids)
	stats.FirstTimestamp, stats.LastTimestamp = events[0].Timestamp, events[len(events)-1].Timestamp
	return Input{Events: events, Stats: stats}, nil
}

func Load(config InputConfig) (Input, error) {
	if config.Dataset != IBM && config.Dataset != SAMLD {
		return Input{}, fmt.Errorf("dataset must be %s or %s", IBM, SAMLD)
	}
	if len(config.CSVHash) != 64 || config.ExpectedRows < 0 || config.ExpectedRows > 1<<24 {
		return Input{}, fmt.Errorf("a CSV SHA-256 and valid expected row count are required")
	}
	f, err := os.Open(config.Path)
	if err != nil {
		return Input{}, err
	}
	defer f.Close()
	var source io.Reader = f
	var archiveDigest string
	if config.Dataset == SAMLD {
		if len(config.ArchiveHash) != 64 {
			return Input{}, fmt.Errorf("SAML-D requires the verified archive SHA-256")
		}
		stat, err := f.Stat()
		if err != nil {
			return Input{}, err
		}
		h := sha256.New()
		if _, err := io.Copy(h, f); err != nil {
			return Input{}, err
		}
		archiveDigest = hex.EncodeToString(h.Sum(nil))
		if archiveDigest != config.ArchiveHash {
			return Input{}, fmt.Errorf("archive SHA-256 mismatch")
		}
		z, err := zip.NewReader(f, stat.Size())
		if err != nil {
			return Input{}, err
		}
		if len(z.File) != 1 || z.File[0].Name != "SAML-D.csv" {
			return Input{}, fmt.Errorf("unexpected SAML-D archive member")
		}
		member, err := z.File[0].Open()
		if err != nil {
			return Input{}, err
		}
		defer member.Close()
		source = member
	}
	h := sha256.New()
	loaded, err := readCSV(config.Dataset, io.TeeReader(source, h), config.ExpectedRows)
	if err != nil {
		return Input{}, err
	}
	loaded.Stats.CSVHash = hex.EncodeToString(h.Sum(nil))
	if loaded.Stats.CSVHash != config.CSVHash {
		return Input{}, fmt.Errorf("source CSV SHA-256 mismatch")
	}
	loaded.Stats.ArchiveHash = archiveDigest
	return loaded, nil
}
