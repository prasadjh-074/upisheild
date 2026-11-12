package detectors

import (
	"fmt"
	"math"
	"strings"
	"upishield/internal/graph"
)

// Configurable thresholds based on your synopsis
const (
	FanInThreshold     = 3    // >= 3 unique senders
	FanOutThreshold    = 3    // >= 3 unique receivers
	PassThruMinRatio   = 0.80 // Out / In >= 80%
	PassThruMaxRatio   = 1.20 // Out / In <= 120%
	MinVolumeThreshold = 5000 // Minimum amount to trigger pass-through
)

// CheckMuleRisk evaluates a single account for money laundering patterns
func CheckMuleRisk(acctID uint32, node *graph.AccountNode) (bool, string) {
	return checkMuleRisk(acctID, node, 0)
}

// CheckMuleRiskForTransaction evaluates the account using rolling state plus
// the current edge, without mutating the graph. The caller can therefore
// derive every row in a timestamp group from the same pre-group state while
// still detecting a rule triggered by the row currently being processed.
func CheckMuleRiskForTransaction(acctID uint32, node *graph.AccountNode, tx graph.CompactTx) (bool, string) {
	projected := graph.ProjectAccountNode(node, acctID, tx)
	return checkMuleRisk(acctID, &projected, tx.Timestamp)
}

// RuleSignalCodesForTransaction returns individual rule signals before the
// production two-signal alert gate. It is intended for offline detector
// ablation analysis, not for creating production alerts.
func RuleSignalCodesForTransaction(acctID uint32, node *graph.AccountNode, tx graph.CompactTx) []string {
	projected := graph.ProjectAccountNode(node, acctID, tx)
	var reasons []string
	if projected.InAmountWindow >= MinVolumeThreshold {
		ratio := projected.OutAmountWindow / projected.InAmountWindow
		if ratio >= PassThruMinRatio && ratio <= PassThruMaxRatio {
			reasons = append(reasons, fmt.Sprintf("PASSTHRU_%d", int(math.Round(ratio*100))))
		}
	}
	if projected.InDegree >= FanInThreshold {
		reasons = append(reasons, fmt.Sprintf("FANIN_%d", projected.InDegree))
	}
	if projected.OutDegree >= FanOutThreshold {
		reasons = append(reasons, fmt.Sprintf("FANOUT_%d", projected.OutDegree))
	}
	return reasons
}

func checkMuleRisk(acctID uint32, node *graph.AccountNode, detectionTimestamp int64) (bool, string) {
	var reasons []string

	// 1. Check Pass-Through Ratio (Money In ≈ Money Out)
	if node.InAmountWindow >= MinVolumeThreshold {
		ratio := node.OutAmountWindow / node.InAmountWindow
		if ratio >= PassThruMinRatio && ratio <= PassThruMaxRatio {
			// Format as PASSTHRU_XX using nearest-integer percentage, so
			// 57,500 / 60,000 = 95.833...% is PASSTHRU_96.
			reasons = append(reasons, fmt.Sprintf("PASSTHRU_%d", int(math.Round(ratio*100))))
		}
	}

	// Degree counters are maintained incrementally from active peer reference
	// counts, so repeated transfers to one counterparty count only once.
	numSenders := node.InDegree
	numReceivers := node.OutDegree

	// 3. Trigger Fan-In / Fan-Out Rules
	if numSenders >= FanInThreshold {
		reasons = append(reasons, fmt.Sprintf("FANIN_%d", numSenders))
	}
	if numReceivers >= FanOutThreshold {
		reasons = append(reasons, fmt.Sprintf("FANOUT_%d", numReceivers))
	}

	// A basic mule usually exhibits Fan-In + Pass-Through OR Pass-Through + Fan-Out
	isFlagged := len(reasons) >= 2

	if isFlagged {
		// The synopsis defines holding time from the latest incoming transfer to
		// the detection event. The graph keeps that timestamp on the projected
		// account node, so an outgoing edge can add the documented HOLD_45M
		// reason without mutating graph state or changing the flag threshold.
		if detectionTimestamp > 0 && node.LastInTimestamp > 0 && detectionTimestamp > node.LastInTimestamp {
			holdMinutes := int(math.Round(float64(detectionTimestamp-node.LastInTimestamp) / 60.0))
			if holdMinutes > 0 {
				reasons = append(reasons, fmt.Sprintf("HOLD_%dM", holdMinutes))
			}
		}
		return true, strings.Join(reasons, ",")
	}
	return false, ""
}

// CheckProjectedMuleRisk evaluates an already-projected, currency-local snapshot.
// Callers may use a separate six-hour fan-in degree and a 24-hour amount state.
func CheckProjectedMuleRisk(node *graph.AccountNode, timestamp int64) (bool, string) {
	return checkMuleRisk(0, node, timestamp)
}
