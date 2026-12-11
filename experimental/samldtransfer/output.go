package samldtransfer

import (
	"bufio"
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"math"
	"os"
	"path/filepath"
)

type FileSummary struct {
	Bytes  int64  `json:"bytes"`
	SHA256 string `json:"sha256"`
}

type Manifest struct {
	Version  string      `json:"version"`
	Source   InputStats  `json:"source"`
	Replay   ReplayStats `json:"replay"`
	Shape    [2]int      `json:"feature_shape"`
	Schema   FileSummary `json:"schema_json"`
	Features FileSummary `json:"features_f32"`
	Index    FileSummary `json:"rows_bin"`
}

func writeBytes(path string, data []byte) (FileSummary, error) {
	if err := os.WriteFile(path, data, 0o600); err != nil {
		return FileSummary{}, err
	}
	h := sha256.Sum256(data)
	return FileSummary{Bytes: int64(len(data)), SHA256: hex.EncodeToString(h[:])}, nil
}

func WriteBundle(input Input, out string) (Manifest, error) {
	if out == "" {
		return Manifest{}, fmt.Errorf("output directory is required")
	}
	if err := os.Mkdir(out, 0o700); err != nil {
		return Manifest{}, fmt.Errorf("create new output directory: %w", err)
	}
	open := func(name string) (*os.File, error) {
		return os.OpenFile(filepath.Join(out, name), os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0o600)
	}
	featureFile, err := open("features.f32")
	if err != nil {
		return Manifest{}, err
	}
	defer featureFile.Close()
	indexFile, err := open("rows.bin")
	if err != nil {
		return Manifest{}, err
	}
	defer indexFile.Close()
	featureHash, indexHash := sha256.New(), sha256.New()
	features := bufio.NewWriterSize(io.MultiWriter(featureFile, featureHash), 1<<20)
	index := bufio.NewWriterSize(io.MultiWriter(indexFile, indexHash), 1<<20)
	var featureBytes [4 * FeatureCount]byte
	var indexBytes [IndexRecordBytes]byte
	stats, err := Replay(input.Events, input.Stats.Accounts, func(row Event, values []float32) error {
		for j, x := range values {
			binary.LittleEndian.PutUint32(featureBytes[j*4:], math.Float32bits(x))
		}
		binary.LittleEndian.PutUint64(indexBytes[:], uint64(row.Timestamp))
		binary.LittleEndian.PutUint32(indexBytes[8:], row.SourceRow)
		indexBytes[12] = row.Format
		if _, err := features.Write(featureBytes[:]); err != nil {
			return err
		}
		_, err := index.Write(indexBytes[:])
		return err
	})
	if err != nil {
		return Manifest{}, err
	}
	if err := features.Flush(); err != nil {
		return Manifest{}, err
	}
	if err := index.Flush(); err != nil {
		return Manifest{}, err
	}
	if err := featureFile.Close(); err != nil {
		return Manifest{}, err
	}
	if err := indexFile.Close(); err != nil {
		return Manifest{}, err
	}
	schema, err := json.MarshalIndent(FeatureSchema(), "", "  ")
	if err != nil {
		return Manifest{}, err
	}
	schemaSummary, err := writeBytes(filepath.Join(out, "schema.json"), append(schema, '\n'))
	if err != nil {
		return Manifest{}, err
	}
	manifest := Manifest{
		Version: Version, Source: input.Stats, Replay: stats, Shape: [2]int{stats.Rows, FeatureCount}, Schema: schemaSummary,
		Features: FileSummary{Bytes: int64(stats.Rows) * int64(len(featureBytes)), SHA256: hex.EncodeToString(featureHash.Sum(nil))},
		Index:    FileSummary{Bytes: int64(stats.Rows) * int64(len(indexBytes)), SHA256: hex.EncodeToString(indexHash.Sum(nil))},
	}
	serialized, err := json.MarshalIndent(manifest, "", "  ")
	if err != nil {
		return Manifest{}, err
	}
	// A bundle is usable only when its manifest has been published.
	pending := filepath.Join(out, "manifest.partial")
	if _, err := writeBytes(pending, append(serialized, '\n')); err != nil {
		return Manifest{}, err
	}
	if err := os.Rename(pending, filepath.Join(out, "manifest.json")); err != nil {
		return Manifest{}, err
	}
	return manifest, nil
}
