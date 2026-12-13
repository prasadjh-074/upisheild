package main

import (
	"archive/zip"
	"bufio"
	"crypto/sha256"
	"encoding/binary"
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
	"slices"
	"strconv"
	"strings"
	"time"

	"upishield/internal/detectors"
	"upishield/internal/graph"
)

const (
	archiveHash = "7fff01cf6f8ed5f079489f4eb83e4cd6cbf0c12f4015363c1a978ccc7319406c"
	csvHash     = "5b71ce2ea7b47fe6f19da1aa151776b04ec74560a852c2c077df91d20b8b4ef9"
	rowCount    = 9504852
	window      = 86400
	pass        = 4
	chain       = 8
	cycle       = 16
)

var header = []string{"Time", "Date", "Sender_account", "Receiver_account", "Amount",
	"Payment_currency", "Received_currency", "Sender_bank_location", "Receiver_bank_location",
	"Payment_type", "Is_laundering", "Laundering_type"}

var amountColumns = [...]string{
	"log_sender_same_currency_outgoing_mean_24h",
	"log_receiver_same_currency_incoming_mean_24h",
	"log_amount_vs_sender_same_currency_outgoing_mean",
	"log_sender_same_currency_incoming_sum_24h",
	"amount_vs_latest_same_currency_incoming",
	"seconds_since_latest_same_currency_incoming",
}

type transfer struct {
	sender, receiver uint32
	currency         uint32 // 0 means the single amount has ambiguous denomination.
	tx               graph.CompactTx
}

type monetaryKey struct{ account, currency uint32 }

type metadata struct {
	Rows          int      `json:"rows"`
	Comparable    int      `json:"same_currency_rows"`
	Paths         int      `json:"rows_with_path_search"`
	BranchLimits  uint64   `json:"branch_limit_hits"`
	WorkLimits    uint64   `json:"work_budget_exhaustions"`
	AmountColumns []string `json:"amount_columns"`
	CSVHash       string   `json:"source_csv_sha256"`
}

type state struct {
	graph *graph.SlidingGraph
	ids   map[monetaryKey]uint32
	stats metadata
}

func newState() *state {
	return &state{graph: graph.NewSlidingGraph(0, window), ids: make(map[monetaryKey]uint32)}
}

func (s *state) id(account, currency uint32) uint32 {
	key := monetaryKey{account, currency}
	if id, ok := s.ids[key]; ok {
		return id
	}
	id := uint32(len(s.graph.Nodes))
	s.ids[key] = id
	s.graph.Nodes = append(s.graph.Nodes, graph.AccountNode{})
	return id
}

func (s *state) derive(row transfer) ([len(amountColumns)]float64, byte) {
	missing := math.NaN()
	values := [len(amountColumns)]float64{missing, missing, missing, missing, missing, missing}
	if row.currency == 0 {
		return values, 0
	}
	s.stats.Comparable++
	sender := &s.graph.Nodes[row.tx.FromID]
	receiver := &s.graph.Nodes[row.tx.ToID]
	if sender.OutTxCount > 0 {
		mean := sender.OutAmountWindow / float64(sender.OutTxCount)
		values[0] = math.Log1p(mean)
		values[2] = math.Log1p(row.tx.Amount) - values[0]
	}
	if receiver.InTxCount > 0 {
		values[1] = math.Log1p(receiver.InAmountWindow / float64(receiver.InTxCount))
	}
	if sender.InTxCount == 0 || row.sender == row.receiver {
		return values, 0
	}
	values[3] = math.Log1p(sender.InAmountWindow)
	prior := s.graph.RecentIncoming(row.tx.FromID, 1)[0]
	age := row.tx.Timestamp - prior.Timestamp
	values[5] = float64(age)
	var mask byte
	if prior.IncomingAmount() > 0 {
		values[4] = row.tx.Amount / prior.IncomingAmount()
		if age <= 3600 && values[4] >= 0.8 && values[4] <= 1.2 {
			mask |= pass
		}
	}
	codes, stats := detectors.DetectTemporalPatternsWithStats(s.graph, row.tx)
	s.stats.Paths++
	s.stats.BranchLimits += stats.BranchingLimitHits
	s.stats.WorkLimits += stats.WorkBudgetExhaustions
	for _, code := range codes {
		if strings.HasPrefix(code, "CHAIN_") {
			mask |= chain
		}
		if strings.HasPrefix(code, "CYCLE_") {
			mask |= cycle
		}
	}
	return values, mask
}

func (s *state) emitGroup(group []transfer, amounts, endpoints io.Writer) error {
	s.graph.AdvanceTime(group[0].tx.Timestamp)
	var featureBytes [4 * len(amountColumns)]byte
	var rowBytes [9]byte
	for _, row := range group {
		values, mask := s.derive(row)
		for i, value := range values {
			binary.LittleEndian.PutUint32(featureBytes[i*4:], math.Float32bits(float32(value)))
		}
		binary.LittleEndian.PutUint32(rowBytes[0:4], row.sender)
		binary.LittleEndian.PutUint32(rowBytes[4:8], row.receiver)
		rowBytes[8] = mask
		if _, err := amounts.Write(featureBytes[:]); err != nil {
			return err
		}
		if _, err := endpoints.Write(rowBytes[:]); err != nil {
			return err
		}
	}
	for _, row := range group {
		if row.currency != 0 && row.sender != row.receiver {
			s.graph.Ingest(row.tx)
		}
	}
	return nil
}

func assign(ids map[string]uint32, key string) uint32 {
	if id, ok := ids[key]; ok {
		return id
	}
	id := uint32(len(ids)) + 1
	ids[strings.Clone(key)] = id
	return id
}

func derive(csvInput io.Reader, rowInput io.Reader, formats map[string]byte, amounts, endpoints io.Writer) (metadata, error) {
	reader := csv.NewReader(csvInput)
	reader.ReuseRecord = true
	fields, err := reader.Read()
	if err != nil || len(fields) == 0 {
		return metadata{}, fmt.Errorf("read SAML-D header: %w", err)
	}
	fields[0] = strings.TrimPrefix(fields[0], "\ufeff")
	if !slices.Equal(fields, header) {
		return metadata{}, errors.New("unexpected SAML-D header")
	}
	index := bufio.NewReaderSize(rowInput, 1<<20)
	var record [13]byte
	s := newState()
	accounts, currencies := make(map[string]uint32), make(map[string]uint32)
	var group []transfer
	for position := 0; ; position++ {
		fields, err := reader.Read()
		if err == io.EOF {
			break
		}
		if err != nil {
			return metadata{}, err
		}
		stamp, err := time.Parse("2006-01-02 15:04:05", fields[1]+" "+fields[0])
		if err != nil {
			return metadata{}, err
		}
		ts := stamp.Unix()
		format, ok := formats[strings.ToLower(fields[9])]
		if _, err := io.ReadFull(index, record[:]); err != nil {
			return metadata{}, err
		}
		if !ok || ts != int64(binary.LittleEndian.Uint64(record[:8])) ||
			position != int(binary.LittleEndian.Uint32(record[8:12])) || format != record[12] {
			return metadata{}, fmt.Errorf("source-row alignment differs at %d", position)
		}
		if len(group) > 0 && ts != group[0].tx.Timestamp {
			if ts < group[0].tx.Timestamp {
				return metadata{}, errors.New("timestamps are out of order")
			}
			if err := s.emitGroup(group, amounts, endpoints); err != nil {
				return metadata{}, err
			}
			group = group[:0]
		}
		row := transfer{sender: assign(accounts, fields[2]), receiver: assign(accounts, fields[3]), tx: graph.CompactTx{Timestamp: ts}}
		if fields[5] == fields[6] && fields[5] != "" {
			amount, err := strconv.ParseFloat(fields[4], 64)
			if err != nil || math.IsNaN(amount) || math.IsInf(amount, 0) || amount < 0 {
				return metadata{}, fmt.Errorf("invalid amount at row %d", position)
			}
			row.currency = assign(currencies, fields[5])
			row.tx.FromID = s.id(row.sender, row.currency)
			row.tx.ToID = s.id(row.receiver, row.currency)
			row.tx.Amount = amount
		}
		group = append(group, row)
		s.stats.Rows++
	}
	if len(group) > 0 {
		if err := s.emitGroup(group, amounts, endpoints); err != nil {
			return metadata{}, err
		}
	}
	if _, err := index.ReadByte(); err != io.EOF {
		return metadata{}, errors.New("unexpected index suffix")
	}
	s.stats.AmountColumns = amountColumns[:]
	return s.stats, nil
}

func run(archive, bundle, out string) error {
	file, err := os.Open(archive)
	if err != nil {
		return err
	}
	defer file.Close()
	hasher := sha256.New()
	size, err := io.Copy(hasher, file)
	if err != nil {
		return err
	}
	if hex.EncodeToString(hasher.Sum(nil)) != archiveHash {
		return errors.New("archive checksum differs")
	}
	zipped, err := zip.NewReader(file, size)
	if err != nil {
		return err
	}
	if len(zipped.File) != 1 || zipped.File[0].Name != "SAML-D.csv" {
		return errors.New("unexpected archive contents")
	}
	member, err := zipped.File[0].Open()
	if err != nil {
		return err
	}
	defer member.Close()
	schemaBytes, err := os.ReadFile(filepath.Join(bundle, "schema.json"))
	if err != nil {
		return err
	}
	var schema struct {
		Formats []string `json:"payment_format_codes"`
	}
	if err := json.Unmarshal(schemaBytes, &schema); err != nil {
		return err
	}
	formats := make(map[string]byte)
	for i, name := range schema.Formats {
		formats[strings.ToLower(name)] = byte(i)
	}
	index, err := os.Open(filepath.Join(bundle, "rows.bin"))
	if err != nil {
		return err
	}
	defer index.Close()
	if err := os.Mkdir(out, 0700); err != nil {
		return err
	}
	amountFile, err := os.Create(filepath.Join(out, "amount.f32"))
	if err != nil {
		return err
	}
	defer amountFile.Close()
	endpointFile, err := os.Create(filepath.Join(out, "endpoints.bin"))
	if err != nil {
		return err
	}
	defer endpointFile.Close()
	amountWriter, endpointWriter := bufio.NewWriterSize(amountFile, 1<<20), bufio.NewWriterSize(endpointFile, 1<<20)
	hasher.Reset()
	report, err := derive(io.TeeReader(member, hasher), index, formats, amountWriter, endpointWriter)
	if err != nil {
		return err
	}
	report.CSVHash = hex.EncodeToString(hasher.Sum(nil))
	if report.CSVHash != csvHash || report.Rows != rowCount {
		return errors.New("source CSV checksum or row count differs")
	}
	if err := amountWriter.Flush(); err != nil {
		return err
	}
	if err := endpointWriter.Flush(); err != nil {
		return err
	}
	payload, err := json.MarshalIndent(report, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(filepath.Join(out, "metadata.json"), append(payload, '\n'), 0600)
}

func main() {
	archive := flag.String("archive", "", "Pinned SAML-D archive")
	bundle := flag.String("bundle", "", "Phase 2 SAML-D feature directory")
	out := flag.String("out", "", "New private output directory")
	flag.Parse()
	if err := run(*archive, *bundle, *out); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
