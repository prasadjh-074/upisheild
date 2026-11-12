package mlprecision

import (
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"testing"
)

func TestEncodedArtifactGuards(t *testing.T) {
	model := "../../cmd/streamer/testdata/lgbm_v4_parity.txt"
	data, e := os.ReadFile(model)
	if e != nil {
		t.Fatal(e)
	}
	h := sha256.Sum256(data)
	names := make([]string, 12)
	s := EncodedSchema{Version: Version, DType: "float32", Names: names, ModelSHA: fmt.Sprintf("%x", h)}
	b, _ := json.Marshal(s)
	path := filepath.Join(t.TempDir(), "schema.json")
	os.WriteFile(path, b, 0644)
	sh := sha256.Sum256(b)
	p, e := LoadEncoded(model, path, fmt.Sprintf("%x", sh))
	if e != nil {
		t.Fatal(e)
	}
	if _, e = p.PredictEncoded([]float64{1}); e == nil {
		t.Fatal("wrong count accepted")
	}
	bad := make([]float64, 12)
	bad[0] = math.NaN()
	if _, e = p.PredictEncoded(bad); e == nil {
		t.Fatal("NaN accepted")
	}
	if _, e = LoadEncoded(model, path, "wrong"); e == nil {
		t.Fatal("schema hash accepted")
	}
	s.ModelSHA = "wrong"
	b, _ = json.Marshal(s)
	os.WriteFile(path, b, 0644)
	sh = sha256.Sum256(b)
	if _, e = LoadEncoded(model, path, fmt.Sprintf("%x", sh)); e == nil {
		t.Fatal("model hash accepted")
	}
}
