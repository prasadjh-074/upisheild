package api

import (
	"crypto/sha256"
	"crypto/subtle"
	"errors"
	"net/http"
	"net/url"
	"strconv"
	"strings"
)

// NewPublicDemoHandler protects the write endpoint of a synthetic, read-only
// public demonstration. Existing local handlers are unchanged unless callers
// explicitly install this middleware. The ingestion token belongs only in a
// trusted producer or server environment, never in browser code or a URL.
//
// allowedOrigin is either empty (no additional cross-origin browser access) or
// one exact HTTPS frontend origin. HTTPS reads from this server's own Host are
// also accepted, so its embedded dashboard can subscribe to SSE. Browser reads
// may use Last-Event-ID; browser writes and credentialed CORS are not enabled.
func NewPublicDemoHandler(next http.Handler, ingestToken, allowedOrigin string) (http.Handler, error) {
	if next == nil {
		return nil, errors.New("public demo handler requires an application handler")
	}
	if !validDemoToken(ingestToken) {
		return nil, errors.New("public demo ingestion token must contain 32 to 256 printable non-space ASCII characters")
	}
	if allowedOrigin != "" && !validDemoOrigin(allowedOrigin) {
		return nil, errors.New("public demo allowed origin must be one exact HTTPS origin without credentials, path, query, or fragment")
	}
	want := sha256.Sum256([]byte(ingestToken))
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("X-Content-Type-Options", "nosniff")
		w.Header().Set("Referrer-Policy", "no-referrer")
		w.Header().Add("Vary", "Origin")
		origin := r.Header.Get("Origin")
		acceptedOrigin := origin != "" && (origin == allowedOrigin || sameDemoOrigin(origin, r.Host))
		if len(r.Header.Values("Origin")) > 1 || (origin != "" && !acceptedOrigin) {
			demoError(w, "origin is not allowed", http.StatusForbidden)
			return
		}
		if r.Method == http.MethodOptions {
			w.Header().Add("Vary", "Access-Control-Request-Method")
			w.Header().Add("Vary", "Access-Control-Request-Headers")
			method := r.Header.Get("Access-Control-Request-Method")
			if origin == "" || (method != http.MethodGet && method != http.MethodHead) || !validDemoPreflightHeaders(r.Header.Get("Access-Control-Request-Headers")) {
				demoError(w, "only permitted browser reads may be preflighted", http.StatusForbidden)
				return
			}
			w.Header().Set("Access-Control-Allow-Origin", origin)
			w.Header().Set("Access-Control-Allow-Methods", "GET, HEAD")
			w.Header().Set("Access-Control-Allow-Headers", "Accept, Last-Event-ID")
			w.Header().Set("Cache-Control", "no-store")
			w.WriteHeader(http.StatusNoContent)
			return
		}
		switch r.Method {
		case http.MethodGet, http.MethodHead:
			if origin != "" {
				w.Header().Set("Access-Control-Allow-Origin", origin)
			}
		case http.MethodPost:
			if r.URL.Path != "/api/flags" {
				w.Header().Set("Allow", "GET, HEAD, OPTIONS")
				demoError(w, "method is not allowed for this demo route", http.StatusMethodNotAllowed)
				return
			}
			if origin != "" {
				demoError(w, "browser candidate submission is disabled", http.StatusForbidden)
				return
			}
			if !authorizedDemoProducer(r, want) {
				w.Header().Set("WWW-Authenticate", `Bearer realm="upishield-demo"`)
				demoError(w, "candidate submission requires a valid producer token", http.StatusUnauthorized)
				return
			}
			if r.URL.RawQuery != "" {
				demoError(w, "candidate submission does not accept query parameters", http.StatusBadRequest)
				return
			}
		default:
			w.Header().Set("Allow", "GET, HEAD, OPTIONS")
			demoError(w, "method is not allowed for the public demo", http.StatusMethodNotAllowed)
			return
		}
		// Passing the original writer retains http.Flusher and the server's SSE
		// deadline support. Do not wrap it in a buffering response recorder.
		next.ServeHTTP(w, r)
	}), nil
}

func validDemoToken(token string) bool {
	if len(token) < 32 || len(token) > 256 {
		return false
	}
	for i := range token {
		if token[i] < '!' || token[i] > '~' {
			return false
		}
	}
	return true
}

func validDemoOrigin(origin string) bool {
	if strings.ContainsAny(origin, "*\\ \t\r\n") {
		return false
	}
	u, err := url.Parse(origin)
	if err != nil || u.Scheme != "https" || u.Host == "" || u.Hostname() == "" || strings.HasSuffix(u.Host, ":") {
		return false
	}
	if port := u.Port(); port != "" {
		n, err := strconv.Atoi(port)
		if err != nil || n < 1 || n > 65535 {
			return false
		}
	}
	return u.User == nil && u.Path == "" && u.RawPath == "" && u.RawQuery == "" && !u.ForceQuery &&
		u.Fragment == "" && u.Opaque == ""
}

func sameDemoOrigin(origin, host string) bool {
	// No forwarded-host/protocol header is trusted. Host is the destination of
	// the browser request. The accepted scheme is always HTTPS, including when a
	// hosting proxy terminates TLS before forwarding the request to Go.
	if !validDemoOrigin(origin) || !validDemoOrigin("https://"+host) {
		return false
	}
	u, _ := url.Parse(origin)
	destination, _ := url.Parse("https://" + host)
	port := func(u *url.URL) int {
		if u.Port() == "" {
			return 443
		}
		n, _ := strconv.Atoi(u.Port()) // validDemoOrigin checked the range.
		return n
	}
	return strings.EqualFold(u.Hostname(), destination.Hostname()) && port(u) == port(destination)
}

func validDemoPreflightHeaders(headers string) bool {
	if headers == "" {
		return true
	}
	for _, name := range strings.Split(headers, ",") {
		switch strings.ToLower(strings.TrimSpace(name)) {
		case "accept", "last-event-id":
		default:
			return false
		}
	}
	return true
}

func authorizedDemoProducer(r *http.Request, want [sha256.Size]byte) bool {
	values := r.Header.Values("Authorization")
	if len(values) != 1 {
		return false
	}
	parts := strings.Fields(values[0])
	if len(parts) != 2 || !strings.EqualFold(parts[0], "Bearer") {
		return false
	}
	got := sha256.Sum256([]byte(parts[1]))
	return subtle.ConstantTimeCompare(got[:], want[:]) == 1
}

func demoError(w http.ResponseWriter, message string, status int) {
	w.Header().Set("Cache-Control", "no-store")
	http.Error(w, message, status)
}
