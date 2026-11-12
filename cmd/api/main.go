package main

import (
	"context"
	"flag"
	"fmt"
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
	redisAddr := flag.String("redis-addr", os.Getenv("UPISHIELD_REDIS_ADDR"), "optional Redis address (host:port or redis:// URL); empty uses memory")
	ttlDefault := envDuration("UPISHIELD_CANDIDATE_TTL", flags.DefaultCandidateTTL)
	candidateTTL := flag.Duration("candidate-ttl", ttlDefault, "candidate TTL in Redis")
	capacity := flag.Int("store-capacity", 1000, "bounded recent-candidate capacity")
	flag.Parse()
	store, redisStore, storeErr := configuredStore(context.Background(), *redisAddr, *candidateTTL, *capacity)
	if storeErr != nil {
		fmt.Printf("Redis unavailable at %s; using in-memory fallback: %v\n", *redisAddr, storeErr)
	}
	if redisStore != nil {
		defer redisStore.Close()
	}
	server := api.NewServer(store, nil)
	displayAddr := *addr
	fmt.Printf("UPIShield review API listening on http://%s (store=%s, candidate TTL=%s, manual review only)\n", displayAddr, store.Backend(), candidateTTL.String())
	if err := http.ListenAndServe(*addr, server.Handler()); err != nil {
		panic(err)
	}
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
