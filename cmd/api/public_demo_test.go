package main

import (
	"bytes"
	"errors"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"upishield/internal/api"
)

func TestPublicDemoDefaultsOnRender(t *testing.T) {
	for _, value := range []string{"true", "TRUE", " true "} {
		t.Setenv("RENDER", value)
		if !publicDemoEnvironment() {
			t.Fatalf("Render value %q did not enable protected mode", value)
		}
	}
	for _, value := range []string{"", "false"} {
		t.Setenv("RENDER", value)
		if publicDemoEnvironment() {
			t.Fatalf("local value %q unexpectedly enabled protected mode", value)
		}
	}
}

func TestRedisEnvironmentAndExplicitEmptyOverride(t *testing.T) {
	privateURL := "rediss://default:test-only@example.invalid:6379"
	t.Setenv("UPISHIELD_REDIS_ADDR", privateURL)
	if configuredRedisAddress("", false) != privateURL {
		t.Fatal("Redis environment default was not applied")
	}
	if configuredRedisAddress("", true) != "" {
		t.Fatal("explicit empty Redis address did not select memory")
	}
	if configuredRedisAddress("127.0.0.1:6379", true) != "127.0.0.1:6379" {
		t.Fatal("explicit Redis address did not override environment")
	}
}

func TestConfiguredPublicDemoRequiresToken(t *testing.T) {
	for _, token := range []string{"", "short"} {
		handler, err := configuredHandler(api.NewServer(nil, nil), true, token, "")
		if err == nil || handler != nil {
			t.Fatal("public demo started without a valid server-side token")
		}
	}
}

func TestLocalHandlerPreservesExistingPostContract(t *testing.T) {
	handler, err := configuredHandler(api.NewServer(nil, nil), false, "", "")
	if err != nil {
		t.Fatal(err)
	}
	w := httptest.NewRecorder()
	handler.ServeHTTP(w, httptest.NewRequest(http.MethodPost, "/api/flags", strings.NewReader(validPayload())))
	if w.Code != http.StatusAccepted || !strings.Contains(w.Body.String(), `"release_status":"manual_review_only"`) {
		t.Fatalf("local API contract changed: status=%d body=%s", w.Code, w.Body.String())
	}
}

func TestConfiguredPublicHandlerProtectsIngestionAndKeepsReads(t *testing.T) {
	token := strings.Repeat("test-only-", 5)
	handler, err := configuredHandler(api.NewServer(nil, nil), true, token, "https://upishield-engineering.vercel.app")
	if err != nil {
		t.Fatal(err)
	}
	for _, authenticated := range []bool{false, true} {
		r := httptest.NewRequest(http.MethodPost, "/api/flags", strings.NewReader(validPayload()))
		if authenticated {
			r.Header.Set("Authorization", "Bearer "+token)
		}
		w := httptest.NewRecorder()
		handler.ServeHTTP(w, r)
		want := http.StatusUnauthorized
		if authenticated {
			want = http.StatusAccepted
		}
		if w.Code != want {
			t.Fatalf("authenticated=%v status=%d want=%d", authenticated, w.Code, want)
		}
	}
	w := httptest.NewRecorder()
	handler.ServeHTTP(w, httptest.NewRequest(http.MethodGet, "/health", nil))
	if w.Code != http.StatusOK || !strings.Contains(w.Body.String(), `"automated_actions_allowed":false`) {
		t.Fatalf("public health response changed: %d %s", w.Code, w.Body.String())
	}
}

func TestRedisFallbackLogDoesNotExposeConnectionSecrets(t *testing.T) {
	secret := strings.Repeat("private-test-value", 3)
	for _, failure := range []error{
		errors.New("parse rediss://default:" + secret + "@example.invalid:6379/0"),
		errors.New("connection failed; password=" + secret),
	} {
		var output bytes.Buffer
		writeRedisFallbackNotice(&output, failure)
		if strings.Contains(output.String(), secret) || strings.Contains(output.String(), "rediss://") {
			t.Fatal("Redis error logging exposed a connection credential")
		}
		if !strings.Contains(output.String(), "in-memory fallback") {
			t.Fatal("fallback transition was not reported")
		}
	}
}
