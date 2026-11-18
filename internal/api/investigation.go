package api

import (
	"net/http"
	"sort"
	"strconv"
	"time"

	"upishield/internal/flags"
)

type networkNode struct {
	ID        string `json:"id"`
	Candidate bool   `json:"has_candidate"`
}
type networkEdge struct {
	ID             string    `json:"id"`
	CandidateID    uint64    `json:"candidate_id"`
	Source         string    `json:"source"`
	Target         string    `json:"target"`
	Amount         float64   `json:"amount"`
	Currency       *string   `json:"currency"`
	EventTimestamp int64     `json:"event_timestamp"`
	ReceivedAt     time.Time `json:"received_at"`
	Reasons        []string  `json:"reason_codes"`
}

// network projects only explicit endpoints in active retained candidates. It
// never queries detector state, infers missing links or changes risk decisions.
func (s *Server) network(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodGet {
		w.Header().Set("Allow", "GET")
		http.Error(w, "method not allowed", 405)
		return
	}
	q := r.URL.Query()
	for k := range q {
		if k != "account" && k != "hops" && k != "limit" && k != "window_seconds" && k != "basis" && k != "until" {
			http.Error(w, "unsupported query parameter", 400)
			return
		}
	}
	parse := func(name string, def, min, max int) (int, bool) {
		if q.Get(name) == "" {
			return def, true
		}
		n, e := strconv.Atoi(q.Get(name))
		return n, e == nil && n >= min && n <= max
	}
	limit, ok := parse("limit", 120, 1, 200)
	if !ok {
		http.Error(w, "limit must be 1..200", 400)
		return
	}
	hops, ok := parse("hops", 1, 1, 2)
	if !ok {
		http.Error(w, "hops must be 1..2", 400)
		return
	}
	seconds, ok := parse("window_seconds", 86400, 60, 86400)
	if !ok {
		http.Error(w, "window_seconds must be 60..86400", 400)
		return
	}
	account := q.Get("account")
	if account != "" {
		if _, e := strconv.ParseUint(account, 10, 64); e != nil {
			http.Error(w, "invalid account", 400)
			return
		}
	}
	basis := q.Get("basis")
	if basis == "" {
		basis = "received"
	}
	if basis != "received" && basis != "event" {
		http.Error(w, "basis must be received or event", 400)
		return
	}
	var explicitUntil int64
	if raw := q.Get("until"); raw != "" {
		n, e := strconv.ParseInt(raw, 10, 64)
		if e != nil || n <= 0 {
			http.Error(w, "until must be a positive epoch", 400)
			return
		}
		explicitUntil = n
	}
	recent, err := s.store.RecentCandidates(1000)
	if err != nil {
		http.Error(w, "candidate store unavailable", 503)
		return
	}
	now := time.Now()
	until := now.Unix()
	if basis == "event" {
		until = 0
		for _, f := range recent {
			if f.Active(now) && f.EventTimestamp > until {
				until = f.EventTimestamp
			}
		}
	}
	if explicitUntil > 0 {
		until = explicitUntil
	}
	filtered := make([]flags.Candidate, 0, len(recent))
	flagged := map[string]bool{}
	missing := 0
	for _, f := range recent {
		if !f.Active(now) {
			continue
		}
		t := f.DetectionTime.Unix()
		if basis == "event" {
			t = f.EventTimestamp
		}
		if t < until-int64(seconds) || t > until {
			continue
		}
		flagged[f.AccountID] = true
		if f.FromID == "" || f.ToID == "" {
			missing++
			continue
		}
		filtered = append(filtered, f)
	}
	sort.Slice(filtered, func(i, j int) bool { return filtered[i].ID > filtered[j].ID })
	allowed := map[string]bool{}
	if account != "" {
		allowed[account] = true
		frontier := map[string]bool{account: true}
		for depth := 0; depth < hops; depth++ {
			next := map[string]bool{}
			for _, f := range filtered {
				if frontier[f.FromID] {
					next[f.ToID] = true
				}
				if frontier[f.ToID] {
					next[f.FromID] = true
				}
			}
			for n := range next {
				allowed[n] = true
			}
			frontier = next
		}
	}
	nodes := map[string]networkNode{}
	edges := []networkEdge{}
	omitted := 0
	eligible := 0
	for _, f := range filtered {
		if account != "" && (!allowed[f.FromID] || !allowed[f.ToID]) {
			continue
		}
		eligible++
		add := 0
		if _, ok := nodes[f.FromID]; !ok {
			add++
		}
		if f.ToID != f.FromID {
			if _, ok := nodes[f.ToID]; !ok {
				add++
			}
		}
		if len(edges) >= limit || len(nodes)+add > 80 {
			omitted++
			continue
		}
		nodes[f.FromID] = networkNode{f.FromID, flagged[f.FromID]}
		nodes[f.ToID] = networkNode{f.ToID, flagged[f.ToID]}
		edges = append(edges, networkEdge{ID: "candidate-" + strconv.FormatUint(f.ID, 10), CandidateID: f.ID, Source: f.FromID, Target: f.ToID, Amount: f.Amount, Currency: nil, EventTimestamp: f.EventTimestamp, ReceivedAt: f.DetectionTime, Reasons: f.ReasonCodes})
	}
	ordered := make([]networkNode, 0, len(nodes))
	for _, n := range nodes {
		ordered = append(ordered, n)
	}
	sort.Slice(ordered, func(i, j int) bool { return ordered[i].ID < ordered[j].ID })
	writeJSON(w, 200, map[string]any{"nodes": ordered, "edges": edges, "scope": "active_retained_candidate_edges", "source": "CandidateStore.RecentCandidates(1000)", "time_basis": basis, "window_seconds": seconds, "until": until, "seed_account": account, "hops": hops, "scanned_candidates": len(recent), "eligible_edges": eligible, "missing_endpoint_candidates": missing, "omitted_edges": omitted, "truncated": omitted > 0, "max_nodes": 80, "max_edges": limit, "currency_available": false, "supporting_motif_paths_available": false, "manual_review_only": true})
}
