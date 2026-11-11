package detectors

import (
	"fmt"
	"upishield/internal/graph"
)

// ExtractFeatures generates a 12-feature vector for the ML model at the exact moment of the transaction.
func ExtractFeatures(tx graph.CompactTx, sender, receiver *graph.AccountNode) []string {

	// 1. Transaction Features
	txAmount := fmt.Sprintf("%.2f", tx.Amount)

	// 2. Sender (u) Rolling Features
	uIn24h := fmt.Sprintf("%.2f", sender.InAmountWindow)
	uOut24h := fmt.Sprintf("%.2f", sender.OutAmountWindow)
	// Preserve the v4 model's trained feature semantics: these columns count
	// active transfer edges, including repeats to the same counterparty.
	uInDeg := fmt.Sprintf("%d", sender.InTxCount)
	uOutDeg := fmt.Sprintf("%d", sender.OutTxCount)

	// Sender Pass-Through Ratio
	uPassRatio := "0.0"
	if sender.InAmountWindow > 0 {
		uPassRatio = fmt.Sprintf("%.3f", sender.OutAmountWindow/sender.InAmountWindow)
	}

	// Sender Holding Time (Minutes since last received money)
	uHoldTime := "999999"
	if sender.LastInTimestamp > 0 && tx.Timestamp >= sender.LastInTimestamp {
		mins := (tx.Timestamp - sender.LastInTimestamp) / 60
		uHoldTime = fmt.Sprintf("%d", mins)
	}

	// 3. Receiver (v) Rolling Features
	vIn24h := fmt.Sprintf("%.2f", receiver.InAmountWindow)
	vOut24h := fmt.Sprintf("%.2f", receiver.OutAmountWindow)
	vInDeg := fmt.Sprintf("%d", receiver.InTxCount)
	vOutDeg := fmt.Sprintf("%d", receiver.OutTxCount)

	// 4. Rule Hits (Binary 0 or 1)
	_, reasons := CheckMuleRiskForTransaction(tx.FromID, sender, tx)
	ruleHit := "0"
	if reasons != "" {
		ruleHit = "1"
	}

	return []string{
		fmt.Sprintf("%d", tx.Timestamp),
		txAmount,
		uIn24h, uOut24h, uInDeg, uOutDeg, uPassRatio, uHoldTime,
		vIn24h, vOut24h, vInDeg, vOutDeg,
		ruleHit,
	}
}

// GetFeatureHeaders returns the CSV header row
func GetFeatureHeaders() []string {
	return []string{
		"Timestamp", "TxAmount",
		"Sender_InAmt24h", "Sender_OutAmt24h", "Sender_InDeg", "Sender_OutDeg", "Sender_PassRatio", "Sender_HoldMins",
		"Receiver_InAmt24h", "Receiver_OutAmt24h", "Receiver_InDeg", "Receiver_OutDeg",
		"Rule_Hit", "Is_Laundering",
	}
}

// ExtractEventTimeV3Features uses the exact active 24-hour state after the
// timestamp group's watermark has been advanced. Degree fields are distinct
// active peers, and Rule_Hit is true when either endpoint would be a rule
// candidate for this transaction. The legacy ExtractFeatures function remains
// unchanged for the existing model.
func ExtractEventTimeV3Features(tx graph.CompactTx, sender, receiver *graph.AccountNode) []string {
	uPassRatio := "0.0"
	if sender.InAmountWindow > 0 {
		uPassRatio = fmt.Sprintf("%.3f", sender.OutAmountWindow/sender.InAmountWindow)
	}
	uHoldTime := "999999"
	if sender.LastInTimestamp > 0 && tx.Timestamp >= sender.LastInTimestamp {
		uHoldTime = fmt.Sprintf("%d", (tx.Timestamp-sender.LastInTimestamp)/60)
	}
	senderFlag, _ := CheckMuleRiskForTransaction(tx.FromID, sender, tx)
	receiverFlag, _ := CheckMuleRiskForTransaction(tx.ToID, receiver, tx)
	ruleHit := "0"
	if senderFlag || receiverFlag {
		ruleHit = "1"
	}
	return []string{
		fmt.Sprintf("%d", tx.Timestamp),
		fmt.Sprintf("%.2f", tx.Amount),
		fmt.Sprintf("%.2f", sender.InAmountWindow),
		fmt.Sprintf("%.2f", sender.OutAmountWindow),
		fmt.Sprintf("%d", sender.InDegree),
		fmt.Sprintf("%d", sender.OutDegree),
		uPassRatio,
		uHoldTime,
		fmt.Sprintf("%.2f", receiver.InAmountWindow),
		fmt.Sprintf("%.2f", receiver.OutAmountWindow),
		fmt.Sprintf("%d", receiver.InDegree),
		fmt.Sprintf("%d", receiver.OutDegree),
		ruleHit,
	}
}

// GetEventTimeV3FeatureHeaders gives the corrected feature columns explicit
// names so a v3 model cannot silently consume the legacy transfer-count schema.
func GetEventTimeV3FeatureHeaders() []string {
	return []string{
		"Timestamp", "TxAmount",
		"Sender_InAmt24h", "Sender_OutAmt24h", "Sender_InPeerDegree24h", "Sender_OutPeerDegree24h", "Sender_PassRatio24h", "Sender_HoldMins24h",
		"Receiver_InAmt24h", "Receiver_OutAmt24h", "Receiver_InPeerDegree24h", "Receiver_OutPeerDegree24h",
		"Rule_Hit", "Is_Laundering",
	}
}
