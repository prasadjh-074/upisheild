package phase1b

// Probe is an observation-only snapshot. Labels are written as evaluation
// metadata and do not participate in graph state, signals or rule predicates.
type Probe struct {
	Event, Source, Timestamp                                                              int64
	Account, From, To                                                                     uint32
	Currency                                                                              string
	Label, Role, Baseline, CycleBits, ChainBits, PairTruncated                            uint8
	InAmount, OutAmount, CurrentAmount                                                    float64
	FanIn6, FanOut24, InCount6, OutCount6, OutPeers6, InCount24, OutCount24, PairSample16 uint32
	AgeIn                                                                                 int64
	ProcessNs                                                                             uint64
}
