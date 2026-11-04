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
	"upishield/internal/eventtimev2"
	"upishield/internal/graph"

	"github.com/dmitryikh/leaves"
)

const v2FeatureCount = 14

var mappingHeader = []string{"EventTimePosition", "SourceRowPosition", "Timestamp", "FromID", "ToID", "Amount", "Is_Laundering"}
var featureHeader = []string{"Timestamp", "TxAmount", "Sender_InAmt24h", "Sender_OutAmt24h", "Sender_InDeg", "Sender_OutDeg", "Sender_PassRatio", "Sender_HoldMins", "Receiver_InAmt24h", "Receiver_OutAmt24h", "Receiver_InDeg", "Receiver_OutDeg", "Rule_Hit", "sender_inbound_lag_seconds", "sender_forwarded_amount_fraction_1h", "Is_Laundering"}

type summary struct {
	Pipeline                   string   `json:"pipeline"`
	SourceSHA256               string   `json:"source_sha256"`
	Rows                       int64    `json:"rows"`
	MappingSHA256              string   `json:"mapping_sha256"`
	FeaturesSHA256             string   `json:"features_sha256"`
	GraphWindowSeconds         int64    `json:"graph_window_seconds"`
	MaxAccount                 uint32   `json:"max_account"`
	FeatureSchema              []string `json:"feature_schema"`
	NoPriorInboundLag          int64    `json:"no_prior_inbound_lag_seconds"`
	ForwardedFractionClippedTo float64  `json:"forwarded_fraction_clipped_to"`
}

func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, "eventtimev2:", err)
		os.Exit(1)
	}
}

func run() error {
	mode := flag.String("mode", "batch", "batch or score")
	input := flag.String("input", "HI-Small_Clean.csv", "source transaction CSV")
	outDir := flag.String("out-dir", "event_time_v2", "isolated v2 output directory")
	model := flag.String("model", "", "v2 model path")
	threshold := flag.String("threshold-file", "", "v2 threshold path")
	features := flag.String("features", "", "v2 feature path")
	mapping := flag.String("mapping", "", "v2 mapping path")
	alerts := flag.String("alerts", "", "v2 alert path")
	flag.Parse()
	if *mode == "batch" {
		return build(*input, *outDir)
	}
	if *mode == "score" {
		return score(resolve(*model, filepath.Join(*outDir, "lgbm_model.txt")), resolve(*threshold, filepath.Join(*outDir, "lgbm_threshold.txt")), resolve(*features, filepath.Join(*outDir, "ml_features.csv")), resolve(*mapping, filepath.Join(*outDir, "ordered_transactions.csv")), resolve(*alerts, filepath.Join(*outDir, "ml_alerts.csv")), *outDir)
	}
	return fmt.Errorf("unknown mode %q", *mode)
}

func resolve(value, fallback string) string {
	if value == "" {
		return fallback
	}
	return value
}

func hashFile(path string) (string, error) {
	f, err := os.Open(path)
	if err != nil {
		return "", err
	}
	defer f.Close()
	h := sha256.New()
	if _, err := io.Copy(h, f); err != nil {
		return "", err
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}

func openExclusive(path string) (*os.File, error) {
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return nil, err
	}
	return os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o644)
}

func parseTx(row []string, source int64) (eventtime.Transaction, error) {
	if len(row) != 5 {
		return eventtime.Transaction{}, fmt.Errorf("source row %d has %d fields", source, len(row))
	}
	ts, err := strconv.ParseInt(row[0], 10, 64)
	if err != nil {
		return eventtime.Transaction{}, err
	}
	from, err := strconv.ParseUint(row[1], 10, 32)
	if err != nil {
		return eventtime.Transaction{}, err
	}
	to, err := strconv.ParseUint(row[2], 10, 32)
	if err != nil {
		return eventtime.Transaction{}, err
	}
	amount, err := strconv.ParseFloat(row[3], 64)
	if err != nil || math.IsNaN(amount) || math.IsInf(amount, 0) {
		return eventtime.Transaction{}, fmt.Errorf("invalid amount at source row %d", source)
	}
	label, err := strconv.ParseInt(row[4], 10, 8)
	if err != nil || (label != 0 && label != 1) {
		return eventtime.Transaction{}, fmt.Errorf("invalid label at source row %d", source)
	}
	return eventtime.Transaction{Timestamp: ts, FromID: uint32(from), ToID: uint32(to), Amount: amount, Label: int8(label), SourceRowPosition: source}, nil
}

func readAll(path string) ([]eventtime.Transaction, uint32, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, 0, err
	}
	defer f.Close()
	r := csv.NewReader(bufio.NewReaderSize(f, 4*1024*1024))
	header, err := r.Read()
	if err != nil {
		return nil, 0, err
	}
	if strings.Join(header, ",") != "timestamp,from_id,to_id,amount,is_laundering" {
		return nil, 0, fmt.Errorf("unexpected source header %v", header)
	}
	txs := make([]eventtime.Transaction, 0, 5_100_000)
	var max uint32
	for row := int64(0); ; row++ {
		rec, e := r.Read()
		if e == io.EOF {
			break
		}
		if e != nil {
			return nil, 0, e
		}
		tx, e := parseTx(rec, row)
		if e != nil {
			return nil, 0, e
		}
		txs = append(txs, tx)
		if tx.FromID > max {
			max = tx.FromID
		}
		if tx.ToID > max {
			max = tx.ToID
		}
	}
	eventtime.SortTransactions(txs)
	return txs, max, nil
}

func build(input, outDir string) error {
	if _, err := os.Stat(filepath.Join(outDir, "ml_features.csv")); err == nil {
		return fmt.Errorf("v2 feature output already exists; refusing overwrite")
	}
	sourceHash, err := hashFile(input)
	if err != nil {
		return err
	}
	txs, maxAccount, err := readAll(input)
	if err != nil {
		return err
	}
	mapFile, err := openExclusive(filepath.Join(outDir, "ordered_transactions.csv"))
	if err != nil {
		return err
	}
	featFile, err := openExclusive(filepath.Join(outDir, "ml_features.csv"))
	if err != nil {
		_ = mapFile.Close()
		return err
	}
	mw, fw := csv.NewWriter(bufio.NewWriterSize(mapFile, 256*1024)), csv.NewWriter(bufio.NewWriterSize(featFile, 256*1024))
	if err := mw.Write(mappingHeader); err != nil {
		return err
	}
	if err := fw.Write(featureHeader); err != nil {
		return err
	}
	g := graph.NewSlidingGraph(int(maxAccount)+1, 7*24*60*60)
	state := eventtimev2.NewState(int(maxAccount) + 1)
	var pos int64
	for start := 0; start < len(txs); {
		end, ts := start+1, txs[start].Timestamp
		for end < len(txs) && txs[end].Timestamp == ts {
			end++
		}
		for i := start; i < end; i++ {
			tx := txs[i]
			compact := graph.CompactTx{Timestamp: tx.Timestamp, FromID: tx.FromID, ToID: tx.ToID, Amount: tx.Amount}
			base := detectors.ExtractFeatures(compact, &g.Nodes[tx.FromID], &g.Nodes[tx.ToID])
			lag, frac, e := state.Features(ts, tx.FromID, tx.Amount)
			if e != nil {
				return e
			}
			row := append(base, strconv.FormatInt(lag, 10), strconv.FormatFloat(frac, 'f', 6, 64), strconv.Itoa(int(tx.Label)))
			if e := fw.Write(row); e != nil {
				return e
			}
			if e := mw.Write([]string{strconv.FormatInt(pos, 10), strconv.FormatInt(tx.SourceRowPosition, 10), strconv.FormatInt(tx.Timestamp, 10), strconv.FormatUint(uint64(tx.FromID), 10), strconv.FormatUint(uint64(tx.ToID), 10), strconv.FormatFloat(tx.Amount, 'f', -1, 64), strconv.Itoa(int(tx.Label))}); e != nil {
				return e
			}
			pos++
		}
		for i := start; i < end; i++ {
			tx := txs[i]
			compact := graph.CompactTx{Timestamp: tx.Timestamp, FromID: tx.FromID, ToID: tx.ToID, Amount: tx.Amount}
			g.Ingest(compact)
		}
		group := make([]graph.CompactTx, 0, end-start)
		for i := start; i < end; i++ {
			tx := txs[i]
			group = append(group, graph.CompactTx{Timestamp: tx.Timestamp, FromID: tx.FromID, ToID: tx.ToID, Amount: tx.Amount})
		}
		if err := state.ApplyGroup(ts, group); err != nil {
			return err
		}
		start = end
	}
	mw.Flush()
	fw.Flush()
	if err := mw.Error(); err != nil {
		return err
	}
	if err := fw.Error(); err != nil {
		return err
	}
	if err := mapFile.Close(); err != nil {
		return err
	}
	if err := featFile.Close(); err != nil {
		return err
	}
	mappingHash, _ := hashFile(filepath.Join(outDir, "ordered_transactions.csv"))
	featureHash, _ := hashFile(filepath.Join(outDir, "ml_features.csv"))
	doc := summary{Pipeline: "event_time_v2", SourceSHA256: sourceHash, Rows: int64(len(txs)), MappingSHA256: mappingHash, FeaturesSHA256: featureHash, GraphWindowSeconds: 7 * 24 * 60 * 60, MaxAccount: maxAccount, FeatureSchema: featureHeader, NoPriorInboundLag: eventtimev2.NoPriorInboundLag, ForwardedFractionClippedTo: eventtimev2.ForwardedFractionMax}
	b, _ := json.MarshalIndent(doc, "", "  ")
	f, err := openExclusive(filepath.Join(outDir, "run_summary.json"))
	if err != nil {
		return err
	}
	_, err = f.Write(append(b, '\n'))
	_ = f.Close()
	if err != nil {
		return err
	}
	fmt.Printf("v2 feature replay complete: rows=%d mapping=%s features=%s\n", len(txs), mappingHash, featureHash)
	return nil
}

func score(modelPath, thresholdPath, featurePath, mappingPath, alertsPath, outDir string) error {
	model, err := leaves.LGEnsembleFromFile(modelPath, true)
	if err != nil {
		return err
	}
	if model.NFeatures() != v2FeatureCount {
		return fmt.Errorf("v2 model has %d features, want %d", model.NFeatures(), v2FeatureCount)
	}
	thresholdBytes, err := os.ReadFile(thresholdPath)
	if err != nil {
		return err
	}
	threshold, err := strconv.ParseFloat(strings.TrimSpace(string(thresholdBytes)), 64)
	if err != nil {
		return err
	}
	ff, err := os.Open(featurePath)
	if err != nil {
		return err
	}
	defer ff.Close()
	mf, err := os.Open(mappingPath)
	if err != nil {
		return err
	}
	defer mf.Close()
	fr, mr := csv.NewReader(bufio.NewReaderSize(ff, 4*1024*1024)), csv.NewReader(bufio.NewReaderSize(mf, 4*1024*1024))
	fh, err := fr.Read()
	if err != nil || strings.Join(fh, ",") != strings.Join(featureHeader, ",") {
		return fmt.Errorf("unexpected v2 feature header")
	}
	mh, err := mr.Read()
	if err != nil || strings.Join(mh, ",") != strings.Join(mappingHeader, ",") {
		return fmt.Errorf("unexpected v2 mapping header")
	}
	af, err := openExclusive(alertsPath)
	if err != nil {
		return err
	}
	aw := csv.NewWriter(bufio.NewWriterSize(af, 256*1024))
	_ = aw.Write([]string{"EventTimePosition", "SourceRowPosition", "Timestamp", "FromID", "ToID", "Amount", "Probability", "Decision", "ReleaseStatus"})
	var rows, alerts int64
	vals := make([]float64, v2FeatureCount)
	for {
		frow, fe := fr.Read()
		mrow, me := mr.Read()
		if fe == io.EOF && me == io.EOF {
			break
		}
		if fe == io.EOF || me == io.EOF {
			return fmt.Errorf("feature/mapping count mismatch at %d", rows)
		}
		if fe != nil || me != nil {
			return fmt.Errorf("read aligned row %d", rows)
		}
		if len(frow) != len(featureHeader) || len(mrow) != len(mappingHeader) {
			return fmt.Errorf("bad aligned row %d", rows)
		}
		if frow[0] != mrow[2] || mrow[0] != strconv.FormatInt(rows, 10) || frow[len(frow)-1] != mrow[len(mrow)-1] {
			return fmt.Errorf("feature/mapping alignment mismatch at event-time position %d", rows)
		}
		for i := 0; i < v2FeatureCount; i++ {
			v, e := strconv.ParseFloat(frow[i+1], 64)
			if e != nil {
				return e
			}
			vals[i] = v
		}
		p, e := predict(model, vals)
		if e != nil {
			return e
		}
		if p >= threshold {
			if e := aw.Write([]string{mrow[0], mrow[1], mrow[2], mrow[3], mrow[4], mrow[5], strconv.FormatFloat(p, 'g', -1, 64), "manual_review_candidate", "manual_review_only"}); e != nil {
				return e
			}
			alerts++
		}
		rows++
	}
	aw.Flush()
	if err := aw.Error(); err != nil {
		return err
	}
	if err := af.Close(); err != nil {
		return err
	}
	ah, _ := hashFile(alertsPath)
	result := map[string]any{"rows_scored": rows, "alert_count": alerts, "threshold": threshold, "release_status": "manual_review_only", "alerts_sha256": ah}
	if err := writeParity(model, filepath.Join(outDir, "parity_fixture.json"), filepath.Join(outDir, "parity_result.json")); err != nil {
		return err
	}
	b, _ := json.MarshalIndent(result, "", "  ")
	pf, err := openExclusive(filepath.Join(outDir, "score_summary.json"))
	if err != nil {
		return err
	}
	_, err = pf.Write(append(b, '\n'))
	_ = pf.Close()
	fmt.Printf("v2 scoring complete: rows=%d alerts=%d\n", rows, alerts)
	return err
}

func predict(model *leaves.Ensemble, values []float64) (float64, error) {
	if len(values) != model.NFeatures() {
		return 0, fmt.Errorf("got %d model features, want %d", len(values), model.NFeatures())
	}
	input := make([]float64, len(values))
	for i, value := range values {
		if math.IsNaN(value) || math.IsInf(value, 0) {
			return 0, fmt.Errorf("feature %d is not finite", i)
		}
		input[i] = float64(float32(value))
	}
	out := make([]float64, model.NOutputGroups())
	if err := model.Predict(input, 0, out); err != nil {
		return 0, err
	}
	return out[0], nil
}

type parityFixture struct {
	Samples []struct {
		Features          []float64 `json:"features"`
		PythonProbability float64   `json:"python_probability"`
	} `json:"samples"`
}

func writeParity(model *leaves.Ensemble, fixturePath, resultPath string) error {
	data, err := os.ReadFile(fixturePath)
	if errors.Is(err, os.ErrNotExist) {
		return nil
	}
	if err != nil {
		return err
	}
	var fixture parityFixture
	if err := json.Unmarshal(data, &fixture); err != nil {
		return err
	}
	maxErr := 0.0
	for _, s := range fixture.Samples {
		p, err := predict(model, s.Features)
		if err != nil {
			return err
		}
		if d := math.Abs(p - s.PythonProbability); d > maxErr {
			maxErr = d
		}
	}
	b, _ := json.MarshalIndent(map[string]any{"samples": len(fixture.Samples), "max_absolute_error": maxErr, "tolerance": 1e-12, "passed": maxErr <= 1e-12}, "", "  ")
	f, err := openExclusive(resultPath)
	if err != nil {
		return err
	}
	_, err = f.Write(append(b, '\n'))
	_ = f.Close()
	return err
}
