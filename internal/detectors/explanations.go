package detectors

import (
	"sort"

	"upishield/internal/graph"
)

// Model feature positions after Timestamp has been removed.
const (
	featureTxAmount = iota
	featureSenderInAmount
	featureSenderOutAmount
	featureSenderInDegree
	featureSenderOutDegree
	featureSenderPassRatio
	featureSenderHoldMinutes
	featureReceiverInAmount
	featureReceiverOutAmount
	featureReceiverInDegree
	featureReceiverOutDegree
	featureRuleHit
)

const (
	// MLRapidDrainMaxHoldMinutes calls a transfer rapid when the sender's
	// recorded holding interval is at most one hour.
	MLRapidDrainMaxHoldMinutes = 60
	// MLRapidDrainMinInboundAmount avoids calling low-volume activity a drain.
	MLRapidDrainMinInboundAmount = 1000.0
	// MLHighDegreeThreshold is the number of distinct active counterparties that
	// makes either endpoint's incoming or outgoing degree high for explanation.
	MLHighDegreeThreshold = 3
	// MLRuleHitThreshold recognizes the model's binary Rule_Hit feature as set.
	MLRuleHitThreshold = 0.5
)

// ExplainMLCandidate returns deterministic behavioral codes for an ML-positive
// transaction. These conditions explain observable features and graph state;
// they are not feature attribution and do not affect the ML decision trigger.
func ExplainMLCandidate(features []float64, sender, receiver *graph.AccountNode, temporalCodes []string) []string {
	if len(features) != 12 || sender == nil || receiver == nil {
		return nil
	}
	codes := make(map[string]struct{})
	if features[featureSenderHoldMinutes] <= MLRapidDrainMaxHoldMinutes &&
		features[featureSenderInAmount] >= MLRapidDrainMinInboundAmount &&
		features[featureSenderPassRatio] >= PassThruMinRatio {
		codes["ML_RAPID_DRAIN"] = struct{}{}
	}
	if sender.InDegree >= MLHighDegreeThreshold || receiver.InDegree >= MLHighDegreeThreshold {
		codes["ML_HIGH_IN_DEGREE"] = struct{}{}
	}
	if sender.OutDegree >= MLHighDegreeThreshold || receiver.OutDegree >= MLHighDegreeThreshold {
		codes["ML_HIGH_OUT_DEGREE"] = struct{}{}
	}
	if features[featureSenderInAmount] >= MinVolumeThreshold &&
		features[featureSenderPassRatio] >= PassThruMinRatio &&
		features[featureSenderPassRatio] <= PassThruMaxRatio {
		codes["ML_HIGH_PASSTHROUGH"] = struct{}{}
	}
	if features[featureRuleHit] >= MLRuleHitThreshold {
		codes["ML_RULE_HIT"] = struct{}{}
	}
	for _, code := range temporalCodes {
		if isTemporalReasonCode(code) {
			codes[code] = struct{}{}
		}
	}
	result := make([]string, 0, len(codes))
	for code := range codes {
		result = append(result, code)
	}
	sort.Strings(result)
	return result
}

func isTemporalReasonCode(code string) bool {
	if len(code) != len("CYCLE_3") && len(code) != len("CHAIN_3") {
		return false
	}
	if code[:6] == "CYCLE_" {
		return code == "CYCLE_3" || code == "CYCLE_4" || code == "CYCLE_5"
	}
	if code[:6] == "CHAIN_" {
		return code == "CHAIN_3" || code == "CHAIN_4" || code == "CHAIN_5"
	}
	return false
}
