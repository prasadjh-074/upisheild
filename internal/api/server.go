// Package api provides the local UPIShield review API and dashboard handler.
package api

import (
	"embed"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"strconv"
	"strings"
	"sync"
	"time"

	"upishield/internal/flags"
)

//go:embed static/*
var dashboardFiles embed.FS

const (
	DefaultStoreCapacity = 1000
	DefaultHubCapacity   = 128
	maxRequestBytes      = 1 << 20
)

type Server struct {
	ingestMu sync.Mutex
	store    flags.CandidateStore
	hub      *flags.Hub
}

func NewServer(store flags.CandidateStore, hub *flags.Hub) *Server {
	if store == nil {
		store = flags.NewStore(DefaultStoreCapacity)
	}
	if hub == nil {
		hub = flags.NewHub(DefaultHubCapacity)
	}
	return &Server{store: store, hub: hub}
}

// Ingest is the server-owned ingestion path shared by HTTP and local replay.
// It always assigns the safe manual-review decision.
func (s *Server) Ingest(input flags.IncomingFlag) (flags.Candidate, error) {
	s.ingestMu.Lock()
	defer s.ingestMu.Unlock()
	candidate, err := input.Normalize(0, time.Now())
	if err != nil {
		return flags.Candidate{}, err
	}
	candidate, err = s.store.Put(candidate)
	if err != nil {
		return flags.Candidate{}, err
	}
	s.hub.Publish(candidate)
	return candidate, nil
}

func (s *Server) Handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("/", s.dashboard)
	mux.Handle("/static/", http.FileServer(http.FS(dashboardFiles)))
	mux.HandleFunc("/events", s.events)
	mux.HandleFunc("/api/flags", s.flagsAPI)
	mux.Handle("/api/network", http.TimeoutHandler(http.HandlerFunc(s.network), 5*time.Second, "network query timed out"))
	mux.HandleFunc("/health", s.health)
	mux.HandleFunc("/risk/", s.risk)
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("X-Content-Type-Options", "nosniff")
		w.Header().Set("Referrer-Policy", "no-referrer")
		mux.ServeHTTP(w, r)
	})
}

func (s *Server) dashboard(w http.ResponseWriter, r *http.Request) {
	if r.URL.Path != "/" {
		http.NotFound(w, r)
		return
	}
	http.ServeFileFS(w, r, dashboardFiles, "static/index.html")
}

func (s *Server) flagsAPI(w http.ResponseWriter, r *http.Request) {
	switch r.Method {
	case http.MethodGet:
		limit := DefaultStoreCapacity
		if raw := r.URL.Query().Get("limit"); raw != "" {
			parsed, err := strconv.Atoi(raw)
			if err != nil || parsed < 1 || parsed > 1000 {
				http.Error(w, "limit must be between 1 and 1000", http.StatusBadRequest)
				return
			}
			limit = parsed
		}
		s.ingestMu.Lock()
		defer s.ingestMu.Unlock()
		recent, err := s.store.RecentCandidates(limit)
		if err != nil {
			http.Error(w, "candidate store unavailable", http.StatusServiceUnavailable)
			return
		}
		dropped, err := s.store.DroppedCount()
		if err != nil {
			http.Error(w, "candidate store unavailable", http.StatusServiceUnavailable)
			return
		}
		writeJSON(w, http.StatusOK, map[string]any{"flags": recent, "cursor": s.hub.Cursor(), "dropped_events": s.hub.Dropped(), "history_evictions": dropped})
	case http.MethodPost:
		var input flags.IncomingFlag
		decoder := json.NewDecoder(http.MaxBytesReader(w, r.Body, maxRequestBytes))
		decoder.DisallowUnknownFields()
		if err := decoder.Decode(&input); err != nil {
			http.Error(w, "invalid JSON candidate: "+err.Error(), http.StatusBadRequest)
			return
		}
		var extra any
		if err := decoder.Decode(&extra); err != io.EOF {
			http.Error(w, "request must contain one JSON object", http.StatusBadRequest)
			return
		}
		candidate, err := s.Ingest(input)
		if err != nil {
			status := http.StatusBadRequest
			if errors.Is(err, flags.ErrStoreUnavailable) {
				status = http.StatusServiceUnavailable
			}
			if errors.Is(err, flags.ErrAutomatedDecision) {
				status = http.StatusForbidden
			}
			http.Error(w, err.Error(), status)
			return
		}
		writeJSON(w, http.StatusAccepted, map[string]any{"accepted": true, "flag": candidate})
	default:
		w.Header().Set("Allow", "GET, POST")
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
	}
}

func (s *Server) events(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodGet {
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
		return
	}
	flusher, ok := w.(http.Flusher)
	if !ok {
		http.Error(w, "streaming is unavailable", http.StatusInternalServerError)
		return
	}
	after := r.Header.Get("Last-Event-ID")
	if after == "" {
		after = r.URL.Query().Get("after")
	}
	subscription, replay, reason := s.hub.SubscribeAfter(after)
	w.Header().Set("Content-Type", "text/event-stream")
	w.Header().Set("Cache-Control", "no-cache, no-transform")
	w.Header().Set("Connection", "keep-alive")
	w.Header().Set("X-Accel-Buffering", "no")
	_, _ = io.WriteString(w, "retry: 2000\n\n")
	flusher.Flush()
	if reason != "" {
		data, _ := json.Marshal(map[string]string{"reason": reason, "cursor": s.hub.Cursor()})
		fmt.Fprintf(w, "event: reset\ndata: %s\n\n", data)
		flusher.Flush()
		return
	}
	defer subscription.Close()
	writeEvent := func(event flags.Event) bool {
		_ = http.NewResponseController(w).SetWriteDeadline(time.Now().Add(5 * time.Second))
		// Old history is retained for cursor accounting, but not represented as active.
		if !event.Flag.Active(time.Now()) {
			return true
		}
		data, err := json.Marshal(event)
		if err != nil {
			return false
		}
		if _, err = fmt.Fprintf(w, "id: %s\nevent: %s\ndata: %s\n\n", event.ID, event.Type, data); err != nil {
			return false
		}
		flusher.Flush()
		return true
	}
	for _, event := range replay {
		if !writeEvent(event) {
			return
		}
	}
	keepAlive := time.NewTicker(15 * time.Second)
	defer keepAlive.Stop()
	for {
		select {
		case <-r.Context().Done():
			return
		case event, open := <-subscription.Events:
			if !open {
				return
			}
			if !writeEvent(event) {
				return
			}
		case <-keepAlive.C:
			_ = http.NewResponseController(w).SetWriteDeadline(time.Now().Add(5 * time.Second))
			if _, err := io.WriteString(w, ": keep-alive\n\n"); err != nil {
				return
			}
			flusher.Flush()
		}
	}
}

func (s *Server) risk(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodGet {
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
		return
	}
	path := strings.TrimPrefix(r.URL.Path, "/risk/")
	if path == "" || strings.Contains(path, "/") {
		http.Error(w, "invalid account ID", http.StatusBadRequest)
		return
	}
	if _, err := strconv.ParseUint(path, 10, 64); err != nil {
		http.Error(w, "invalid account ID", http.StatusBadRequest)
		return
	}
	candidate, ok, err := s.store.CandidateForAccount(path)
	if err != nil {
		http.Error(w, "candidate store unavailable", http.StatusServiceUnavailable)
		return
	}
	if ok {
		score := 0.0
		if candidate.ModelScore != nil {
			score = *candidate.ModelScore
		}
		writeJSON(w, http.StatusOK, map[string]any{"account": path, "flagged": true, "risk_score": score, "reasons": candidate.ReasonCodes, "detection_time": candidate.DetectionTime, "release_status": candidate.ReleaseStatus, "decision": candidate.Decision, "manual_review_only": candidate.ReleaseStatus == flags.ManualReviewOnly})
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"account": path, "flagged": false, "risk_score": 0.0, "latency_ms": 0, "manual_review_only": true})
}

func (s *Server) health(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodGet {
		http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
		return
	}
	recent, err := s.store.Length()
	if err != nil {
		http.Error(w, "candidate store unavailable", http.StatusServiceUnavailable)
		return
	}
	dropped, err := s.store.DroppedCount()
	if err != nil {
		http.Error(w, "candidate store unavailable", http.StatusServiceUnavailable)
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"status": "ok", "store": s.store.Backend(), "recent_flags": recent, "dropped_events": s.hub.Dropped(), "history_evictions": dropped, "subscribers": s.hub.Subscribers(), "automated_actions_allowed": false})
}

func writeJSON(w http.ResponseWriter, status int, value any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(value)
}
