// Package testsupport provides integration fixtures shared by Go test packages.
package testsupport

import (
	"errors"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"syscall"
	"testing"
)

const requireIntegration = "UPISHIELD_REQUIRE_INTEGRATION"

// StartHTTPServer starts a real loopback server owned by the test. A restricted
// local runner may deny the listener. Required integration runs fail on it.
func StartHTTPServer(t *testing.T, handler http.Handler) *httptest.Server {
	t.Helper()
	listener, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		if os.Getenv(requireIntegration) != "1" && (errors.Is(err, syscall.EPERM) || errors.Is(err, syscall.EACCES)) {
			t.Skipf("loopback listener unavailable: %v", err)
		}
		t.Fatalf("start loopback listener: %v", err)
	}
	server := &httptest.Server{
		Listener: listener,
		Config:   &http.Server{Handler: handler},
	}
	server.Start()
	t.Cleanup(server.Close)
	return server
}

// RedisAddr returns the test endpoint. A configured endpoint must be usable;
// callers should report connection errors as failures.
func RedisAddr(t *testing.T) string {
	t.Helper()
	addr := os.Getenv("UPISHIELD_REDIS_TEST_ADDR")
	if addr == "" {
		if os.Getenv(requireIntegration) == "1" {
			t.Fatal("UPISHIELD_REDIS_TEST_ADDR is required for integration checks")
		}
		t.Skip("UPISHIELD_REDIS_TEST_ADDR is not configured")
	}
	return addr
}
