package main

import "testing"

func TestHistoryCountsBeforeApply(t *testing.T) {
	all := make([]*history, 8)
	apply(all, tx{timestamp: 100, from: 2, to: 1, amount: 25})
	h := getHistory(all, 1)
	if h.txCount != 1 || h.inboundCount != 1 || h.outboundCount != 0 || h.inboundAmount != 25 {
		t.Fatalf("history=%+v", *h)
	}
	if _, ok := h.inPeers[2]; !ok {
		t.Fatal("inbound peer was not retained")
	}
}

func TestQuantilesSortValues(t *testing.T) {
	values := quantiles([]float64{9, 1, 5, 3, 7})
	if values["0"] != 1 || values["50"] != 5 || values["100"] != 9 {
		t.Fatalf("quantiles=%v", values)
	}
}

func TestReasonFlagsAreStable(t *testing.T) {
	fanin, fanout, passthrough := reasonFlags("PASSTHRU_100,FANOUT_3,FANIN_4")
	if !fanin || !fanout || !passthrough {
		t.Fatalf("flags=%v,%v,%v", fanin, fanout, passthrough)
	}
}
