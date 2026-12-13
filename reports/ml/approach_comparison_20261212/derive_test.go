package main

import (
	"bytes"
	"encoding/binary"
	"math"
	"testing"

	"upishield/internal/graph"
)

func sameCurrency(s *state, age int64, sender, receiver, currency uint32, amount float64) transfer {
	return transfer{sender: sender, receiver: receiver, currency: currency, tx: graph.CompactTx{
		Timestamp: age, FromID: s.id(sender, currency), ToID: s.id(receiver, currency), Amount: amount,
	}}
}

func TestMonetaryIsolationAndStrictPreGroupHistory(t *testing.T) {
	s := newState()
	var amounts, endpoints bytes.Buffer
	first := []transfer{sameCurrency(s, 1, 1, 2, 1, 100), sameCurrency(s, 1, 2, 3, 1, 100)}
	if err := s.emitGroup(first, &amounts, &endpoints); err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 2*len(amountColumns); i++ {
		if value := math.Float32frombits(binary.LittleEndian.Uint32(amounts.Bytes()[4*i:])); !math.IsNaN(float64(value)) {
			t.Fatal("same timestamp contaminated prior state")
		}
	}
	euro := sameCurrency(s, 2, 2, 1, 2, 100)
	if values, mask := s.derive(euro); !math.IsNaN(values[4]) || mask != 0 {
		t.Fatal("another currency contaminated prior state")
	}
	ambiguous := transfer{sender: 2, receiver: 1, tx: graph.CompactTx{Timestamp: 2, Amount: 100}}
	if values, mask := s.derive(ambiguous); !math.IsNaN(values[4]) || mask != 0 {
		t.Fatal("ambiguous amount produced monetary features")
	}
	closeCycle := sameCurrency(s, 3, 2, 1, 1, 100)
	if values, mask := s.derive(closeCycle); values[4] != 1 || values[5] != 2 || mask&(cycle|pass) != cycle|pass {
		t.Fatalf("expected same-currency cycle and pass-through, got %v %d", values, mask)
	}
	s.graph.AdvanceTime(86402)
	if values, mask := s.derive(sameCurrency(s, 86402, 2, 1, 1, 100)); !math.IsNaN(values[4]) || mask != 0 {
		t.Fatal("an expired edge influenced a later decision")
	}
}
