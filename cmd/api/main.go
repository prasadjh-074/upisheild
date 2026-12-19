package main

import (
	"context"
	"flag"
	"fmt"
	"io"
	"net/http"
	"os"
	"strings"
	"time"

	"upishield/internal/api"
	"upishield/internal/flags"
)

// NewServer is kept as a small compatibility wrapper for the API tests and
// local callers while the reusable implementation lives in internal/api.
type Server = api.Server

func NewServer(store *flags.Store, hub *flags.Hub) *api.Server {
	if store == nil {
		return api.NewServer(nil, hub)
	}
	return api.NewServer(store, hub)
}

func main() {
	addr := flag.String("addr", envOr("UPISHIELD_API_ADDR", "127.0.0.1:8080"), "HTTP listen address")
	// Do not register the private environment URL as a flag default: the flag
	// package prints defaults on -h and argument errors.
	redisAddr := flag.String("redis-addr", "", "optional Redis address (host:port or redis:// URL); defaults to UPISHIELD_REDIS_ADDR; explicit empty uses memory")
	publicDemo := flag.Bool("public-demo", publicDemoEnvironment(), "protect candidate submissions for a public synthetic demo (enabled by default on Render)")
	allowedOrigin := flag.String("allowed-origin", os.Getenv("UPISHIELD_ALLOWED_ORIGIN"), "optional exact HTTPS frontend origin for read-only demo access")
	ttlDefault := envDuration("UPISHIELD_CANDIDATE_TTL", flags.DefaultCandidateTTL)
	candidateTTL := flag.Duration("candidate-ttl", ttlDefault, "candidate TTL in Redis")
	capacity := flag.Int("store-capacity", 1000, "bounded recent-candidate capacity")
	flag.Parse()
	redisExplicit := false
	flag.Visit(func(f *flag.Flag) {
		if f.Name == "redis-addr" {
			redisExplicit = true
		}
	})
	*redisAddr = configuredRedisAddress(*redisAddr, redisExplicit)
	store, redisStore, storeErr := configuredStore(context.Background(), *redisAddr, *candidateTTL, *capacity)
	if storeErr != nil {
		writeRedisFallbackNotice(os.Stderr, storeErr)
	}
	if redisStore != nil {
		defer redisStore.Close()
	}
	server := api.NewServer(store, nil)
	handler, err := configuredHandler(server, *publicDemo, os.Getenv("UPISHIELD_INGEST_TOKEN"), *allowedOrigin)
	if err != nil {
		fmt.Fprintln(os.Stderr, "Public demo configuration:", err)
		if redisStore != nil {
			_ = redisStore.Close()
		}
		os.Exit(1)
	}
	displayAddr := *addr
	fmt.Printf("UPIShield review API listening on http://%s (store=%s, candidate TTL=%s, manual review only)\n", displayAddr, store.Backend(), candidateTTL.String())
	httpServer := &http.Server{
		Addr:              *addr,
		Handler:           handler,
		ReadHeaderTimeout: 5 * time.Second,
		IdleTimeout:       75 * time.Second,
		MaxHeaderBytes:    16 << 10,
		// SSE sets a deadline for each write; a global WriteTimeout would
		// terminate otherwise healthy long-lived event streams.
	}
	if err := httpServer.ListenAndServe(); err != nil {
		panic(err)
	}
}

func publicDemoEnvironment() bool {
	return strings.EqualFold(strings.TrimSpace(os.Getenv("RENDER")), "true")
}

func configuredRedisAddress(commandLine string, explicitlySet bool) string {
	if explicitlySet {
		return commandLine
	}
	return os.Getenv("UPISHIELD_REDIS_ADDR")
}

func configuredHandler(server *api.Server, publicDemo bool, token, origin string) (http.Handler, error) {
	if !publicDemo {
		return server.Handler(), nil
	}
	return api.NewPublicDemoHandler(server.Handler(), token, origin)
}

// Connection errors and URLs can contain Redis passwords. Report the storage
// transition without echoing either input; /health reports the actual backend.
func writeRedisFallbackNotice(w io.Writer, _ error) {
	fmt.Fprintln(w, "Redis unavailable; using in-memory fallback. Check the server-side Redis configuration.")
}

func configuredStore(ctx context.Context, redisAddr string, ttl time.Duration, capacity int) (flags.CandidateStore, *flags.RedisStore, error) {
	memory := flags.NewStoreWithTTL(capacity, ttl)
	if strings.TrimSpace(redisAddr) == "" {
		return memory, nil, nil
	}
	redisStore, err := flags.NewRedisStore(ctx, redisAddr, ttl, capacity)
	if err != nil {
		return memory, nil, err
	}
	return flags.NewResilientStore(redisStore, memory), redisStore, nil
}

func envOr(name, fallback string) string {
	if value := strings.TrimSpace(os.Getenv(name)); value != "" {
		return value
	}
	return fallback
}

func envDuration(name string, fallback time.Duration) time.Duration {
	value := strings.TrimSpace(os.Getenv(name))
	if value == "" {
		return fallback
	}
	parsed, err := time.ParseDuration(value)
	if err != nil || parsed <= 0 {
		fmt.Printf("invalid %s=%q; using %s\n", name, value, fallback)
		return fallback
	}
	return parsed
}
