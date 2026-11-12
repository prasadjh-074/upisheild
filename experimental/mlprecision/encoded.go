package mlprecision

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"github.com/dmitryikh/leaves"
	"math"
	"os"
)

type EncodedSchema struct {
	Version  string   `json:"version"`
	Names    []string `json:"names"`
	DType    string   `json:"dtype"`
	ModelSHA string   `json:"model_sha256"`
}
type EncodedPredictor struct {
	model *leaves.Ensemble
	size  int
}

func LoadEncoded(modelPath, schemaPath, expectedSchemaHash string) (*EncodedPredictor, error) {
	b, e := os.ReadFile(schemaPath)
	if e != nil {
		return nil, e
	}
	h := sha256.Sum256(b)
	if hex.EncodeToString(h[:]) != expectedSchemaHash {
		return nil, fmt.Errorf("schema hash mismatch")
	}
	var s EncodedSchema
	if e = json.Unmarshal(b, &s); e != nil {
		return nil, e
	}
	if s.Version != Version || s.DType != "float32" {
		return nil, fmt.Errorf("schema version/dtype mismatch")
	}
	data, e := os.ReadFile(modelPath)
	if e != nil {
		return nil, e
	}
	mh := sha256.Sum256(data)
	if hex.EncodeToString(mh[:]) != s.ModelSHA {
		return nil, fmt.Errorf("model hash mismatch")
	}
	model, e := leaves.LGEnsembleFromFile(modelPath, true)
	if e != nil {
		return nil, e
	}
	if model.NOutputGroups() != 1 || model.NFeatures() != len(s.Names) {
		return nil, fmt.Errorf("encoded feature/output dimension mismatch")
	}
	return &EncodedPredictor{model, len(s.Names)}, nil
}

// PredictEncoded does NOT compute the raw83features/preprocessing. This is an
// isolated precomputed-matrix parity tool, never a live serving contract.
func (p *EncodedPredictor) PredictEncoded(input []float64) (float64, error) {
	if len(input) != p.size {
		return 0, fmt.Errorf("feature count mismatch")
	}
	x := make([]float64, len(input))
	for i, v := range input {
		v = float64(float32(v))
		if math.IsNaN(v) || math.IsInf(v, 0) {
			return 0, fmt.Errorf("nonfinite float32 input")
		}
		x[i] = v
	}
	var out [1]float64
	if e := p.model.Predict(x, 0, out[:]); e != nil {
		return 0, e
	}
	if math.IsNaN(out[0]) || out[0] < 0 || out[0] > 1 {
		return 0, fmt.Errorf("invalid score")
	}
	return out[0], nil
}
