// Package lightgbm scores the 12-feature binary models used by the streamer
// and event-time commands.
package lightgbm

import (
	"fmt"
	"math"

	"github.com/dmitryikh/leaves"
)

// FeatureCount is the size of the shared 12-feature model input.
const FeatureCount = 12

// PredictProbability matches the Float32 feature precision used in training.
func PredictProbability(model *leaves.Ensemble, features []float64) (float64, error) {
	if len(features) != FeatureCount {
		return 0, fmt.Errorf("got %d features, want %d", len(features), FeatureCount)
	}
	var input [FeatureCount]float64
	for i, value := range features {
		if math.IsNaN(value) || math.IsInf(value, 0) {
			return 0, fmt.Errorf("feature %d is not finite", i)
		}
		input[i] = float64(float32(value))
		if math.IsInf(input[i], 0) {
			return 0, fmt.Errorf("feature %d exceeds Float32 range", i)
		}
	}
	var prediction [1]float64
	if err := model.Predict(input[:], 0, prediction[:]); err != nil {
		return 0, err
	}
	probability := prediction[0]
	if math.IsNaN(probability) || math.IsInf(probability, 0) || probability < 0 || probability > 1 {
		return 0, fmt.Errorf("invalid LightGBM probability %v", probability)
	}
	return probability, nil
}
