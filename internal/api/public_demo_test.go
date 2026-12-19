package api

import (
	"bytes"
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
	"time"

	"upishield/internal/flags"
)

const demoTestOrigin = "https://upishield-engineering.example"

func demoTestToken() string { return strings.Repeat("x", 64) }

func demoGuard(t *testing.T, next http.Handler, origin string) http.Handler {
	t.Helper()
	h, err := NewPublicDemoHandler(next, demoTestToken(), origin)
	if err != nil {
		t.Fatal(err)
	}
	return h
}

func demoPayload() string {
	return `{"account_id":"42","event_timestamp":1700000000,"detection_timestamp":1700000000,"amount":125.5,"reason_codes":["FANIN_3"]}`
}

func TestPublicDemoOwnHTTPSOriginCanReadAndStream(t *testing.T) {
	const host = "upishield-api-demo.onrender.com"
	const origin = "https://" + host
	for _, configuredOrigin := range []string{"", demoTestOrigin} {
		h := demoGuard(t, NewServer(nil, nil).Handler(), configuredOrigin)
		for _, path := range []string{"/health", "/events"} {
			ctx, cancel := context.WithCancel(context.Background())
			cancel()
			r := httptest.NewRequest(http.MethodGet, origin+path, nil).WithContext(ctx)
			r.Header.Set("Origin", origin)
			w := httptest.NewRecorder()
			h.ServeHTTP(w, r)
			if w.Code != http.StatusOK || w.Header().Get("Access-Control-Allow-Origin") != origin {
				t.Fatalf("own HTTPS read failed: configured=%q path=%s status=%d", configuredOrigin, path, w.Code)
			}
			if path == "/events" && (!w.Flushed || w.Header().Get("Content-Type") != "text/event-stream") {
				t.Fatal("same-origin SSE response was buffered or changed")
			}
		}
		r := httptest.NewRequest(http.MethodOptions, origin+"/events", nil)
		r.Header.Set("Origin", origin)
		r.Header.Set("Access-Control-Request-Method", http.MethodGet)
		r.Header.Set("Access-Control-Request-Headers", "Last-Event-ID")
		w := httptest.NewRecorder()
		h.ServeHTTP(w, r)
		if w.Code != http.StatusNoContent || w.Header().Get("Access-Control-Allow-Origin") != origin {
			t.Fatal("same-origin read preflight failed")
		}
		for _, badOrigin := range []string{"null", "https://" + host + ".attacker.example", "http://" + host} {
			r := httptest.NewRequest(http.MethodGet, origin+"/health", nil)
			r.Header.Set("Origin", badOrigin)
			w := httptest.NewRecorder()
			h.ServeHTTP(w, r)
			if w.Code != http.StatusForbidden {
				t.Fatalf("unexpected origin accepted: %s", badOrigin)
			}
		}
		r = httptest.NewRequest(http.MethodPost, origin+"/api/flags", strings.NewReader(demoPayload()))
		r.Header.Set("Origin", origin)
		r.Header.Set("Authorization", "Bearer "+demoTestToken())
		w = httptest.NewRecorder()
		h.ServeHTTP(w, r)
		if w.Code != http.StatusForbidden {
			t.Fatal("same-origin browser write was enabled")
		}
	}
}

func TestPublicDemoRejectsInvalidConfiguration(t *testing.T) {
	valid := http.HandlerFunc(func(http.ResponseWriter, *http.Request) {})
	cases := []struct {
		name, token, origin string
		next                http.Handler
	}{
		{name: "nil handler", token: demoTestToken()},
		{name: "missing token", next: valid},
		{name: "short token", token: strings.Repeat("x", 31), next: valid},
		{name: "oversize token", token: strings.Repeat("x", 257), next: valid},
		{name: "space in token", token: strings.Repeat("x", 32) + " ", next: valid},
		{name: "newline in token", token: strings.Repeat("x", 32) + "\n", next: valid},
		{name: "non ASCII token", token: strings.Repeat("x", 32) + "é", next: valid},
	}
	for _, origin := range []string{
		"*", "http://frontend.example", "https://*.example", "https://user:password@example.com",
		"https://example.com/", "https://example.com/path", "https://example.com?q=1",
		"https://example.com?", "https://example.com#fragment", "https:///", " https://example.com",
		"https://example.com https://second.example", "https://example.com\\evil",
	} {
		cases = append(cases, struct {
			name, token, origin string
			next                http.Handler
		}{name: "invalid origin " + origin, token: demoTestToken(), origin: origin, next: valid})
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			h, err := NewPublicDemoHandler(tc.next, tc.token, tc.origin)
			if err == nil || h != nil {
				t.Fatal("invalid configuration produced a usable handler")
			}
			if len(tc.token) >= 32 && strings.Contains(err.Error(), tc.token) {
				t.Fatal("configuration error exposed its ingestion token")
			}
		})
	}
	for _, token := range []string{strings.Repeat("x", 32), strings.Repeat("x", 256)} {
		if _, err := NewPublicDemoHandler(valid, token, demoTestOrigin); err != nil {
			t.Fatalf("valid configuration rejected: %v", err)
		}
	}
}

func TestPublicDemoUnauthorizedSubmissionsNeverReachApplication(t *testing.T) {
	s := NewServer(nil, nil)
	calls := 0
	h := demoGuard(t, http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls++
		s.Handler().ServeHTTP(w, r)
	}), "")
	cases := []struct {
		name, target, authorization string
		duplicate                   bool
	}{
		{name: "missing", target: "/api/flags"},
		{name: "wrong", target: "/api/flags", authorization: "Bearer " + strings.Repeat("y", 64)},
		{name: "short", target: "/api/flags", authorization: "Bearer x"},
		{name: "basic", target: "/api/flags", authorization: "Basic " + demoTestToken()},
		{name: "empty bearer", target: "/api/flags", authorization: "Bearer"},
		{name: "extra parts", target: "/api/flags", authorization: "Bearer " + demoTestToken() + " extra"},
		{name: "query token", target: "/api/flags?token=" + demoTestToken()},
		{name: "duplicate", target: "/api/flags", authorization: "Bearer " + demoTestToken(), duplicate: true},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			r := httptest.NewRequest(http.MethodPost, tc.target, strings.NewReader(demoPayload()))
			if tc.authorization != "" {
				r.Header.Set("Authorization", tc.authorization)
			}
			if tc.duplicate {
				r.Header.Add("Authorization", tc.authorization)
			}
			w := httptest.NewRecorder()
			h.ServeHTTP(w, r)
			if w.Code != http.StatusUnauthorized || w.Header().Get("WWW-Authenticate") == "" {
				t.Fatalf("status/challenge=%d/%q", w.Code, w.Header().Get("WWW-Authenticate"))
			}
			if strings.Contains(w.Body.String(), demoTestToken()) {
				t.Fatal("authentication response exposed its token")
			}
		})
	}
	if calls != 0 {
		t.Fatalf("unauthorized requests reached application %d times", calls)
	}
	if n, err := s.store.Length(); err != nil || n != 0 {
		t.Fatalf("unauthorized requests changed store: count=%d err=%v", n, err)
	}
}

func TestPublicDemoAuthorizedSubmissionKeepsManualReviewAndReadRoutes(t *testing.T) {
	s := NewServer(nil, nil)
	h := demoGuard(t, s.Handler(), demoTestOrigin)
	r := httptest.NewRequest(http.MethodPost, "/api/flags", strings.NewReader(demoPayload()))
	r.Header.Set("Authorization", "Bearer "+demoTestToken())
	w := httptest.NewRecorder()
	h.ServeHTTP(w, r)
	if w.Code != http.StatusAccepted {
		t.Fatalf("authorized submission status=%d", w.Code)
	}
	var response struct {
		Accepted bool            `json:"accepted"`
		Flag     flags.Candidate `json:"flag"`
	}
	if err := json.Unmarshal(w.Body.Bytes(), &response); err != nil {
		t.Fatal(err)
	}
	if !response.Accepted || response.Flag.ID != 1 || response.Flag.Decision != "manual_review_candidate" || response.Flag.ReleaseStatus != flags.ManualReviewOnly {
		t.Fatal("authorized submission did not preserve the server-owned review contract")
	}
	for _, target := range []string{"/health", "/api/flags?limit=100", "/risk/42", "/"} {
		r := httptest.NewRequest(http.MethodGet, target, nil)
		r.Header.Set("Origin", demoTestOrigin)
		w := httptest.NewRecorder()
		h.ServeHTTP(w, r)
		if w.Code != http.StatusOK || w.Header().Get("Access-Control-Allow-Origin") != demoTestOrigin {
			t.Fatalf("read route %s status/origin=%d/%q", target, w.Code, w.Header().Get("Access-Control-Allow-Origin"))
		}
		if w.Header().Get("Access-Control-Allow-Credentials") != "" {
			t.Fatal("public reads unexpectedly enable credentialed CORS")
		}
	}
	r = httptest.NewRequest(http.MethodPost, "/api/flags", strings.NewReader(strings.Replace(demoPayload(), `"amount":125.5`, `"amount":125.5,"decision":"approve"`, 1)))
	r.Header.Set("Authorization", "Bearer "+demoTestToken())
	w = httptest.NewRecorder()
	h.ServeHTTP(w, r)
	if w.Code != http.StatusForbidden {
		t.Fatalf("automated decision accepted: status=%d", w.Code)
	}
	if n, _ := s.store.Length(); n != 1 {
		t.Fatalf("forbidden decision changed candidate count to %d", n)
	}
}

func TestPublicDemoRestrictsOriginsPreflightsAndMutations(t *testing.T) {
	calls := 0
	h := demoGuard(t, http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		calls++
		w.WriteHeader(http.StatusOK)
	}), demoTestOrigin)
	cases := []struct {
		name, method, path, origin, preflight, headers string
		status                                         int
		originHeader                                   bool
	}{
		{name: "public read", method: "GET", path: "/health", status: 200},
		{name: "allowed read", method: "GET", path: "/health", origin: demoTestOrigin, status: 200, originHeader: true},
		{name: "allowed head", method: "HEAD", path: "/health", origin: demoTestOrigin, status: 200, originHeader: true},
		{name: "wrong origin", method: "GET", path: "/health", origin: "https://attacker.example", status: 403},
		{name: "null origin", method: "GET", path: "/health", origin: "null", status: 403},
		{name: "origin prefix", method: "GET", path: "/health", origin: demoTestOrigin + ".attacker.example", status: 403},
		{name: "read preflight", method: "OPTIONS", path: "/events", origin: demoTestOrigin, preflight: "GET", headers: "Last-Event-ID, Accept", status: 204, originHeader: true},
		{name: "head preflight", method: "OPTIONS", path: "/health", origin: demoTestOrigin, preflight: "HEAD", status: 204, originHeader: true},
		{name: "write preflight", method: "OPTIONS", path: "/api/flags", origin: demoTestOrigin, preflight: "POST", status: 403},
		{name: "authorization preflight", method: "OPTIONS", path: "/events", origin: demoTestOrigin, preflight: "GET", headers: "Authorization", status: 403},
		{name: "unknown header preflight", method: "OPTIONS", path: "/events", origin: demoTestOrigin, preflight: "GET", headers: "X-Other", status: 403},
		{name: "missing origin preflight", method: "OPTIONS", path: "/events", preflight: "GET", status: 403},
		{name: "browser write", method: "POST", path: "/api/flags", origin: demoTestOrigin, status: 403},
		{name: "query on authorized write", method: "POST", path: "/api/flags?token=unused", status: 400},
		{name: "unknown write route", method: "POST", path: "/other", status: 405},
		{name: "unclean write route", method: "POST", path: "/api//flags", status: 405},
		{name: "delete", method: "DELETE", path: "/api/flags", status: 405},
		{name: "put", method: "PUT", path: "/api/flags", status: 405},
		{name: "patch", method: "PATCH", path: "/api/flags", status: 405},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			before := calls
			r := httptest.NewRequest(tc.method, tc.path, nil)
			r.Header.Set("Authorization", "Bearer "+demoTestToken())
			if tc.origin != "" {
				r.Header.Set("Origin", tc.origin)
			}
			if tc.preflight != "" {
				r.Header.Set("Access-Control-Request-Method", tc.preflight)
			}
			if tc.headers != "" {
				r.Header.Set("Access-Control-Request-Headers", tc.headers)
			}
			w := httptest.NewRecorder()
			h.ServeHTTP(w, r)
			if w.Code != tc.status {
				t.Fatalf("status=%d want=%d", w.Code, tc.status)
			}
			if (w.Header().Get("Access-Control-Allow-Origin") == demoTestOrigin) != tc.originHeader {
				t.Fatalf("unexpected CORS origin header %q", w.Header().Get("Access-Control-Allow-Origin"))
			}
			if w.Header().Get("Access-Control-Allow-Credentials") != "" {
				t.Fatal("credentialed CORS must stay disabled")
			}
			if tc.status != 200 && calls != before {
				t.Fatal("rejected request or preflight reached the application")
			}
			if tc.status == 204 && (strings.Contains(w.Header().Get("Access-Control-Allow-Methods"), "POST") || strings.Contains(w.Header().Get("Access-Control-Allow-Headers"), "Authorization")) {
				t.Fatal("preflight enabled browser writes")
			}
		})
	}
	// With no configured origin, ordinary same-origin/no-Origin reads work, but
	// a caller cannot gain cross-origin access by supplying an arbitrary origin.
	closed := demoGuard(t, http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) { w.WriteHeader(http.StatusOK) }), "")
	r := httptest.NewRequest(http.MethodGet, "/health", nil)
	r.Header.Set("Origin", demoTestOrigin)
	w := httptest.NewRecorder()
	closed.ServeHTTP(w, r)
	if w.Code != http.StatusForbidden || w.Header().Get("Access-Control-Allow-Origin") != "" {
		t.Fatal("empty allowed origin enabled cross-origin access")
	}
	// Multiple Origin fields cannot make an otherwise rejected request trusted.
	r = httptest.NewRequest(http.MethodGet, "/health", nil)
	r.Header.Add("Origin", demoTestOrigin)
	r.Header.Add("Origin", "https://attacker.example")
	w = httptest.NewRecorder()
	h.ServeHTTP(w, r)
	if w.Code != http.StatusForbidden {
		t.Fatal("multiple origins were accepted")
	}
}

type demoSSERecorder struct {
	*httptest.ResponseRecorder
	firstFlush, delivered chan struct{}
	flushOnce, eventOnce  sync.Once
}

func (w *demoSSERecorder) Flush() {
	w.ResponseRecorder.Flush()
	w.flushOnce.Do(func() { close(w.firstFlush) })
}

func (w *demoSSERecorder) Write(p []byte) (int, error) {
	n, err := w.ResponseRecorder.Write(p)
	if bytes.Contains(p, []byte("event: flag")) {
		w.eventOnce.Do(func() { close(w.delivered) })
	}
	return n, err
}

func TestPublicDemoPreservesSSEFlushAndProtectedCandidateDelivery(t *testing.T) {
	s := NewServer(nil, nil)
	h := demoGuard(t, s.Handler(), demoTestOrigin)
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	r := httptest.NewRequest(http.MethodGet, "/events", nil).WithContext(ctx)
	r.Header.Set("Origin", demoTestOrigin)
	w := &demoSSERecorder{ResponseRecorder: httptest.NewRecorder(), firstFlush: make(chan struct{}), delivered: make(chan struct{})}
	done := make(chan struct{})
	go func() {
		defer close(done)
		h.ServeHTTP(w, r)
	}()
	select {
	case <-w.firstFlush:
	case <-time.After(time.Second):
		t.Fatal("SSE did not flush through the public guard")
	}
	post := httptest.NewRequest(http.MethodPost, "/api/flags", strings.NewReader(demoPayload()))
	post.Header.Set("Authorization", "Bearer "+demoTestToken())
	accepted := httptest.NewRecorder()
	h.ServeHTTP(accepted, post)
	if accepted.Code != http.StatusAccepted {
		t.Fatalf("protected producer status=%d", accepted.Code)
	}
	select {
	case <-w.delivered:
	case <-time.After(time.Second):
		t.Fatal("protected candidate did not reach SSE")
	}
	cancel()
	select {
	case <-done:
	case <-time.After(time.Second):
		t.Fatal("SSE did not close on request cancellation")
	}
	body := w.Body.String()
	if w.Code != http.StatusOK || w.Header().Get("Content-Type") != "text/event-stream" || w.Header().Get("Access-Control-Allow-Origin") != demoTestOrigin {
		t.Fatal("public guard changed the SSE response contract")
	}
	if strings.Count(body, "event: flag") != 1 || !strings.Contains(body, `"release_status":"manual_review_only"`) || !strings.Contains(body, `"decision":"manual_review_candidate"`) {
		t.Fatal("SSE did not deliver exactly one manual-review fixture event")
	}
}
